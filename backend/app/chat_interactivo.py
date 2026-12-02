"""Laboratorio interactivo por consola reutilizando el núcleo real de TuRumbo."""

from __future__ import annotations

import argparse
import io
import json
import os
import re
from pathlib import Path
from types import SimpleNamespace
from typing import Callable, TextIO
import sys

from app.aclaraciones import TIPOS
from app.agentes.analista import Analista
from app.agentes.buscador import Buscador
from app.agentes.entrevistador import (
    _FRASES_RESPALDO,
    _PATRON_OMITIR,
    _TRANSICIONES_RESPALDO,
    Entrevistador,
    _clasificar_intencion_local,
    _indice_pregunta,
)
from app.agentes.explicador import Explicador
from app.agentes.verificador import Verificador
from app.catalogo_manantial import convertir_carrera
from app.conocimiento import CatalogoEnMemoria
from app.contrato_publico import orientacion_publica
from app.dialogo import BancoPreguntas, SesionConversacion
from app.grounding import PaqueteGrounding, construir_grounding
from app.llm import LLMClient, LLMConfig
from app.modelos import Carrera, Perfil
from app.orquestador import Orquestador
from app.proveedores import (
    OLLAMA_BASE_LOCAL,
    crear_cliente_aprobado,
    crear_cliente_ollama_local,
    inspeccionar_ollama_local,
)
from app.vocabulario import Vocabulario, normalizar

BANCO_DEMO = Path(__file__).resolve().parents[1] / "fixtures" / "banco-demo.json"
RUTA_ENV = Path(__file__).resolve().parents[1] / ".env"

MODOS_LABORATORIO = ("simulado", "modelo_local", "api_real")


def crear_catalogo_laboratorio() -> CatalogoEnMemoria:
    """Catálogo sintético independiente para pruebas interactivas locales (sin CSV Manantial)."""
    filas = [
        {
            "id": "LAB-TEC-01",
            "nombre": "Técnico en Diseño y Prototipado Digital",
            "tipo": "Programa técnico",
            "area": "Tecnología y Diseño Aplicado",
            "duracion_anios": "2",
            "pension_mensual_min_soles_ref": "120",
            "pension_mensual_max_soles_ref": "380",
            "requisitos": "Secundaria completa y portafolio básico de ideas prácticas",
            "cursos_relacionados": "Arte y Cultura; Matemática; Educación para el Trabajo",
            "intereses_afines": "crear prototipos; explorar materiales",
            "salidas_laborales": "Asistente de prototipado rápido; técnico de taller digital",
        },
        {
            "id": "LAB-UNI-02",
            "nombre": "Ingeniería en Materiales y Manufactura",
            "tipo": "Carrera universitaria",
            "area": "Ingeniería y Ciencia de Materiales",
            "duracion_anios": "5",
            "pension_mensual_min_soles_ref": "0",
            "pension_mensual_max_soles_ref": "650",
            "requisitos": "Secundaria completa y evaluación de ingreso",
            "cursos_relacionados": "Física; Química; Matemática",
            "intereses_afines": "explorar materiales",
            "salidas_laborales": "Especialista en ensayo de materiales; ingeniero de laboratorio",
        },
        {
            "id": "LAB-TEC-03",
            "nombre": "Técnico en Fabricación de Maquetas y Modelos",
            "tipo": "Programa técnico",
            "area": "Producción y Diseño Industrial",
            "duracion_anios": "3",
            "pension_mensual_min_soles_ref": "80",
            "pension_mensual_max_soles_ref": "290",
            "requisitos": "Secundaria completa",
            "cursos_relacionados": "Educación para el Trabajo; Matemática",
            "intereses_afines": "crear prototipos",
            "salidas_laborales": "Técnico modelador; desarrollador de prototipos funcionales",
        },
        {
            "id": "LAB-UNI-04",
            "nombre": "Gestión de Proyectos Comunitarios",
            "tipo": "Carrera universitaria",
            "area": "Ciencias Sociales y Gestión",
            "duracion_anios": "5",
            "pension_mensual_min_soles_ref": "150",
            "pension_mensual_max_soles_ref": "700",
            "requisitos": "Secundaria completa",
            "cursos_relacionados": "Comunicación; Desarrollo Personal",
            "intereses_afines": "organizar actividades sociales",
            "salidas_laborales": "Coordinador de proyectos locales; gestor educativo",
        },
    ]
    datos = dict(convertir_carrera(f) for f in filas)
    return CatalogoEnMemoria(datos)


def diagnostico_laboratorio(perfil: Perfil, carreras: list[Carrera]) -> dict:
    """Diagnóstico determinista de ensayo compatible con SesionAclaracion."""
    datos = [c.datos_catalogo for c in carreras]
    candidatos = [
        ("preferencia", not perfil.preferencia, sorted({TIPOS[d["tipo"]] for d in datos if d["tipo"] in TIPOS})),
        (
            "intereses",
            not perfil.intereses,
            sorted({t.strip() for d in datos for t in d.get("intereses_afines", "").split(";") if t.strip()}),
        ),
        (
            "presupuesto_max_soles",
            perfil.presupuesto_max_soles is None,
            sorted(
                {
                    d[k]
                    for d in datos
                    for k in ("pension_mensual_min_soles_ref", "pension_mensual_max_soles_ref")
                    if k in d
                }
            ),
        ),
    ]
    return {
        "ambiguedades": [
            {"campo": campo, "motivo": "informacion_insuficiente", "valores_autorizados": valores}
            for campo, pendiente, valores in candidatos
            if pendiente and 2 <= len(valores) <= 8
        ]
    }


class TransporteLaboratorioSimulado:
    """Transporte sin llamadas externas que simula respuestas variadas e intenciones conversacionales."""

    def __init__(self, etiquetas_validas: set[str]):
        self.chat = SimpleNamespace(completions=self)
        self.etiquetas_validas = set(etiquetas_validas)
        self.trazas: list[dict] = []

    def _responder_chat(self, contexto: dict) -> dict:
        actual = contexto.get("pregunta_actual") or {}
        idx = _indice_pregunta(actual.get("id", "e1"))
        respuesta = contexto.get("respuesta") or {}
        texto = (respuesta.get("texto_libre") or "").strip()
        opciones = list(respuesta.get("opciones") or [])
        vigentes = list(contexto.get("intereses_vigentes") or [])
        siguiente = contexto.get("siguiente") or {}
        redacciones_sig = {r["id"] for r in siguiente.get("redacciones", [])}
        red_id = "cercana" if "cercana" in redacciones_sig else "base"

        texto_norm = normalizar(texto)
        intencion, duda = _clasificar_intencion_local(texto, opciones)
        etiquetas: list[str] = []
        retirar: list[str] = []

        if intencion == "responder" and texto:
            es_cambio = bool(re.search(r"\b(?:ya no|antes|cambi[eé]|descarto|prefiero ahora|mejor)\b", texto_norm))
            for tag in sorted(self.etiquetas_validas):
                tag_norm = normalizar(tag)
                if tag_norm in texto_norm or any(tok in texto_norm for tok in tag_norm.split() if len(tok) >= 6):
                    if re.search(rf"\b(?:ya no|no quiero|detesto|descarto)\b[^,.;]*\b{re.escape(tag_norm)}\b", texto_norm):
                        retirar.append(tag)
                    elif es_cambio and tag in vigentes and f"ahora {tag_norm}" not in texto_norm:
                        retirar.append(tag)
                    else:
                        etiquetas.append(tag)
            if es_cambio and not retirar and vigentes:
                retirar = [t for t in vigentes if t not in etiquetas][:2]
            if retirar:
                intencion = "cambiar_opinion"
                frase = "Entendido, ajustamos tus preferencias dejando de lado lo anterior."
            elif re.search(r"\b(?:no s[eé]|todav[ií]a|indecis|explorando|no conozco)\b", texto_norm) and not etiquetas:
                intencion = "incertidumbre"
                frase = "Está totalmente bien explorar sin presiones mientras vamos viendo opciones."
            elif etiquetas:
                frase = f"Qué buena pista sobre {etiquetas[0]}; suma claridad a tu búsqueda."
            else:
                frase = _FRASES_RESPALDO[idx]
        elif intencion == "solicitar_explicacion":
            frase = "Buena consulta; aclaramos esto antes de continuar."
            red_id = "base"
        elif intencion == "desvio":
            frase = "No pasa nada por comentar algo distinto; cuando gustes retomamos tu exploración."
            red_id = "base"
        elif intencion == "omitir":
            frase = "De acuerdo, saltamos esta pregunta sin problema."
        else:
            frase = _FRASES_RESPALDO[idx]

        return {
            "intencion": intencion,
            "actividades_declaradas": [t for t in etiquetas if t not in retirar][:5],
            "etiquetas": [t for t in etiquetas if t not in retirar][:5],
            "retirar_etiquetas": retirar[:5],
            "requiere_conservar_turno": intencion in ("solicitar_explicacion", "desvio"),
            "frase": frase[:180],
            "respuesta_duda": duda[:320],
            "transicion": _TRANSICIONES_RESPALDO[idx][:180],
            "redaccion_id": red_id if red_id in ({"base"} | redacciones_sig) else "base",
            "alerta_bienestar": False,
        }

    def create(self, **kwargs):
        system = kwargs["messages"][0]["content"]
        user = json.loads(kwargs["messages"][1]["content"])
        if "pregunta_actual" in user and "respuesta" in user:
            valor = self._responder_chat(user)
            agente = "entrevistador_chat"
        elif "pregunta_id" in user:
            valor = {"frase": _FRASES_RESPALDO[0], "etiquetas": [], "alerta_bienestar": False}
            agente = "entrevistador_reaccion"
        elif "explicaciones" in system:
            exps = []
            for cam in user.get("caminos", []):
                cid = cam["carrera_id"]
                trazas = cam.get("evidencias_trazables") or []
                evs = [t["evidencia_id"] for t in trazas]
                if cam.get("requiere_abstencion"):
                    exps.append(
                        {
                            "carrera_id": cid,
                            "por_que_tu": "Aún faltan pistas declaradas para afirmar afinidad; conviene revisarla como alternativa exploratoria.",
                            "siguiente_paso": "Revisa su plan de estudios y cuéntale a tu tutor qué parte te despierta curiosidad.",
                            "evidencia_ids": [e for e in evs if e.endswith("-ABSTENCION")][:1] or evs[:1],
                        }
                    )
                else:
                    match_ev = next((t for t in trazas if "-INF-" in t["evidencia_id"] or "-PREF-" in t["evidencia_id"]), None)
                    pista = match_ev["texto"] if match_ev else "tus intereses declarados"
                    exps.append(
                        {
                            "carrera_id": cid,
                            "por_que_tu": f"Conecta con tu recorrido actual ({pista[:120]}) dentro del área de {cam['hechos_carrera'].get('area') or 'ensayo'}.",
                            "siguiente_paso": "Explora los cursos iniciales y conversa en casa sobre esta alternativa.",
                            "evidencia_ids": [e for e in evs if "-ABSTENCION" not in e][:3],
                        }
                    )
            valor = {
                "explicaciones": exps,
                "respuesta_preocupacion": "Es normal tener dudas; estas rutas referenciales sirven para comparar con calma.",
                "familia": "Estas tres alternativas orientan la conversación familiar sin imponer una decisión definitiva.",
            }
            agente = "explicador"
        else:
            valor = {"aprobado": True, "errores": [], "correcciones": [], "severidad": "ninguna"}
            agente = "verificador"
        self.trazas.append({"agente": agente, "salida": valor})
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(valor, ensure_ascii=False)))],
            usage=None,
        )


def _leer_env_seguro(ruta: Path = RUTA_ENV) -> dict[str, str]:
    from dotenv import dotenv_values

    if not ruta.exists():
        raise ValueError("No existe el archivo backend/.env para el perfil api_real")
    os.environ["LANGSMITH_TRACING"] = "false"
    os.environ["LANGCHAIN_TRACING_V2"] = "false"
    return {k: v for k, v in dotenv_values(stream=io.StringIO(ruta.read_text(encoding="utf-8-sig")), interpolate=False).items() if v is not None}


def construir_entorno_laboratorio(
    *,
    modo: str = "simulado",
    banco_path: Path = BANCO_DEMO,
    modelo_local: str | None = None,
    ollama_base_url: str = OLLAMA_BASE_LOCAL,
    autorizar_api_real: bool = False,
) -> dict:
    """Construye los agentes reales de TuRumbo según el perfil de ejecución seleccionado."""
    if modo not in MODOS_LABORATORIO:
        raise ValueError("Perfil inválido; usa simulado, modelo_local o api_real")
    banco = BancoPreguntas.cargar(banco_path)
    catalogo = crear_catalogo_laboratorio()
    etiquetas_banco = {e for p in banco.preguntas for o in p.alternativas for e in o.etiquetas}
    etiquetas_cat = set()
    for d in catalogo.snapshot().values():
        etiquetas_cat.update(x.strip() for x in d.get("intereses_afines", "").split(";") if x.strip())
    vocabulario = Vocabulario(etiquetas_banco | etiquetas_cat)

    if modo == "simulado":
        transporte = TransporteLaboratorioSimulado(set(vocabulario.intereses))
        cliente = LLMClient(LLMConfig("simulado-laboratorio", "sin-clave-real"), transporte)
        autorizar_llm = True
    elif modo == "modelo_local":
        info = inspeccionar_ollama_local(ollama_base_url)
        if not info["disponible"]:
            raise RuntimeError(f"Ollama local no está disponible en {info['base_url']}: {info['detalle']}")
        elegido = modelo_local or info["modelo_sugerido"]
        if not elegido or elegido not in info["modelos"]:
            raise RuntimeError(
                f"Modelo local no instalado en Ollama ({elegido}). Modelos detectados: {info['modelos']}. No se descargarán modelos automáticamente."
            )
        cliente = crear_cliente_ollama_local(modelo=elegido, base_url=ollama_base_url)
        autorizar_llm = True
    else:
        if not autorizar_api_real:
            raise ValueError("El perfil api_real exige confirmación explícita mediante --autorizar-api-real")
        if not banco.demostracion:
            raise ValueError("api_real bloqueado para bancos no marcados como demostración")
        values = _leer_env_seguro()
        values.setdefault("LLM_OPERATION_MODE", "pruebas_sinteticas")
        values["LLM_STUDENT_PRODUCTION_APPROVED"] = "false"
        values["LLM_STUDENT_ELIGIBLE_PROVIDERS"] = "[]"
        cliente = crear_cliente_aprobado(values)
        autorizar_llm = True

    entrevistador = Entrevistador(cliente, vocabulario.intereses)
    analista = Analista(vocabulario, entrevistador, opciones=banco.mapa_opciones())
    flujo = Orquestador(
        analista,
        Buscador(catalogo),
        Explicador(cliente, autorizar_envio=autorizar_llm),
        Verificador(cliente, autorizar_envio=autorizar_llm),
        repositorio=catalogo,
        entrevistador=entrevistador,
    )
    sesion = SesionConversacion(
        banco,
        entrevistador,
        permitir_llm_sintetico=(modo != "modelo_local" and autorizar_llm),
        permitir_llm_local=(modo == "modelo_local"),
        llm_en_alternativas=False,
        catalogo=catalogo,
    )
    return {
        "modo": modo,
        "banco": banco,
        "catalogo": catalogo,
        "vocabulario": vocabulario,
        "cliente": cliente,
        "entrevistador": entrevistador,
        "flujo": flujo,
        "sesion": sesion,
    }


def _parsear_entrada_pregunta(texto: str, vista: dict) -> dict:
    pregunta = vista["siguiente_pregunta"]
    alternativas = pregunta["alternativas"]
    crudo = texto.strip()
    if crudo in ("/omitir", "omitir"):
        return {"turno_id": vista["turno_id"], "pregunta_id": pregunta["id"], "omitir": True}

    if pregunta.get("tipo_respuesta") == "notas_cursos":
        notas: dict[str, str] = {}
        for trozo in re.split(r"[,;\n]+", crudo):
            if ":" in trozo:
                curso, val = [x.strip() for x in trozo.split(":", 1)]
                if curso and val:
                    notas[curso] = val
        if notas:
            return {"turno_id": vista["turno_id"], "pregunta_id": pregunta["id"], "notas": notas}

    parte_op = crudo
    parte_libre = ""
    if "|" in crudo:
        parte_op, parte_libre = [s.strip() for s in crudo.split("|", 1)]

    tokens = [t.strip() for t in re.split(r"[\s,]+", parte_op) if t.strip()]
    mapa_ids = {o["id"]: o["id"] for o in alternativas}
    elegidas: list[str] = []
    es_seleccion = bool(tokens) and all(
        (tok.isdigit() and 1 <= int(tok) <= len(alternativas)) or tok in mapa_ids
        for tok in tokens
    )
    if es_seleccion:
        for tok in tokens:
            op_id = alternativas[int(tok) - 1]["id"] if tok.isdigit() else mapa_ids[tok]
            if op_id not in elegidas:
                elegidas.append(op_id)
        return {
            "turno_id": vista["turno_id"],
            "pregunta_id": pregunta["id"],
            "opciones": elegidas,
            "texto_libre": parte_libre or None,
        }

    return {
        "turno_id": vista["turno_id"],
        "pregunta_id": pregunta["id"],
        "texto_libre": crudo,
    }


class ControladorChatInteractivo:
    """Controlador de consola desacoplado para prueba manual en PowerShell y pruebas automatizadas."""

    def __init__(self, fabrica_entorno: Callable[[], dict], *, inspeccionar: bool = False, out: TextIO = sys.stdout):
        self.fabrica_entorno = fabrica_entorno
        self.inspeccionar = inspeccionar
        self.out = out
        self.entorno = self.fabrica_entorno()
        self.ultima_salida: dict | None = None
        self.ultimo_grounding: PaqueteGrounding | None = None
        self.activo = True

    def _emitir(self, texto: str = "") -> None:
        print(texto, file=self.out)

    def iniciar(self) -> None:
        self._emitir(f"=== Laboratorio TuRumbo (perfil: {self.entorno['modo']}, modelo: {self.entorno['cliente'].config.model}) ===")
        self._emitir("Comandos: /omitir | /inspeccionar | /estado | /modo | /reiniciar | /ayuda | /salir")
        self._mostrar_turno_actual()

    def _mostrar_turno_actual(self) -> None:
        vista = self.entorno["sesion"].vista()
        estado = vista["estado_conversacion"]
        self._emitir(f"\n[Rumbo]: {vista['reaccion_rumbo']}")
        if vista.get("duda_resuelta") and vista["duda_resuelta"] != vista["reaccion_rumbo"]:
            self._emitir(f"[Duda aclarada]: {vista['duda_resuelta']}")
        if vista.get("transicion"):
            self._emitir(f"[Rumbo ->]: {vista['transicion']}")
        if estado == "apoyo":
            self._emitir("[ALERTA DE APOYO]: Recorrido detenido de forma segura.")
            return
        if estado == "entrevistando" and vista["siguiente_pregunta"]:
            p = vista["siguiente_pregunta"]
            prog = vista["progreso"]
            pausa_txt = " (misma pregunta tras consulta/desvío)" if vista.get("esperando_respuesta_misma_pregunta") else ""
            self._emitir(f"\nPregunta {p['id']} ({prog['respondidas']}/{prog['total']}){pausa_txt}: {p['texto']}")
            for idx, alt in enumerate(p["alternativas"], 1):
                self._emitir(f"  {idx}. {alt['texto']} [{alt['id']}]")
            if p.get("permite_texto_libre"):
                self._emitir("  (Escribe número/s como '1', texto libre, '1 | comentario' o '/omitir')")
        elif estado == "aclarando" and vista.get("aclaracion"):
            ac = vista["aclaracion"]
            self._emitir(
                f"\nAclaración opcional ({ac['preguntas_realizadas']}/{ac['max_preguntas']} - {ac['motivo_aclaracion']}): "
                f"{ac['pregunta_aclaracion']}"
            )
            for idx, op in enumerate(ac["opciones_aclaracion"], 1):
                self._emitir(f"  {idx}. {op['etiqueta']} [{op['id']}]")
            self._emitir("  (Elige número o '/omitir')")

    def _mostrar_inspeccion(self) -> None:
        ses = self.entorno["sesion"]
        vista = ses.vista()
        info = ses.inspeccion_laboratorio() if hasattr(ses, "inspeccion_laboratorio") else {}
        traza = info.get("ultima_traza") or {}
        self._emitir("\n--- Inspección interna de agentes (solo laboratorio) ---")
        if traza:
            self._emitir(
                f"  Origen respuesta: {traza.get('origen')} | Validación OK: {traza.get('validacion_ok')} | "
                f"Latencia turno: {traza.get('latencia_ms', 0.0):.1f} ms | Tokens turno: {traza.get('tokens', 0)}"
            )
            if traza.get("motivo_respaldo"):
                self._emitir(f"  Motivo respaldo: {traza.get('motivo_respaldo')}")
            self._emitir(
                f"  Intención detectada: {traza.get('intencion_detectada')} | "
                f"Decisión avance: {traza.get('decision_avance')} (conservar_turno={traza.get('requiere_conservar_turno')})"
            )
            self._emitir(
                f"  Evidencias turno: actividades_declaradas={traza.get('actividades_declaradas', [])}, "
                f"etiquetas_validadas={traza.get('etiquetas_validadas', [])}, "
                f"no_reconocidos={traza.get('intereses_no_reconocidos', [])}"
            )
        else:
            self._emitir(f"  Última intención: {vista.get('ultima_intencion')}")
        self._emitir(f"  Intereses vigentes: {info.get('intereses_vigentes', list(ses._intereses_vigentes))}")
        self._emitir(f"  Intereses no reconocidos: {info.get('intereses_no_reconocidos', [])}")
        self._emitir(f"  Cambios de opinión: {info.get('cambios_opinion', list(ses._cambios_opinion))}")
        if info.get("ultimo_turno"):
            ultimo = info["ultimo_turno"]
            self._emitir(
                f"  Último turno ({ultimo['pregunta_id']}): etiquetas={ultimo['etiquetas_interpretadas']}, "
                f"retiradas={ultimo['retirar_etiquetas']}, omitida={ultimo['omitida']}"
            )
        if self.ultima_salida:
            self._emitir(
                f"  Último resultado verificado={self.ultima_salida['resultado'].get('verificado')} | "
                f"llamadas LLM acumuladas={self.entorno['cliente'].metrics['calls']}"
            )
        if self.ultimo_grounding:
            self._emitir(
                f"  Grounding retirados={self.ultimo_grounding.intereses_retirados} | "
                f"no_reconocidos={self.ultimo_grounding.intereses_no_reconocidos}"
            )
            for cam in self.ultimo_grounding.caminos:
                self._emitir(
                    f"  - {cam.carrera_id}: abstencion={cam.requiere_abstencion}, "
                    f"evidencias={cam.evidencia_ids_validos}"
                )

    def _mostrar_resultados(self, salida: dict) -> None:
        self.ultima_salida = salida
        res = salida["resultado"]
        if res.get("estado") == "apoyo":
            self._emitir(f"\n[APOYO]: {res['mensaje']}")
            return
        self._emitir("\n=== Recomendaciones verificadas ===")
        for cam in res.get("caminos", []):
            self._emitir(
                f"\n#{cam['ranking']} {cam['nombre']} [{cam['carrera_id']}] ({cam['tipo']} - {cam['area']})"
            )
            self._emitir(
                f"   Duración backend: {cam['duracion_anios']} años | "
                f"Pensión ref.: S/ {cam['pension_mensual_min_soles_ref']} - {cam['pension_mensual_max_soles_ref']}/mes"
            )
            self._emitir(f"   Requisitos: {cam['requisitos']}")
            self._emitir(f"   Salidas: {cam['salidas_laborales']}")
            self._emitir(f"   Por qué tú: {cam['por_que_tu']}")
            self._emitir(f"   Siguiente paso: {cam['siguiente_paso']}")
            if cam.get("opcion_para_explorar"):
                self._emitir("   [Nota]: Alternativa marcada para explorar (sin afinidad afirmada).")
        self._emitir(f"\nPreocupación: {res.get('respuesta_preocupacion')}")
        self._emitir(f"Familia: {res.get('familia')}")
        if self.inspeccionar:
            self._mostrar_inspeccion()

    def _orientar_si_lista(self) -> None:
        ses = self.entorno["sesion"]
        if ses.vista()["estado_conversacion"] != "lista_para_orientar":
            return
        flujo = self.entorno["flujo"]
        salida = ses.orientar(flujo, habilitar_aclaraciones=True, diagnosticar=diagnostico_laboratorio)
        # Reconstruye el paquete de grounding para inspección sin repetir llamadas al LLM.
        solicitud_local = ses._construir_solicitud(reinterpretar_texto=False)
        perfil = flujo.analista.analizar(solicitud_local)
        if ses._cambios_opinion:
            for c in ses._cambios_opinion:
                for tag in c["etiquetas"]:
                    if tag not in perfil.intereses:
                        perfil.evidencias.setdefault(f"cambio_opinion:{tag}", []).append(
                            f"Retirado en {c['pregunta_id']} por {c['intencion']}"
                        )
        carreras = flujo.buscador.buscar(perfil)
        self.ultimo_grounding = construir_grounding(perfil, carreras, repositorio=self.entorno["catalogo"])
        self._mostrar_resultados(salida)
        if salida["conversacion"]["estado_conversacion"] == "aclarando":
            self._mostrar_turno_actual()
        else:
            self._emitir("\nRecorrido finalizado. Escribe /reiniciar para empezar otro intento o /salir para terminar.")

    def reiniciar(self) -> None:
        cerrar = getattr(self.entorno.get("cliente"), "close", None)
        if cerrar:
            cerrar()
        self.entorno = self.fabrica_entorno()
        self.ultima_salida = None
        self.ultimo_grounding = None
        self._emitir("\nConversación reiniciada desde la pregunta e1.")
        self._mostrar_turno_actual()

    def procesar_linea(self, linea: str) -> bool:
        """Procesa una línea del usuario; devuelve False cuando se solicita salir."""
        cmd = linea.strip()
        if not cmd:
            return True
        if cmd == "/salir":
            self.activo = False
            self._emitir("Sesión interactiva finalizada.")
            return False
        if cmd == "/ayuda":
            self._emitir("Opciones: número de alternativa ('1' o '1,2'), texto libre, '1 | texto', '/omitir', '/inspeccionar', '/estado', '/modo', '/reiniciar', '/salir'.")
            return True
        if cmd == "/inspeccionar":
            self.inspeccionar = not self.inspeccionar
            self._emitir(f"Inspección interna {'activada' if self.inspeccionar else 'desactivada'}.")
            if self.inspeccionar:
                self._mostrar_inspeccion()
            return True
        if cmd == "/estado":
            self._mostrar_inspeccion()
            return True
        if cmd == "/modo":
            m = self.entorno["cliente"].metrics
            self._emitir(
                f"Perfil={self.entorno['modo']} | Modelo={self.entorno['cliente'].config.model} | "
                f"Llamadas={m['calls']} | Tokens={m['tokens']} | Latencia={m['latency_seconds']:.2f}s"
            )
            return True
        if cmd == "/reiniciar":
            self.reiniciar()
            return True

        ses = self.entorno["sesion"]
        vista = ses.vista()
        estado = vista["estado_conversacion"]
        if estado == "entrevistando":
            try:
                carga = _parsear_entrada_pregunta(cmd, vista)
                ses.responder(carga)
            except ValueError as exc:
                self._emitir(f"[Aviso]: {exc}")
                return True
            if self.inspeccionar:
                self._mostrar_inspeccion()
            vista_post = ses.vista()
            if vista_post["estado_conversacion"] == "lista_para_orientar":
                self._emitir(f"\n[Rumbo]: {vista_post['reaccion_rumbo']}")
                self._orientar_si_lista()
            else:
                self._mostrar_turno_actual()
            return True
        if estado == "aclarando":
            ac = vista["aclaracion"]
            ops = ac["opciones_aclaracion"]
            if cmd in ("/omitir", "omitir"):
                payload = {"pregunta_id": ac["pregunta_id"], "omitir": True}
            elif cmd.isdigit() and 1 <= int(cmd) <= len(ops):
                payload = {"pregunta_id": ac["pregunta_id"], "opcion_id": ops[int(cmd) - 1]["id"]}
            elif any(o["id"] == cmd for o in ops):
                payload = {"pregunta_id": ac["pregunta_id"], "opcion_id": cmd}
            else:
                self._emitir("[Aviso]: Elige un número válido de aclaración o escribe /omitir.")
                return True
            salida = ses.aclarar(payload)
            self._mostrar_resultados(salida)
            if salida["conversacion"]["estado_conversacion"] == "aclarando":
                self._mostrar_turno_actual()
            else:
                self._emitir("\nAclaraciones cerradas. Escribe /reiniciar o /salir.")
            return True

        self._emitir("La sesión ya terminó. Escribe /reiniciar para iniciar una nueva o /salir.")
        return True

    def cerrar(self) -> None:
        cerrar = getattr(self.entorno.get("cliente"), "close", None)
        if cerrar:
            cerrar()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Laboratorio interactivo de Rumbo sin consumo externo por defecto")
    parser.add_argument("--modo", choices=MODOS_LABORATORIO, default="simulado")
    parser.add_argument("--banco", type=Path, default=BANCO_DEMO)
    parser.add_argument("--modelo-local", help="Modelo de Ollama local ya descargado (ej. qwen3:4b-instruct-2507-q4_K_M)")
    parser.add_argument("--ollama-url", default=OLLAMA_BASE_LOCAL)
    parser.add_argument("--autorizar-api-real", action="store_true", help="Requerido explícitamente para --modo api_real")
    parser.add_argument("--inspeccionar", action="store_true", help="Muestra etiquetas, grounding y verificador por turno")
    parser.add_argument("--diagnostico-ollama", action="store_true", help="Solo inspecciona Ollama local sin iniciar chat")
    args = parser.parse_args(argv)

    os.environ["LANGSMITH_TRACING"] = "false"
    os.environ["LANGCHAIN_TRACING_V2"] = "false"

    if args.diagnostico_ollama:
        print(json.dumps(inspeccionar_ollama_local(args.ollama_url), ensure_ascii=False, indent=2))
        return 0

    try:
        ctrl = ControladorChatInteractivo(
            lambda: construir_entorno_laboratorio(
                modo=args.modo,
                banco_path=args.banco,
                modelo_local=args.modelo_local,
                ollama_base_url=args.ollama_url,
                autorizar_api_real=args.autorizar_api_real,
            ),
            inspeccionar=args.inspeccionar,
        )
    except Exception as exc:
        print(json.dumps({"estado": "error", "mensaje": str(exc)}, ensure_ascii=False))
        return 1

    ctrl.iniciar()
    try:
        while ctrl.activo:
            try:
                linea = input("\nTú> ")
            except EOFError:
                break
            if not ctrl.procesar_linea(linea):
                break
    except KeyboardInterrupt:
        print("\nInterrumpido por el usuario.")
    finally:
        ctrl.cerrar()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
