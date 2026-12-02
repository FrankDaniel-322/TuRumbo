"""Banco compartido y conversación adaptativa con pausa en dudas, omitir y cambios de opinión."""

from copy import deepcopy
from pathlib import Path
from threading import Lock
from uuid import uuid4
from pydantic import Field, model_validator
from app.modelos import Modelo, Solicitud
from app.seguridad import validar_texto, necesita_apoyo
from app.agentes.entrevistador import APOYO
from app.aclaraciones import SesionAclaracion, limite_configurado

MAX_PAUSAS_POR_PREGUNTA = 2


class OpcionBase(Modelo):
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,40}$")
    texto: str = Field(min_length=1, max_length=180)
    etiquetas: list[str] = Field(default_factory=list, max_length=5)


class RedaccionBase(Modelo):
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,40}$")
    texto: str = Field(min_length=1, max_length=500)


class PreguntaBase(Modelo):
    id: str = Field(pattern=r"^e[1-8]$")
    texto: str = Field(min_length=1, max_length=500)
    alternativas: list[OpcionBase] = Field(min_length=1, max_length=8)
    redacciones: list[RedaccionBase] = Field(default_factory=list, max_length=6)
    permite_texto_libre: bool = Field(default=True, strict=True)


class BancoPreguntas(Modelo):
    version: str = Field(min_length=1, max_length=60)
    demostracion: bool = Field(strict=True)
    preguntas: list[PreguntaBase] = Field(min_length=8, max_length=8)

    @model_validator(mode="after")
    def validar_banco(self):
        if [p.id for p in self.preguntas] != [f"e{i}" for i in range(1, 9)]:
            raise ValueError("El banco debe contener e1–e8 en orden, sin duplicados")
        for p in self.preguntas:
            if len({o.id for o in p.alternativas}) != len(p.alternativas):
                raise ValueError("Identificadores de alternativas duplicados")
            if len({r.id for r in p.redacciones}) != len(p.redacciones) or any(r.id == "base" for r in p.redacciones):
                raise ValueError("Identificadores de redacción inválidos")
            for texto in (
                [p.texto]
                + [o.texto for o in p.alternativas]
                + [r.texto for r in p.redacciones]
                + [e for o in p.alternativas for e in o.etiquetas]
            ):
                validar_texto(texto)
                if necesita_apoyo(texto):
                    raise ValueError("Contenido inseguro en el banco")
        return self

    @classmethod
    def cargar(cls, ruta):
        archivo = Path(ruta)
        if archivo.stat().st_size > 100_000:
            raise ValueError("Banco demasiado grande")
        return cls.model_validate_json(archivo.read_text(encoding="utf-8"))

    def mapa_opciones(self):
        return {(p.id, o.id): list(o.etiquetas) for p in self.preguntas for o in p.alternativas}


class RespuestaChat(Modelo):
    turno_id: str = Field(min_length=1, max_length=100, strict=True)
    pregunta_id: str = Field(pattern=r"^e[1-8]$", strict=True)
    opciones: list[str] = Field(default_factory=list, max_length=8)
    texto_libre: str | None = Field(default=None, min_length=1, max_length=1000, strict=True)
    omitir: bool = Field(default=False, strict=True)

    @model_validator(mode="after")
    def respuesta_no_vacia(self):
        if self.omitir:
            if self.opciones or (self.texto_libre or "").strip():
                raise ValueError("Al omitir no incluyas opciones ni texto adicional")
            return self
        if not self.opciones and not (self.texto_libre or "").strip():
            raise ValueError("Selecciona una alternativa o escribe una respuesta")
        if len(set(self.opciones)) != len(self.opciones):
            raise ValueError("Alternativas repetidas")
        return self


class SesionConversacion:
    """Estado efímero propiedad del backend; LLM solo con datos sintéticos autorizados."""

    def __init__(
        self,
        banco,
        entrevistador,
        *,
        permitir_llm_sintetico=False,
        max_aclaraciones=None,
        llm_en_alternativas=True,
    ):
        self._banco = BancoPreguntas.model_validate(banco).model_copy(deep=True)
        self._entrevistador = entrevistador
        permitidas = entrevistador.etiquetas_permitidas
        if any(e not in permitidas for p in self._banco.preguntas for o in p.alternativas for e in o.etiquetas):
            raise ValueError("El banco contiene etiquetas fuera del vocabulario acordado")
        self._usar_llm = permitir_llm_sintetico is True
        if self._usar_llm and not self._banco.demostracion:
            raise ValueError("La inferencia conversacional externa sigue restringida a pruebas sintéticas")
        self._etiquetas_banco = frozenset(
            e for p in self._banco.preguntas for o in p.alternativas for e in o.etiquetas
        )
        self._llm_en_alternativas = llm_en_alternativas is True
        self._limite = limite_configurado(max_aclaraciones)
        self._lock = Lock()
        self._nonce = uuid4().hex
        self._turno_seq = 0
        self._historial = []
        self._intereses_vigentes: list[str] = []
        self._intereses_no_reconocidos: list[str] = []
        self._cambios_opinion: list[dict] = []
        self._pausas_pregunta: dict[str, int] = {}
        self._ultima_traza: dict | None = None
        self._trazas_laboratorio: list[dict] = []
        self._duda_resuelta = ""
        self._esperando_misma_pregunta = False
        self._ultima_intencion = None
        self._indice = 0
        self._estado = "entrevistando"
        self._reaccion = "Hola, soy Rumbo. Vamos a explorar lo que te interesa, a tu ritmo."
        if self._banco.demostracion:
            self._reaccion += " Esta es una demo con preguntas provisionales."
        self._transicion = ""
        self._redaccion = "base"
        self._aclaracion = None

    def _turno_actual(self) -> str:
        return f"{self._nonce}-{self._turno_seq}"

    def _vista(self):
        pregunta = None
        if self._estado == "entrevistando":
            p = self._banco.preguntas[self._indice]
            textos = {"base": p.texto, **{r.id: r.texto for r in p.redacciones}}
            pregunta = {
                "id": p.id,
                "texto": textos[self._redaccion],
                "alternativas": [{"id": o.id, "texto": o.texto} for o in p.alternativas],
                "permite_texto_libre": p.permite_texto_libre,
            }
        return {
            "estado_conversacion": self._estado,
            "reaccion_rumbo": self._reaccion,
            "duda_resuelta": self._duda_resuelta or None,
            "transicion": self._transicion,
            "ultima_intencion": self._ultima_intencion,
            "esperando_respuesta_misma_pregunta": self._esperando_misma_pregunta,
            "siguiente_pregunta": pregunta,
            "turno_id": self._turno_actual() if pregunta else None,
            "progreso": {"respondidas": self._indice, "total": 8},
            "banco": {"version": self._banco.version, "demostracion": self._banco.demostracion},
            "aclaracion": self._aclaracion.estado_publico() if self._aclaracion else None,
        }

    def vista(self):
        with self._lock:
            return deepcopy(self._vista())

    def inspeccion_laboratorio(self):
        """Solo para el laboratorio local (--inspeccionar); nunca exponer al frontend público."""
        with self._lock:
            return {
                "ultima_traza": deepcopy(self._ultima_traza),
                "intereses_vigentes": list(self._intereses_vigentes),
                "intereses_no_reconocidos": list(self._intereses_no_reconocidos),
                "cambios_opinion": deepcopy(self._cambios_opinion),
                "pausas_pregunta": dict(self._pausas_pregunta),
                "ultimo_turno": deepcopy(self._historial[-1]) if self._historial else None,
            }

    def _actualizar_intereses_vigentes(self, pregunta_id: str, intencion: str, nuevas: list[str], retiradas: list[str]) -> None:
        if retiradas:
            retiradas_set = set(retiradas)
            self._intereses_vigentes = [e for e in self._intereses_vigentes if e not in retiradas_set]
            self._cambios_opinion.append({"pregunta_id": pregunta_id, "accion": "retiro", "etiquetas": list(retiradas), "intencion": intencion})
        for tag in nuevas:
            if tag not in retiradas and tag not in self._intereses_vigentes:
                self._intereses_vigentes.append(tag)

    def _registrar_no_reconocidos(self, items: list[str]) -> None:
        for item in items:
            if item and item not in self._intereses_no_reconocidos:
                self._intereses_no_reconocidos.append(item)

    def _contexto_compacto_llm(self, p: PreguntaBase, respuesta: RespuestaChat, siguiente: PreguntaBase | None) -> dict:
        historial_compacto = []
        for r in self._historial:
            entrada = {
                "pregunta_id": r["pregunta_id"],
                "alternativas_elegidas": r["alternativas_elegidas"],
                "etiquetas_interpretadas": r["etiquetas_interpretadas"],
                "intencion": r["intencion"],
            }
            if r.get("actividades_declaradas"):
                entrada["actividades_declaradas"] = r["actividades_declaradas"]
            if r.get("retirar_etiquetas"):
                entrada["retirar_etiquetas"] = r["retirar_etiquetas"]
            historial_compacto.append(entrada)

        textos_p = {"base": p.texto, **{r.id: r.texto for r in p.redacciones}}
        siguiente_compacto = (
            {
                "id": siguiente.id,
                "redacciones": [{"id": r.id, "texto": r.texto} for r in siguiente.redacciones],
            }
            if siguiente
            else None
        )
        return {
            "banco_demostracion": self._banco.demostracion,
            "historial": historial_compacto,
            "intereses_vigentes": list(self._intereses_vigentes),
            "pregunta_actual": {"id": p.id, "texto": textos_p[self._redaccion]},
            "respuesta": {
                "pregunta_id": respuesta.pregunta_id,
                "opciones": list(respuesta.opciones),
                "texto_libre": respuesta.texto_libre,
            },
            "siguiente": siguiente_compacto,
        }

    def responder(self, valor, *, prompt_sistema=None):
        try:
            respuesta = RespuestaChat.model_validate(valor)
        except ValueError:
            raise ValueError("Respuesta conversacional inválida") from None
        with self._lock:
            if self._estado != "entrevistando" or respuesta.turno_id != self._turno_actual():
                raise ValueError("Turno cerrado, repetido o desactualizado")
            p = self._banco.preguntas[self._indice]
            if respuesta.pregunta_id != p.id:
                raise ValueError("Pregunta fuera del turno actual")
            opciones = {o.id: o for o in p.alternativas}
            if any(o not in opciones for o in respuesta.opciones) or (
                respuesta.texto_libre and not p.permite_texto_libre
            ):
                raise ValueError("Alternativas o modalidad no autorizadas")
            if respuesta.omitir:
                self._historial.append(
                    {
                        "pregunta_id": p.id,
                        "opciones": [],
                        "alternativas_elegidas": [],
                        "texto_libre": "",
                        "etiquetas_interpretadas": [],
                        "retirar_etiquetas": [],
                        "intencion": "omitir",
                        "omitida": True,
                    }
                )
                self._indice += 1
                self._turno_seq += 1
                self._duda_resuelta = ""
                self._esperando_misma_pregunta = False
                self._ultima_intencion = "omitir"
                self._estado = "lista_para_orientar" if self._indice == 8 else "entrevistando"
                self._reaccion = "Perfecto, dejamos esta pregunta de lado sin problema."
                self._transicion = (
                    "Pasemos a la siguiente parte del recorrido." if self._indice < 8 else "Ya estamos listos para revisar tus alternativas."
                )
                self._redaccion = "base"
                self._ultima_traza = {
                    "pregunta_id": p.id,
                    "origen": "determinista",
                    "validacion_ok": True,
                    "motivo_respaldo": None,
                    "latencia_ms": 0.0,
                    "tokens": 0,
                    "intencion_detectada": "omitir",
                    "requiere_conservar_turno": False,
                    "actividades_declaradas": [],
                    "etiquetas_validadas": [],
                    "intereses_no_reconocidos": [],
                    "decision_avance": "avanzar_pregunta",
                }
                self._trazas_laboratorio.append(self._ultima_traza)
                return self._vista()

            texto = respuesta.texto_libre or ""
            if necesita_apoyo(texto):
                self._estado, self._reaccion, self._transicion, self._duda_resuelta = "apoyo", APOYO, "", ""
                self._ultima_traza = {
                    "pregunta_id": p.id,
                    "origen": "determinista",
                    "validacion_ok": True,
                    "motivo_respaldo": None,
                    "latencia_ms": 0.0,
                    "tokens": 0,
                    "intencion_detectada": "apoyo",
                    "requiere_conservar_turno": True,
                    "actividades_declaradas": [],
                    "etiquetas_validadas": [],
                    "intereses_no_reconocidos": [],
                    "decision_avance": "apoyo",
                }
                self._trazas_laboratorio.append(self._ultima_traza)
                return self._vista()
            validar_texto(texto)

            siguiente = self._banco.preguntas[self._indice + 1] if self._indice < 7 else None
            contexto = self._contexto_compacto_llm(p, respuesta, siguiente)
            autorizar_llamada = self._usar_llm and (bool(texto) or self._llm_en_alternativas)
            voz = self._entrevistador.conversar(
                contexto,
                autorizar_envio=autorizar_llamada,
                prompt_sistema=prompt_sistema,
                etiquetas_contexto=self._etiquetas_banco,
            )
            traza = dict(voz.get("traza") or {})
            traza.setdefault("pregunta_id", p.id)
            if voz["alerta_bienestar"]:
                self._estado, self._reaccion, self._transicion, self._duda_resuelta = "apoyo", APOYO, "", ""
                traza["decision_avance"] = "apoyo"
                self._ultima_traza = traza
                self._trazas_laboratorio.append(traza)
                return self._vista()

            intencion = voz.get("intencion", "responder")
            duda = (voz.get("respuesta_duda") or "").strip()
            retiradas = list(voz.get("retirar_etiquetas") or [])
            actividades_decl = list(voz.get("actividades_declaradas") or [])
            no_reconocidos = list(voz.get("no_reconocidos") or [])
            etiquetas_turno = list(
                dict.fromkeys([*voz["etiquetas"], *(e for o in respuesta.opciones for e in opciones[o].etiquetas)])
            )
            self._actualizar_intereses_vigentes(p.id, intencion, etiquetas_turno, retiradas)
            self._registrar_no_reconocidos(no_reconocidos)
            pausas = self._pausas_pregunta.get(p.id, 0)
            conservar_turno = (
                (intencion in ("solicitar_explicacion", "desvio") or bool(voz.get("requiere_conservar_turno")))
                and not respuesta.opciones
                and pausas < MAX_PAUSAS_POR_PREGUNTA
            )

            # Pausar avance de índice si existe duda, confusión por resolver o desvío del tema.
            if conservar_turno:
                self._pausas_pregunta[p.id] = pausas + 1
                self._turno_seq += 1
                self._duda_resuelta = duda
                self._esperando_misma_pregunta = True
                self._ultima_intencion = intencion
                self._reaccion = (
                    duda
                    if (intencion == "solicitar_explicacion" and duda and traza.get("origen") not in ("llm", "llm_sanitizado"))
                    else voz["frase"]
                )
                self._transicion = voz["transicion"]
                traza["decision_avance"] = "conservar_turno"
                self._ultima_traza = traza
                self._trazas_laboratorio.append(traza)
                return self._vista()

            self._historial.append(
                {
                    "pregunta_id": p.id,
                    "opciones": list(respuesta.opciones),
                    "alternativas_elegidas": [opciones[o].texto for o in respuesta.opciones],
                    "texto_libre": texto,
                    "etiquetas_interpretadas": etiquetas_turno,
                    "retirar_etiquetas": retiradas,
                    "actividades_declaradas": actividades_decl,
                    "intereses_no_reconocidos": no_reconocidos,
                    "intencion": intencion,
                    "omitida": intencion == "omitir",
                }
            )
            self._indice += 1
            self._turno_seq += 1
            self._duda_resuelta = duda
            self._esperando_misma_pregunta = False
            self._ultima_intencion = intencion
            self._estado = "lista_para_orientar" if self._indice == 8 else "entrevistando"
            self._reaccion, self._transicion, self._redaccion = voz["frase"], voz["transicion"], voz["redaccion_id"]
            traza["decision_avance"] = "avanzar_pregunta"
            self._ultima_traza = traza
            self._trazas_laboratorio.append(traza)
            return self._vista()

    def solicitud(self):
        """Puente canónico: no confía en etiquetas enviadas por el navegador."""
        with self._lock:
            if self._estado not in ("lista_para_orientar", "aclarando", "finalizada"):
                raise ValueError("La conversación no está lista para orientar")
            return Solicitud(
                escenarios=[
                    {"id": r["pregunta_id"], "opciones": r["opciones"], "texto_libre": r["texto_libre"] or None}
                    for r in self._historial
                ]
            )

    def orientar(self, flujo, *, diagnosticar=None, habilitar_aclaraciones=False, reinterpretar_texto=False):
        with self._lock:
            if self._estado != "lista_para_orientar":
                raise ValueError("La orientación ya se inició o faltan respuestas")
            if flujo.analista.opciones != self._banco.mapa_opciones():
                raise ValueError("El Analista y la conversación usan bancos distintos")
            if not self._usar_llm and (flujo.explicador.autorizar_envio or flujo.verificador.autorizar_envio):
                raise ValueError("El flujo local debe conservar deshabilitada la inferencia externa")
            if reinterpretar_texto and not self._usar_llm:
                raise ValueError("Reinterpretación externa no habilitada para esta conversación")
            solicitud = Solicitud(
                escenarios=[
                    {
                        "id": r["pregunta_id"],
                        "opciones": list(r["opciones"]) if reinterpretar_texto else [],
                        "texto_libre": (r["texto_libre"] or None) if reinterpretar_texto else None,
                    }
                    for r in self._historial
                ],
                intereses=[] if reinterpretar_texto else list(self._intereses_vigentes) + list(self._intereses_no_reconocidos),
            )
            resultado = flujo.orientar(solicitud)
            if resultado.get("estado") != "apoyo" and "perfil" in resultado:
                evid = resultado["perfil"].setdefault("evidencias", {})
                for cambio in self._cambios_opinion:
                    for tag in cambio["etiquetas"]:
                        if tag not in resultado["perfil"].get("intereses", []):
                            evid.setdefault(f"cambio_opinion:{tag}", []).append(
                                f"Retirado en {cambio['pregunta_id']} por {cambio['intencion']}"
                            )
                for act in self._intereses_no_reconocidos:
                    evid.setdefault(f"no_reconocido:{act}", []).append(
                        "Actividad declarada sin equivalencia fiable en el vocabulario autorizado"
                    )
            self._aclaracion = SesionAclaracion(
                flujo,
                resultado,
                diagnosticar=diagnosticar,
                habilitar=habilitar_aclaraciones,
                max_preguntas=self._limite,
            )
            self._estado = (
                "aclarando"
                if self._aclaracion.estado_publico()["necesita_aclaracion"]
                else ("apoyo" if self._aclaracion.resultado_publico()["estado"] == "apoyo" else "finalizada")
            )
            if self._estado == "apoyo":
                self._reaccion, self._transicion = APOYO, ""
            return {"conversacion": self._vista(), "resultado": self._aclaracion.resultado_publico()}

    def aclarar(self, respuesta):
        with self._lock:
            if self._estado != "aclarando":
                raise ValueError("No hay una aclaración pendiente")
            estado = self._aclaracion.continuar(respuesta)
            self._estado = "finalizada" if estado["finalizada"] else "aclarando"
            self._reaccion = (
                "Gracias. Las alternativas se han revisado con tu respuesta."
                if not respuesta.get("omitir")
                else "Puedes conservar estas alternativas y explorarlas con calma."
            )
            return {"conversacion": self._vista(), "resultado": self._aclaracion.resultado_publico()}
