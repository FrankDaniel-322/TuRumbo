"""Banco compartido y conversación adaptativa con bloques A/B/C, pausa en dudas y cambios de opinión."""

from collections import Counter
from copy import deepcopy
from fractions import Fraction
from pathlib import Path
from threading import Lock
from typing import Any, Literal
from uuid import uuid4

from pydantic import Field, model_validator

from app.aclaraciones import SesionAclaracion, limite_configurado
from app.agentes.entrevistador import (
    APOYO,
    _PATRON_PREGUNTA_CONCEPTUAL,
    _PATRON_YA_RESPONDIO,
    _detectar_duda_local,
    _es_endpoint_ollama_local,
)
from app.catalogo_manantial import RUTA_CARRERAS, cargar_catalogo, mapa_etiquetas_por_area
from app.modelos import AREA_A_SLUG_BLOQUE_B, PATRON_ID_PREGUNTA, SLUGS_AREA_BLOQUE_B, Modelo, Solicitud
from app.seguridad import necesita_apoyo, validar_texto
from app.vocabulario import normalizar

MAX_PAUSAS_POR_PREGUNTA = 2
NotaBloqueC = Literal["AD", "A", "B", "C", "No sé", "no_se"]
CURSOS_OFICIALES = (
    "Matemática",
    "Comunicación",
    "Ciencia y Tecnología",
    "Ciencias Sociales",
    "Inglés",
    "Arte y Cultura",
    "Educación para el Trabajo",
)
ESCALA_NOTAS_OFICIAL = ("AD", "A", "B", "C", "No sé")


class OpcionBase(Modelo):
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,40}$")
    texto: str = Field(min_length=1, max_length=180)
    etiquetas: list[str] = Field(default_factory=list, max_length=5)
    valor_solicitud: Any = None


class RedaccionBase(Modelo):
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,40}$")
    texto: str = Field(min_length=1, max_length=500)


class PreguntaBase(Modelo):
    id: str = Field(pattern=PATRON_ID_PREGUNTA)
    texto: str = Field(min_length=1, max_length=500)
    alternativas: list[OpcionBase] = Field(default_factory=list, max_length=8)
    redacciones: list[RedaccionBase] = Field(default_factory=list, max_length=6)
    permite_texto_libre: bool = Field(default=True, strict=True)
    bloque: Literal["A", "B", "C"] | None = None
    area: str | None = None
    tipo_respuesta: Literal["situacion", "notas_cursos", "opcion_unica"] = "situacion"
    campo_solicitud: Literal["notas", "presupuesto", "preferencia", "preocupacion"] | None = None
    cursos: list[str] = Field(default_factory=list, max_length=12)
    escala: list[str] = Field(default_factory=list, max_length=8)


def _validar_preguntas_coleccion(preguntas: list[PreguntaBase]) -> None:
    for p in preguntas:
        if p.tipo_respuesta == "notas_cursos":
            if not p.cursos or not p.escala:
                raise ValueError("La pregunta de notas requiere cursos y escala definidos")
        elif not p.alternativas:
            raise ValueError("Cada pregunta requiere al menos una alternativa")
        if len({o.id for o in p.alternativas}) != len(p.alternativas):
            raise ValueError("Identificadores de alternativas duplicados")
        if len({r.id for r in p.redacciones}) != len(p.redacciones) or any(r.id == "base" for r in p.redacciones):
            raise ValueError("Identificadores de redacción inválidos")
        for texto in (
            [p.texto]
            + [o.texto for o in p.alternativas]
            + [r.texto for r in p.redacciones]
            + [e for o in p.alternativas for e in o.etiquetas]
            + list(p.cursos)
        ):
            validar_texto(texto)
            if necesita_apoyo(texto):
                raise ValueError("Contenido inseguro en el banco")


class BancoPreguntas(Modelo):
    version: str = Field(min_length=1, max_length=60)
    demostracion: bool = Field(strict=True)
    preguntas: list[PreguntaBase] = Field(default_factory=list)
    bloque_a: list[PreguntaBase] = Field(default_factory=list)
    bloque_b: dict[str, list[PreguntaBase]] = Field(default_factory=dict)
    bloque_c: list[PreguntaBase] = Field(default_factory=list)
    mensajes_bloque: dict[str, str] = Field(default_factory=dict)

    @property
    def es_adaptativo(self) -> bool:
        return bool(self.bloque_a)

    @property
    def total_preguntas(self) -> int:
        return (len(self.bloque_a) + 2 + len(self.bloque_c)) if self.es_adaptativo else len(self.preguntas)

    def todas_las_preguntas(self) -> list[PreguntaBase]:
        if self.es_adaptativo:
            return list(self.bloque_a) + [p for lista in self.bloque_b.values() for p in lista] + list(self.bloque_c)
        return list(self.preguntas)

    @model_validator(mode="after")
    def validar_banco(self):
        if self.preguntas:
            if self.bloque_a or self.bloque_b or self.bloque_c:
                raise ValueError("No mezcles formato lineal y bloques adaptativos en el mismo banco")
            if len(self.preguntas) != 8 or [p.id for p in self.preguntas] != [f"e{i}" for i in range(1, 9)]:
                raise ValueError("El banco debe contener e1–e8 en orden, sin duplicados")
            _validar_preguntas_coleccion(self.preguntas)
            return self

        if [p.id for p in self.bloque_a] != [f"a{i}" for i in range(1, 6)]:
            raise ValueError("El Bloque A debe contener a1–a5 en orden, sin duplicados")
        areas_esperadas = set(SLUGS_AREA_BLOQUE_B.values())
        if set(self.bloque_b) != areas_esperadas:
            raise ValueError("El Bloque B debe cubrir exactamente las 8 áreas autorizadas")
        for area, items in self.bloque_b.items():
            slug = AREA_A_SLUG_BLOQUE_B[area]
            if [p.id for p in items] != [f"b1_{slug}", f"b2_{slug}"]:
                raise ValueError(f"El Bloque B de {area} debe contener b1_{slug} y b2_{slug} en orden")
        if [p.id for p in self.bloque_c] != ["c1", "c2", "c3", "c4"]:
            raise ValueError("El Bloque C debe contener c1–c4 en orden, sin duplicados")
        _validar_preguntas_coleccion(self.todas_las_preguntas())
        return self

    @classmethod
    def cargar(cls, ruta):
        archivo = Path(ruta)
        if archivo.stat().st_size > 250_000:
            raise ValueError("Banco demasiado grande")
        return cls.model_validate_json(archivo.read_text(encoding="utf-8"))

    def mapa_opciones(self):
        return {(p.id, o.id): list(o.etiquetas) for p in self.todas_las_preguntas() for o in p.alternativas}


def seleccionar_area_bloque_b(
    historial_bloque_a: list[dict],
    intereses_vigentes: list[str],
    areas_disponibles: list[str],
    mapa_etiquetas_area: dict[str, dict[str, int]],
) -> tuple[str, dict[str, Any]]:
    """Selección determinista y reproducible del área predominante tras Bloque A.

    Regla verificada:
    1. Cada aparición vigente de una etiqueta en Bloque A reparte 1 punto en proporción exacta
       (`Fraction(conteo_area, total_carreras_etiqueta)`) según el catálogo autorizado.
    2. Ante empate exacto de puntuación máxima, se recorre Bloque A del turno más reciente al
       más antiguo (`a5 -> a1`) y se elige la primera área empatada presente en las etiquetas de
       dicha respuesta (ordenada por peso en ese turno descendente y nombre de área).
    3. Si Bloque A no produjo ninguna etiqueta reconocida (p. ej. todas omitidas), se selecciona
       de forma determinista la primera área ordenada alfabéticamente.
    """
    areas_ordenadas = sorted(areas_disponibles)
    vigentes = set(intereses_vigentes)
    puntajes: dict[str, Fraction] = {area: Fraction(0, 1) for area in areas_ordenadas}

    for turno in historial_bloque_a:
        for etiqueta in turno.get("etiquetas_interpretadas") or []:
            if etiqueta not in vigentes:
                continue
            conteos = {a: c for a, c in (mapa_etiquetas_area.get(etiqueta) or {}).items() if a in puntajes and c > 0}
            total = sum(conteos.values())
            if total <= 0:
                continue
            for area, cnt in conteos.items():
                puntajes[area] += Fraction(cnt, total)

    max_score = max(puntajes.values(), default=Fraction(0, 1))
    puntajes_float = {a: round(float(puntajes[a]), 4) for a in areas_ordenadas}
    if max_score <= 0:
        elegida = areas_ordenadas[0]
        return elegida, {
            "motivo": "sin_etiquetas_bloque_a_respaldo_orden",
            "puntajes_area": puntajes_float,
            "empatadas": list(areas_ordenadas),
        }

    empatadas = [a for a in areas_ordenadas if puntajes[a] == max_score]
    if len(empatadas) == 1:
        return empatadas[0], {
            "motivo": "mayor_puntaje_proporcional_catalogo",
            "puntajes_area": puntajes_float,
            "empatadas": empatadas,
        }

    # Desempate: primera área asociada a la respuesta más reciente del Bloque A (a5 -> a1).
    empatadas_set = set(empatadas)
    for turno in reversed(historial_bloque_a):
        etiquetas_turno = [t for t in (turno.get("etiquetas_interpretadas") or []) if t in vigentes]
        peso_turno: Counter[str] = Counter()
        for etiqueta in etiquetas_turno:
            conteos = mapa_etiquetas_area.get(etiqueta) or {}
            total = sum(c for a, c in conteos.items() if a in puntajes and c > 0)
            if total <= 0:
                continue
            for area, cnt in conteos.items():
                if area in empatadas_set:
                    peso_turno[area] += cnt
        if peso_turno:
            elegida = sorted(peso_turno, key=lambda a: (-peso_turno[a], a))[0]
            return elegida, {
                "motivo": f"desempate_reciente_{turno.get('pregunta_id', 'a5')}",
                "puntajes_area": puntajes_float,
                "empatadas": empatadas,
            }

    return empatadas[0], {
        "motivo": "desempate_orden_alfabetico",
        "puntajes_area": puntajes_float,
        "empatadas": empatadas,
    }


class RespuestaChat(Modelo):
    turno_id: str = Field(min_length=1, max_length=100, strict=True)
    pregunta_id: str = Field(pattern=PATRON_ID_PREGUNTA, strict=True)
    opciones: list[str] = Field(default_factory=list, max_length=8)
    texto_libre: str | None = Field(default=None, min_length=1, max_length=1000, strict=True)
    notas: dict[str, NotaBloqueC] | None = Field(default=None, max_length=12)
    omitir: bool = Field(default=False, strict=True)

    @model_validator(mode="after")
    def respuesta_no_vacia(self):
        if self.omitir:
            if self.opciones or (self.texto_libre or "").strip() or self.notas is not None:
                raise ValueError("Al omitir no incluyas opciones, notas ni texto adicional")
            return self
        if not self.opciones and not (self.texto_libre or "").strip() and not self.notas:
            raise ValueError("Selecciona una alternativa, registra notas o escribe una respuesta")
        if len(set(self.opciones)) != len(self.opciones):
            raise ValueError("Alternativas repetidas")
        return self


class SesionConversacion:
    """Estado efímero propiedad del backend; distingue inferencia local loopback de externa."""

    def __init__(
        self,
        banco,
        entrevistador,
        *,
        permitir_llm_sintetico=False,
        permitir_llm_local=False,
        permitir_hibrido_jurado=False,
        modo_hibrido: str | None = None,
        max_llamadas_hibridas=10,
        max_aclaraciones=None,
        llm_en_alternativas=True,
        catalogo=None,
        mapa_etiquetas_area: dict[str, dict[str, int]] | None = None,
    ):
        self._banco = BancoPreguntas.model_validate(banco).model_copy(deep=True)
        self._entrevistador = entrevistador
        permitidas = entrevistador.etiquetas_permitidas
        if any(e not in permitidas for p in self._banco.todas_las_preguntas() for o in p.alternativas for e in o.etiquetas):
            raise ValueError("El banco contiene etiquetas fuera del vocabulario acordado")
        if permitir_llm_sintetico is True and not self._banco.demostracion:
            raise ValueError("La inferencia conversacional externa sigue restringida a pruebas sintéticas")
        if permitir_llm_local is True and not _es_endpoint_ollama_local(entrevistador.llm):
            raise ValueError("La inferencia local HTTP requiere Ollama configurado en loopback")
        self._permitir_hibrido_jurado = permitir_hibrido_jurado is True
        etiqueta_hibrida = modo_hibrido or "hibrido_jurado"
        if etiqueta_hibrida not in ("hibrido_jurado", "hibrido_demo_abierto"):
            raise ValueError("Modo híbrido no permitido en la conversación")
        self._max_llamadas_hibridas = max(0, int(max_llamadas_hibridas))
        self._llamadas_hibridas_realizadas = 0
        self._usar_llm = (
            (permitir_llm_sintetico is True)
            or (permitir_llm_local is True)
            or self._permitir_hibrido_jurado
        )
        self._modo_llm = (
            "ollama_local"
            if permitir_llm_local is True
            else (
                etiqueta_hibrida
                if self._permitir_hibrido_jurado
                else ("externo_sintetico" if permitir_llm_sintetico is True else "determinista")
            )
        )

        if self._banco.es_adaptativo:
            if mapa_etiquetas_area is not None:
                self._mapa_etiquetas_area = deepcopy(mapa_etiquetas_area)
            elif catalogo is not None:
                self._mapa_etiquetas_area = mapa_etiquetas_por_area(catalogo)
            elif RUTA_CARRERAS.exists():
                self._mapa_etiquetas_area = mapa_etiquetas_por_area(cargar_catalogo(RUTA_CARRERAS))
            else:
                raise ValueError("Se requiere el catálogo autorizado para seleccionar el Bloque B adaptativo")
            self._recorrido: list[PreguntaBase] = list(self._banco.bloque_a)
        else:
            self._mapa_etiquetas_area = {}
            self._recorrido = list(self._banco.preguntas)

        self._etiquetas_banco = frozenset(
            e for p in self._banco.todas_las_preguntas() for o in p.alternativas for e in o.etiquetas
        )
        self._llm_en_alternativas = llm_en_alternativas is True
        self._limite = limite_configurado(max_aclaraciones)
        self._lock = Lock()
        self._nonce = uuid4().hex
        self._turno_seq = 0
        self._historial: list[dict] = []
        self._intereses_vigentes: list[str] = []
        self._intereses_no_reconocidos: list[str] = []
        self._cambios_opinion: list[dict] = []
        self._pausas_pregunta: dict[str, int] = {}
        self._ultima_traza: dict | None = None
        self._ultimo_resultado_ia: dict | None = None
        self._trazas_laboratorio: list[dict] = []
        self._evidencias_actividades: dict[str, list[str]] = {}
        self._area_predominante: str | None = None
        self._detalle_area_adaptativa: dict | None = None
        self._notas: dict[str, str] = {}
        self._presupuesto_rango: str | None = None
        self._presupuesto_mensual_soles: float | None = None
        self._preferencia: str | None = None
        self._preocupacion: str | None = None
        self._duda_resuelta = ""
        self._texto_reformulado: str | None = None
        self._esperando_misma_pregunta = False
        self._ultima_intencion = None
        self._entradas_retenidas: dict[str, dict[str, str]] = {}
        self._indice = 0
        self._estado = "entrevistando"
        self._reaccion = "Hola, soy Rumbo. Vamos a explorar lo que te interesa, a tu ritmo."
        if self._banco.demostracion:
            self._reaccion += " Esta es una demo con preguntas provisionales."
        self._transicion = self._banco.mensajes_bloque.get("A", "")
        self._redaccion = "base"
        self._aclaracion = None

    def _turno_actual(self) -> str:
        return f"{self._nonce}-{self._turno_seq}"

    def _vista(self):
        pregunta = None
        if self._estado == "entrevistando":
            p = self._recorrido[self._indice]
            textos = {"base": p.texto, **{r.id: r.texto for r in p.redacciones}}
            texto_visible = (
                self._texto_reformulado
                if (self._esperando_misma_pregunta and self._texto_reformulado)
                else textos[self._redaccion]
            )
            pregunta = {
                "id": p.id,
                "texto": texto_visible,
                "alternativas": [{"id": o.id, "texto": o.texto} for o in p.alternativas],
                "permite_texto_libre": p.permite_texto_libre,
            }
            if self._esperando_misma_pregunta and self._texto_reformulado:
                pregunta["es_reformulacion_abierta"] = True
            if p.id in self._entradas_retenidas:
                pregunta["entrada_retenida"] = True
            if self._banco.es_adaptativo:
                pregunta["bloque"] = p.bloque
                pregunta["tipo_respuesta"] = p.tipo_respuesta
                if p.area:
                    pregunta["area"] = p.area
                if p.tipo_respuesta == "notas_cursos":
                    pregunta["cursos"] = list(p.cursos)
                    pregunta["escala"] = list(p.escala)
        vista = {
            "estado_conversacion": self._estado,
            "reaccion_rumbo": self._reaccion,
            "duda_resuelta": self._duda_resuelta or None,
            "transicion": self._transicion,
            "ultima_intencion": self._ultima_intencion,
            "esperando_respuesta_misma_pregunta": self._esperando_misma_pregunta,
            "siguiente_pregunta": pregunta,
            "turno_id": self._turno_actual() if pregunta else None,
            "progreso": {"respondidas": self._indice, "total": self._banco.total_preguntas},
            "banco": {"version": self._banco.version, "demostracion": self._banco.demostracion},
            "aclaracion": self._aclaracion.estado_publico() if self._aclaracion else None,
        }
        if self._banco.es_adaptativo:
            vista["area_adaptativa"] = self._area_predominante
        return vista

    def vista(self):
        with self._lock:
            return deepcopy(self._vista())

    def resultado_vigente(self):
        """Resultado público ya calculado (tras orientar/aclarar) o None si aún se está entrevistando."""
        with self._lock:
            return deepcopy(self._aclaracion.resultado_publico()) if self._aclaracion is not None else None

    def inspeccion_laboratorio(self):
        """Solo para el laboratorio local (--inspeccionar); nunca exponer al frontend público."""
        with self._lock:
            return {
                "modo_llm": self._modo_llm,
                "ultima_traza": deepcopy(self._ultima_traza),
                "ultimo_resultado_ia": deepcopy(self._ultimo_resultado_ia),
                "area_predominante": self._area_predominante,
                "detalle_area_adaptativa": deepcopy(self._detalle_area_adaptativa),
                "intereses_vigentes": list(self._intereses_vigentes),
                "intereses_no_reconocidos": list(self._intereses_no_reconocidos),
                "cambios_opinion": deepcopy(self._cambios_opinion),
                "pausas_pregunta": dict(self._pausas_pregunta),
                "entradas_retenidas": {k: v["categoria_error"] for k, v in self._entradas_retenidas.items()},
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
        corte = max(0, len(self._historial) - 4)
        for idx_h, r in enumerate(self._historial):
            if idx_h < corte:
                entrada = {"pregunta_id": r["pregunta_id"], "etiquetas_interpretadas": r["etiquetas_interpretadas"]}
                if r.get("retirar_etiquetas"):
                    entrada["retirar_etiquetas"] = r["retirar_etiquetas"]
            else:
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
        opciones_map = {o.id: o.texto for o in p.alternativas}
        siguiente_compacto = None
        if siguiente:
            siguiente_compacto = {"id": siguiente.id}
            if siguiente.redacciones:
                siguiente_compacto["redacciones"] = [{"id": r.id} for r in siguiente.redacciones]

        resp_compacta: dict = {
            "pregunta_id": respuesta.pregunta_id,
            "opciones": list(respuesta.opciones),
        }
        if respuesta.opciones:
            resp_compacta["alternativas_elegidas"] = [opciones_map[o] for o in respuesta.opciones if o in opciones_map]
        if respuesta.texto_libre:
            resp_compacta["texto_libre"] = respuesta.texto_libre

        ctx = {
            "banco_demostracion": self._banco.demostracion,
            "historial": historial_compacto,
            "intereses_vigentes": list(self._intereses_vigentes),
            "estado_pregunta": {
                "pausas": self._pausas_pregunta.get(p.id, 0),
                "reformulada": self._texto_reformulado is not None,
            },
            "pregunta_actual": {
                "id": p.id,
                "texto": self._texto_reformulado or textos_p[self._redaccion],
                "alternativas": [{"id": o.id, "texto": o.texto} for o in p.alternativas],
            },
            "respuesta": resp_compacta,
        }
        if self._intereses_no_reconocidos:
            ctx["intereses_no_reconocidos"] = list(self._intereses_no_reconocidos)
        if siguiente_compacto:
            ctx["siguiente"] = siguiente_compacto
        return ctx

    @staticmethod
    def _filtrar_contexto_entrevista_hibrida(ctx: dict) -> dict:
        """Lista blanca estricta para modo híbrido: solo campos mínimos de entrevista Bloques A/B."""
        claves_resp = ("pregunta_id", "opciones", "alternativas_elegidas", "texto_libre")
        claves_hist = (
            "pregunta_id",
            "alternativas_elegidas",
            "etiquetas_interpretadas",
            "intencion",
            "actividades_declaradas",
            "retirar_etiquetas",
        )
        filtrado: dict = {
            "banco_demostracion": bool(ctx.get("banco_demostracion")),
            "historial": [
                {k: deepcopy(entry[k]) for k in claves_hist if k in entry}
                for entry in (ctx.get("historial") or [])
                if isinstance(entry, dict)
            ],
            "intereses_vigentes": list(ctx.get("intereses_vigentes") or []),
            "estado_pregunta": deepcopy(ctx.get("estado_pregunta") or {}),
            "pregunta_actual": deepcopy(ctx.get("pregunta_actual") or {}),
            "respuesta": {
                k: deepcopy(ctx["respuesta"][k])
                for k in claves_resp
                if k in (ctx.get("respuesta") or {})
            },
        }
        if ctx.get("intereses_no_reconocidos"):
            filtrado["intereses_no_reconocidos"] = list(ctx["intereses_no_reconocidos"])
        if ctx.get("siguiente"):
            filtrado["siguiente"] = deepcopy(ctx["siguiente"])
        return filtrado

    def _activar_bloque_b_si_corresponde(self) -> str:
        if not self._banco.es_adaptativo or self._indice != len(self._banco.bloque_a):
            return ""
        area, detalle = seleccionar_area_bloque_b(
            self._historial,
            self._intereses_vigentes,
            list(self._banco.bloque_b),
            self._mapa_etiquetas_area,
        )
        self._area_predominante = area
        self._detalle_area_adaptativa = detalle
        self._recorrido.extend(self._banco.bloque_b[area])
        self._recorrido.extend(self._banco.bloque_c)
        if detalle.get("motivo") == "sin_etiquetas_bloque_a_respaldo_orden":
            return f"Aún no tenemos pistas claras de afinidad; exploremos con calma dos preguntas del área de {area}."
        return f"Se nota afinidad con el área de {area}. Profundicemos con dos preguntas más."

    def _responder_bloque_c(self, p: PreguntaBase, respuesta: RespuestaChat, opciones: dict[str, OpcionBase]) -> dict:
        if respuesta.texto_libre and not p.permite_texto_libre:
            raise ValueError("Alternativas o modalidad no autorizadas")
        if p.tipo_respuesta == "notas_cursos":
            if respuesta.opciones:
                raise ValueError("Esta pregunta espera notas por curso u omisión")
            cursos_validos = set(p.cursos)
            notas_registradas: dict[str, str] = {}
            if not respuesta.omitir:
                if not respuesta.notas:
                    raise ValueError("Indica tus notas o elige omitir")
                if set(respuesta.notas) - cursos_validos:
                    raise ValueError("Curso fuera de la lista autorizada")
                notas_registradas = {
                    curso: nota
                    for curso, nota in respuesta.notas.items()
                    if nota in ("AD", "A", "B", "C")
                }
                self._notas.update(notas_registradas)
            elegidas = [f"{c}: {n}" for c, n in (respuesta.notas or {}).items()]
            reaccion = (
                "Perfecto, podemos continuar aunque no indiques notas ahora."
                if respuesta.omitir or not notas_registradas
                else "Anotado cómo te va en esos cursos; continuemos con tu presupuesto."
            )
        else:
            if respuesta.notas is not None:
                raise ValueError("Esta pregunta no acepta notas por curso")
            if not respuesta.omitir and len(respuesta.opciones) != 1:
                raise ValueError("Selecciona exactamente una alternativa")
            if any(o not in opciones for o in respuesta.opciones):
                raise ValueError("Alternativas o modalidad no autorizadas")
            elegidas = [opciones[o].texto for o in respuesta.opciones]
            if not respuesta.omitir:
                opt = opciones[respuesta.opciones[0]]
                valor = opt.valor_solicitud
                if p.campo_solicitud == "presupuesto" and isinstance(valor, dict):
                    self._presupuesto_rango = valor.get("presupuesto_rango")
                    self._presupuesto_mensual_soles = (
                        float(valor["presupuesto_mensual_soles"])
                        if valor.get("presupuesto_mensual_soles") is not None
                        else None
                    )
                    reaccion = "Gracias por compartir tu presupuesto referencial."
                elif p.campo_solicitud == "preferencia":
                    self._preferencia = str(valor) if valor is not None else opt.texto
                    reaccion = "Anotada tu preferencia para después del colegio."
                elif p.campo_solicitud == "preocupacion":
                    self._preocupacion = str(valor) if valor is not None else opt.texto
                    reaccion = "Gracias por contarnos qué te preocupa al decidir."
                else:
                    reaccion = "Gracias por tu respuesta."
            else:
                reaccion = "Perfecto, dejamos ese dato como no indicado sin penalizar."

        total = self._banco.total_preguntas
        self._historial.append(
            {
                "pregunta_id": p.id,
                "tipo_respuesta": p.tipo_respuesta,
                "opciones": list(respuesta.opciones),
                "alternativas_elegidas": elegidas,
                "texto_libre": "",
                "etiquetas_interpretadas": [],
                "retirar_etiquetas": [],
                "actividades_declaradas": [],
                "intereses_no_reconocidos": [],
                "intencion": "omitir" if respuesta.omitir else "responder",
                "omitida": bool(respuesta.omitir),
            }
        )
        self._indice += 1
        self._turno_seq += 1
        self._duda_resuelta = ""
        self._esperando_misma_pregunta = False
        self._ultima_intencion = "omitir" if respuesta.omitir else "responder"
        self._estado = "lista_para_orientar" if self._indice == total else "entrevistando"
        self._reaccion = reaccion
        self._transicion = (
            "Pasemos a la siguiente pregunta de tu contexto."
            if self._indice < total
            else "Ya completamos el recorrido; revisemos tus alternativas."
        )
        self._redaccion = "base"
        self._ultima_traza = {
            "pregunta_id": p.id,
            "origen": "determinista",
            "validacion_ok": True,
            "motivo_respaldo": None,
            "latencia_ms": 0.0,
            "tokens": 0,
            "intencion_detectada": self._ultima_intencion,
            "requiere_conservar_turno": False,
            "actividades_declaradas": [],
            "etiquetas_validadas": [],
            "intereses_no_reconocidos": [],
            "decision_avance": "avanzar_pregunta",
        }
        self._trazas_laboratorio.append(self._ultima_traza)
        return self._vista()

    def responder(self, valor, *, prompt_sistema=None, autorizar_turno_llm: bool | None = None):
        try:
            respuesta = RespuestaChat.model_validate(valor)
        except ValueError:
            raise ValueError("Respuesta conversacional inválida") from None
        with self._lock:
            if self._estado != "entrevistando" or respuesta.turno_id != self._turno_actual():
                raise ValueError("Turno cerrado, repetido o desactualizado")
            p = self._recorrido[self._indice]
            if respuesta.pregunta_id != p.id:
                raise ValueError("Pregunta fuera del turno actual")
            opciones = {o.id: o for o in p.alternativas}
            if p.tipo_respuesta != "situacion":
                return self._responder_bloque_c(p, respuesta, opciones)
            if respuesta.notas is not None:
                raise ValueError("Notas por curso solo aplican en la pregunta correspondiente")
            if any(o not in opciones for o in respuesta.opciones) or (
                respuesta.texto_libre and not p.permite_texto_libre
            ):
                raise ValueError("Alternativas o modalidad no autorizadas")

            total = self._banco.total_preguntas
            if respuesta.omitir:
                self._entradas_retenidas.pop(p.id, None)
                self._historial.append(
                    {
                        "pregunta_id": p.id,
                        "tipo_respuesta": p.tipo_respuesta,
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
                self._texto_reformulado = None
                self._esperando_misma_pregunta = False
                self._ultima_intencion = "omitir"
                nota_area = self._activar_bloque_b_si_corresponde()
                self._estado = "lista_para_orientar" if self._indice == total else "entrevistando"
                self._reaccion = "Perfecto, dejamos esta pregunta de lado sin problema."
                self._transicion = nota_area or (
                    "Pasemos a la siguiente parte del recorrido."
                    if self._indice < total
                    else "Ya estamos listos para revisar tus alternativas."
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

            reintento_pendiente = (
                self._usar_llm
                and not respuesta.opciones
                and p.id in self._entradas_retenidas
                and normalizar(texto)
                in ("reintentar", "reintenta", "volver a intentar", "intentar de nuevo", "reintentar interpretacion")
            )
            if reintento_pendiente:
                texto = self._entradas_retenidas[p.id]["texto_libre"]
                respuesta = RespuestaChat(
                    turno_id=respuesta.turno_id,
                    pregunta_id=p.id,
                    texto_libre=texto,
                )

            ya_respondio_en_pausa = (
                self._esperando_misma_pregunta
                and not respuesta.opciones
                and bool(_PATRON_YA_RESPONDIO.search(texto))
                and "?" not in texto
                and "¿" not in texto
                and not _PATRON_PREGUNTA_CONCEPTUAL.search(texto)
                and not _detectar_duda_local(texto)
            )
            solo_ya_respondio = ya_respondio_en_pausa and len(texto.split()) <= 5

            siguiente = self._recorrido[self._indice + 1] if self._indice + 1 < len(self._recorrido) else None
            contexto = self._contexto_compacto_llm(p, respuesta, siguiente)
            if self._permitir_hibrido_jurado:
                contexto = self._filtrar_contexto_entrevista_hibrida(contexto)
                autorizar_hibrido = (
                    autorizar_turno_llm is not False
                    and self._llamadas_hibridas_realizadas < self._max_llamadas_hibridas
                )
            else:
                autorizar_hibrido = autorizar_turno_llm is not False
            autorizar_llamada = (
                self._usar_llm
                and autorizar_hibrido
                and (bool(texto) or self._llm_en_alternativas)
                and not solo_ya_respondio
            )
            if autorizar_llamada and self._permitir_hibrido_jurado:
                self._llamadas_hibridas_realizadas += 1
            if solo_ya_respondio:
                voz = {
                    "intencion": "responder",
                    "frase": "Entendido, conservo lo que ya compartiste y seguimos con la siguiente parte.",
                    "respuesta_duda": "",
                    "transicion": (
                        "Pasemos al siguiente escenario."
                        if siguiente is not None
                        else "Ya estamos listos para revisar tus alternativas."
                    ),
                    "reformulacion": "",
                    "profundizar": False,
                    "etiquetas": [],
                    "retirar_etiquetas": [],
                    "actividades_declaradas": [],
                    "no_reconocidos": [],
                    "evidencia_etiquetas": {},
                    "requiere_conservar_turno": False,
                    "redaccion_id": "base",
                    "alerta_bienestar": False,
                    "fallo_tecnico": False,
                    "categoria_error": None,
                    "traza": {
                        "origen": "determinista",
                        "validacion_ok": True,
                        "motivo_respaldo": None,
                        "fallo_tecnico": False,
                        "categoria_error": None,
                        "latencia_ms": 0.0,
                        "tokens": 0,
                        "intencion_detectada": "responder",
                        "requiere_conservar_turno": False,
                        "actividades_declaradas": [],
                        "etiquetas_validadas": [],
                        "intereses_no_reconocidos": [],
                    },
                }
            else:
                voz = self._entrevistador.conversar(
                    contexto,
                    autorizar_envio=autorizar_llamada,
                    prompt_sistema=prompt_sistema,
                    etiquetas_contexto=self._etiquetas_banco,
                    evidencias_vigentes=self._evidencias_actividades,
                )
            traza = dict(voz.get("traza") or {})
            traza.setdefault("pregunta_id", p.id)
            if voz["alerta_bienestar"]:
                self._entradas_retenidas.pop(p.id, None)
                self._estado, self._reaccion, self._transicion, self._duda_resuelta = "apoyo", APOYO, "", ""
                traza["decision_avance"] = "apoyo"
                self._ultima_traza = traza
                self._trazas_laboratorio.append(traza)
                return self._vista()

            pausas = self._pausas_pregunta.get(p.id, 0)
            solo_botones = bool(respuesta.opciones) and not texto.strip()
            fallo_libre_sin_opciones = (
                self._usar_llm
                and bool(voz.get("fallo_tecnico"))
                and not respuesta.opciones
                and bool(texto.strip())
                and voz.get("intencion") not in ("solicitar_explicacion", "desvio", "omitir")
                and not (self._esperando_misma_pregunta and pausas >= MAX_PAUSAS_POR_PREGUNTA)
            )
            if fallo_libre_sin_opciones:
                cat_err = str(voz.get("categoria_error") or "indisponible")
                self._entradas_retenidas[p.id] = {
                    "texto_libre": texto,
                    "categoria_error": cat_err,
                }
                self._turno_seq += 1
                self._duda_resuelta = ""
                self._esperando_misma_pregunta = True
                self._ultima_intencion = "error_tecnico"
                if cat_err == "cuota_429":
                    self._reaccion = (
                        "No pude analizar tu respuesta ahora por límite temporal de consultas; la dejé guardada."
                    )
                elif cat_err == "autenticacion":
                    self._reaccion = (
                        "No pude consultar el servicio de interpretación por configuración de acceso; tu texto quedó guardado."
                    )
                else:
                    self._reaccion = (
                        "Hubo un problema técnico momentáneo al interpretar tu respuesta; la dejé guardada para no perderla."
                    )
                self._transicion = (
                    "Puedes escribir 'reintentar', reformular con otras palabras, elegir una opción o usar /omitir."
                )
                traza["decision_avance"] = "conservar_turno_error_tecnico"
                traza["entrada_retenida"] = True
                self._ultima_traza = traza
                self._trazas_laboratorio.append(traza)
                return self._vista()

            self._entradas_retenidas.pop(p.id, None)
            if solo_botones:
                intencion = "responder"
                duda = ""
                retiradas = []
                actividades_decl = []
                no_reconocidos = []
                etiquetas_turno = list(dict.fromkeys(e for o in respuesta.opciones for e in opciones[o].etiquetas))
                traza["intencion_detectada"] = intencion
                traza["requiere_conservar_turno"] = False
                traza["actividades_declaradas"] = []
                traza["etiquetas_validadas"] = list(etiquetas_turno)
                traza["intereses_no_reconocidos"] = []
            else:
                intencion = voz.get("intencion", "responder")
                duda = (voz.get("respuesta_duda") or "").strip()
                retiradas = list(voz.get("retirar_etiquetas") or [])
                actividades_decl = list(voz.get("actividades_declaradas") or [])
                no_reconocidos = list(voz.get("no_reconocidos") or [])
                etiquetas_turno = list(
                    dict.fromkeys([*voz["etiquetas"], *(e for o in respuesta.opciones for e in opciones[o].etiquetas)])
                )
                if respuesta.opciones and voz.get("fallo_tecnico"):
                    traza["opcion_guardada_sin_llm"] = True
                    voz["frase"] = "Anoté la alternativa que elegiste y conservé tu comentario."
                    intencion = "responder"
                    duda = ""
                elif ya_respondio_en_pausa:
                    intencion = "responder"
                    duda = ""
                ev_mapa = voz.get("evidencia_etiquetas") or {}
                for tag in etiquetas_turno:
                    fuentes = ev_mapa.get(tag) or [a for a in actividades_decl if a and a not in no_reconocidos]
                    if tag in voz["etiquetas"] and fuentes:
                        lista_ev = self._evidencias_actividades.setdefault(tag, [])
                        for f in fuentes:
                            if f not in lista_ev:
                                lista_ev.append(f)
            self._actualizar_intereses_vigentes(p.id, intencion, etiquetas_turno, retiradas)
            for tag in retiradas:
                self._evidencias_actividades.pop(tag, None)
            self._registrar_no_reconocidos(no_reconocidos)
            pausas = self._pausas_pregunta.get(p.id, 0)
            conservar_turno = (
                (
                    intencion in ("solicitar_explicacion", "desvio", "respuesta_parcial")
                    or (intencion == "incertidumbre" and bool(voz.get("requiere_conservar_turno")))
                    or bool(voz.get("profundizar"))
                )
                and not respuesta.opciones
                and not ya_respondio_en_pausa
                and pausas < MAX_PAUSAS_POR_PREGUNTA
            )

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
                ref_limpia = (voz.get("reformulacion") or "").strip()
                if ref_limpia and ref_limpia != p.texto:
                    self._texto_reformulado = ref_limpia
                else:
                    siguiente_red = next((r.id for r in p.redacciones if r.id != self._redaccion), None)
                    if siguiente_red is not None:
                        self._redaccion = siguiente_red
                        self._texto_reformulado = None
                traza["reformulada"] = bool(self._texto_reformulado or self._redaccion != "base")
                traza["decision_avance"] = "conservar_turno"
                self._ultima_traza = traza
                self._trazas_laboratorio.append(traza)
                return self._vista()

            self._historial.append(
                {
                    "pregunta_id": p.id,
                    "tipo_respuesta": p.tipo_respuesta,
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
            self._texto_reformulado = None
            self._esperando_misma_pregunta = False
            self._ultima_intencion = intencion
            nota_area = self._activar_bloque_b_si_corresponde()
            self._estado = "lista_para_orientar" if self._indice == total else "entrevistando"
            self._reaccion = voz["frase"]
            self._transicion = nota_area or voz["transicion"]
            if self._indice == total - len(self._banco.bloque_c) and self._banco.es_adaptativo:
                self._transicion = self._banco.mensajes_bloque.get("C", self._transicion)
            self._redaccion = "base" if nota_area else voz["redaccion_id"]
            traza["decision_avance"] = "avanzar_pregunta"
            self._ultima_traza = traza
            self._trazas_laboratorio.append(traza)
            return self._vista()

    def _construir_solicitud(self, *, reinterpretar_texto: bool) -> Solicitud:
        escenarios = [
            {
                "id": r["pregunta_id"],
                "opciones": list(r["opciones"]) if reinterpretar_texto else [],
                "texto_libre": (r["texto_libre"] or None) if reinterpretar_texto else None,
            }
            for r in self._historial
            if r.get("tipo_respuesta", "situacion") == "situacion"
        ]
        return Solicitud(
            escenarios=escenarios,
            intereses=[] if reinterpretar_texto else list(self._intereses_vigentes) + list(self._intereses_no_reconocidos),
            notas=dict(self._notas),
            presupuesto_rango=self._presupuesto_rango,
            presupuesto_mensual_soles=self._presupuesto_mensual_soles,
            preferencia=self._preferencia,
            preocupacion=self._preocupacion,
        )

    def solicitud(self):
        """Puente canónico: no confía en etiquetas enviadas por el navegador."""
        with self._lock:
            if self._estado not in ("lista_para_orientar", "aclarando", "finalizada"):
                raise ValueError("La conversación no está lista para orientar")
            return Solicitud(
                escenarios=[
                    {"id": r["pregunta_id"], "opciones": r["opciones"], "texto_libre": r["texto_libre"] or None}
                    for r in self._historial
                    if r.get("tipo_respuesta", "situacion") == "situacion"
                ],
                notas=dict(self._notas),
                presupuesto_rango=self._presupuesto_rango,
                presupuesto_mensual_soles=self._presupuesto_mensual_soles,
                preferencia=self._preferencia,
                preocupacion=self._preocupacion,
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
            solicitud = self._construir_solicitud(reinterpretar_texto=reinterpretar_texto)
            resultado = flujo.orientar(solicitud)
            self._ultimo_resultado_ia = {
                "llamadas": int(resultado.get("llamadas", 0) or 0),
                "respaldo": bool(resultado.get("respaldo", False)),
                "estado": resultado.get("estado"),
            }
            if resultado.get("estado") != "apoyo" and "perfil" in resultado:
                evid = resultado["perfil"].setdefault("evidencias", {})
                for tag, acts in self._evidencias_actividades.items():
                    if tag in resultado["perfil"].get("intereses", []) and acts:
                        evid.setdefault(tag, []).append(
                            f"Actividad declarada en entrevista: {'; '.join(acts[:3])}"
                        )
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
