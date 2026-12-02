"""Laboratorio interactivo por consola reutilizando el núcleo real de TuRumbo."""

from __future__ import annotations

import argparse
import io
import json
import os
import re
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Callable, TextIO
import sys

from app.aclaraciones import TIPOS, diagnostico_desde_buscador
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
from app.catalogo_manantial import RUTA_CARRERAS, cargar_catalogo, convertir_carrera, vocabulario_manantial
from app.conocimiento import CatalogoEnMemoria
from app.contrato_publico import orientacion_publica
from app.dialogo import BancoPreguntas, SesionConversacion
from app.grounding import PaqueteGrounding, construir_grounding
from app.integracion import InterpreteLocal, MAPA_REGIONES, _enriquecer_vocabulario, crear_orientacion_externa_sintetica
from app.llm import LLMClient, LLMConfig
from app.modelos import Carrera, Perfil
from app.orquestador import Orquestador
from app.proveedores import (
    OLLAMA_BASE_LOCAL,
    combinar_entorno_externo_seguro,
    configurar_groq_openrouter_sintetico,
    crear_cliente_aprobado,
    crear_cliente_ollama_local,
    diagnosticar_configuracion_externa,
    identificar_proveedor,
    inspeccionar_ollama_local,
)
from app.vocabulario import Vocabulario, normalizar

BANCO_DEMO = Path(__file__).resolve().parents[1] / "fixtures" / "banco-demo.json"
BANCO_EVALUACION = Path(__file__).resolve().parents[1] / "fixtures" / "banco-evaluacion-sintetico.json"
BANCO_DEFINITIVO = Path(__file__).resolve().parents[1] / "fixtures" / "banco-turumbo.json"
RUTA_ENV = Path(__file__).resolve().parents[1] / ".env"

MODOS_LABORATORIO = ("simulado", "modelo_local", "api_real")

ALIAS_EVALUACION_SINTETICA: dict[str, tuple[str, ...]] = {
    "dibujar": ("dibujo y diseño",),
    "pintar": ("dibujo y diseño",),
    "diseno": ("dibujo y diseño",),
    "manualidades": ("dibujo y diseño", "armar y reparar objetos"),
    "musica": ("música y sonido",),
    "escuchar musica": ("música y sonido",),
    "canciones": ("música y sonido",),
    "leer": ("lectura e historias",),
    "novelas": ("lectura e historias",),
    "cuentos": ("lectura e historias",),
    "peliculas": ("lectura e historias",),
    "ciencia ficcion": ("lectura e historias",),
    "deporte": ("deporte y movimiento",),
    "futbol": ("deporte y movimiento",),
    "entrenar": ("deporte y movimiento", "salud y bienestar"),
    "correr": ("deporte y movimiento",),
    "cocina": ("cocina y alimentos",),
    "cocinar": ("cocina y alimentos",),
    "reposteria": ("cocina y alimentos",),
    "naturaleza": ("naturaleza y seres vivos",),
    "animales": ("naturaleza y seres vivos",),
    "mascotas": ("naturaleza y seres vivos",),
    "plantas": ("naturaleza y seres vivos",),
    "salud": ("salud y bienestar",),
    "cuidar personas": ("salud y bienestar", "ayudar a personas"),
    "ayudar": ("ayudar a personas",),
    "ensenar": ("enseñar y explicar",),
    "explicar": ("enseñar y explicar",),
    "presupuesto": ("organizar dinero y ventas",),
    "cuentas": ("organizar dinero y ventas",),
    "ahorro": ("organizar dinero y ventas",),
    "ventas": ("organizar dinero y ventas", "emprender"),
    "negocio": ("emprender",),
    "emprendimiento": ("emprender",),
    "organizar eventos": ("organizar grupos y eventos",),
    "organizar grupos": ("organizar grupos y eventos",),
    "reparar": ("armar y reparar objetos",),
    "arreglar cosas": ("armar y reparar objetos",),
    "armar muebles": ("armar y reparar objetos",),
    "robots": ("robótica",),
    "robotica": ("robótica",),
    "videojuegos": ("videojuegos",),
    "juegos": ("videojuegos",),
    "celular": ("tecnología digital",),
    "computadoras": ("tecnología digital",),
    "internet": ("tecnología digital",),
    "tecnologia": ("tecnología digital",),
    "codigo": ("programación",),
    "programar": ("programación",),
    "crear apps": ("programación", "tecnología digital"),
    "hacer juegos": ("programación", "videojuegos"),
}


def crear_catalogo_evaluacion_sintetico() -> CatalogoEnMemoria:
    """Catálogo sintético diverso y representativo para evaluar conversaciones (cero filas Manantial)."""
    filas = [
        {
            "id": "SYN-UNI-ART",
            "nombre": "Comunicación Creativa y Arte Sonoro",
            "tipo": "Carrera universitaria",
            "area": "Arte y Comunicación",
            "duracion_anios": "5",
            "pension_mensual_min_soles_ref": "0",
            "pension_mensual_max_soles_ref": "1200",
            "requisitos": "Secundaria completa y muestra creativa básica",
            "cursos_relacionados": "Arte y Cultura; Comunicación",
            "intereses_afines": "dibujo y diseño; música y sonido; lectura e historias",
            "salidas_laborales": "Ilustración editorial; creación de relatos visuales; gestión cultural",
        },
        {
            "id": "SYN-TEC-SAL",
            "nombre": "Actividad Física y Cuidado Integral",
            "tipo": "Programa técnico",
            "area": "Salud y Deporte",
            "duracion_anios": "3",
            "pension_mensual_min_soles_ref": "0",
            "pension_mensual_max_soles_ref": "700",
            "requisitos": "Secundaria completa",
            "cursos_relacionados": "Educación Física; Ciencia y Tecnología",
            "intereses_afines": "deporte y movimiento; salud y bienestar; ayudar a personas",
            "salidas_laborales": "Promoción de hábitos saludables; apoyo en centros deportivos; bienestar comunitario",
        },
        {
            "id": "SYN-UNI-EDU",
            "nombre": "Acompañamiento Formativo y Educación",
            "tipo": "Carrera universitaria",
            "area": "Educación y Personas",
            "duracion_anios": "5",
            "pension_mensual_min_soles_ref": "0",
            "pension_mensual_max_soles_ref": "1000",
            "requisitos": "Secundaria completa y evaluación de ingreso",
            "cursos_relacionados": "Comunicación; Desarrollo Personal; Ciencias Sociales",
            "intereses_afines": "enseñar y explicar; ayudar a personas; lectura e historias; organizar grupos y eventos",
            "salidas_laborales": "Docencia escolar; tutoría juvenil; diseño de materiales educativos",
        },
        {
            "id": "SYN-TEC-GAS",
            "nombre": "Arte Culinario y Nutrición Aplicada",
            "tipo": "Programa técnico",
            "area": "Gastronomía y Servicios",
            "duracion_anios": "2",
            "pension_mensual_min_soles_ref": "180",
            "pension_mensual_max_soles_ref": "750",
            "requisitos": "Secundaria completa",
            "cursos_relacionados": "Ciencia y Tecnología; Educación para el Trabajo",
            "intereses_afines": "cocina y alimentos; emprender; salud y bienestar",
            "salidas_laborales": "Preparación culinaria; planificación de menús; emprendimiento gastronómico",
        },
        {
            "id": "SYN-UNI-NAT",
            "nombre": "Conservación Ambiental y Vida Silvestre",
            "tipo": "Carrera universitaria",
            "area": "Naturaleza y Ambiente",
            "duracion_anios": "5",
            "pension_mensual_min_soles_ref": "0",
            "pension_mensual_max_soles_ref": "1100",
            "requisitos": "Secundaria completa y examen general",
            "cursos_relacionados": "Ciencia y Tecnología; Geografía",
            "intereses_afines": "naturaleza y seres vivos; salud y bienestar",
            "salidas_laborales": "Cuidado de áreas naturales; manejo de flora y fauna; educación ambiental",
        },
        {
            "id": "SYN-TEC-ADM",
            "nombre": "Organización Financiera y Emprendimiento",
            "tipo": "Programa técnico",
            "area": "Negocios y Gestión",
            "duracion_anios": "3",
            "pension_mensual_min_soles_ref": "0",
            "pension_mensual_max_soles_ref": "650",
            "requisitos": "Secundaria completa",
            "cursos_relacionados": "Matemática; Ciencias Sociales; Comunicación",
            "intereses_afines": "organizar dinero y ventas; emprender; organizar grupos y eventos",
            "salidas_laborales": "Control de presupuestos; coordinación de pequeños negocios; atención comercial",
        },
        {
            "id": "SYN-TEC-OF",
            "nombre": "Mantenimiento Práctico y Diseño de Objetos",
            "tipo": "Programa técnico",
            "area": "Diseño y Oficios Prácticos",
            "duracion_anios": "2",
            "pension_mensual_min_soles_ref": "100",
            "pension_mensual_max_soles_ref": "600",
            "requisitos": "Secundaria completa",
            "cursos_relacionados": "Educación para el Trabajo; Matemática; Arte y Cultura",
            "intereses_afines": "armar y reparar objetos; dibujo y diseño; robótica",
            "salidas_laborales": "Reparación de equipos cotidianos; fabricación artesanal; mantenimiento técnico",
        },
        {
            "id": "SYN-UNI-DIG",
            "nombre": "Creación Digital y Sistemas Interactivos",
            "tipo": "Carrera universitaria",
            "area": "Tecnología y Medios",
            "duracion_anios": "5",
            "pension_mensual_min_soles_ref": "0",
            "pension_mensual_max_soles_ref": "1400",
            "requisitos": "Secundaria completa y prueba lógica",
            "cursos_relacionados": "Matemática; Inglés; Arte y Cultura",
            "intereses_afines": "tecnología digital; programación; videojuegos; robótica",
            "salidas_laborales": "Desarrollo de aplicaciones; experiencias interactivas; soporte de software",
        },
    ]
    datos = dict(convertir_carrera(f) for f in filas)
    return CatalogoEnMemoria(datos)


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


def _modelos_por_agente(entorno: dict) -> dict[str, str]:
    flujo = entorno["flujo"]
    def _nombre(obj) -> str:
        base = getattr(obj, "principal", obj)
        cfg = getattr(base, "config", None)
        return str(getattr(cfg, "model", "determinista")) if cfg is not None else "determinista"
    return {
        "entrevistador": _nombre(getattr(flujo.entrevistador, "llm", None)),
        "analista": _nombre(getattr(getattr(flujo.analista, "entrevistador", None), "llm", None)),
        "explicador": _nombre(getattr(flujo.explicador, "llm", None)) if getattr(flujo.explicador, "autorizar_envio", False) else "determinista",
        "verificador": _nombre(getattr(flujo.verificador, "llm", None)) if getattr(flujo.verificador, "autorizar_envio", False) else "determinista",
    }


def _etiqueta_perfil(modo: str) -> str:
    if modo == "simulado":
        return "simulado (SIN LLM REAL - transporte determinista local)"
    if modo == "modelo_local":
        return "modelo_local (Ollama local loopback)"
    return "api_real (API externa autorizada - solo fixtures sintéticas)"


def construir_entorno_laboratorio(
    *,
    modo: str = "simulado",
    banco_path: Path = BANCO_DEMO,
    modelo_local: str | None = None,
    ollama_base_url: str = OLLAMA_BASE_LOCAL,
    autorizar_api_real: bool = False,
    preset_groq: bool = False,
) -> dict:
    """Construye los agentes reales de TuRumbo según el perfil de ejecución seleccionado."""
    if modo not in MODOS_LABORATORIO:
        raise ValueError("Perfil inválido; usa simulado, modelo_local o api_real")
    banco = BancoPreguntas.cargar(banco_path)
    usar_manantial_local = modo in ("simulado", "modelo_local") and (not banco.demostracion) and RUTA_CARRERAS.exists()
    if usar_manantial_local:
        catalogo = cargar_catalogo(RUTA_CARRERAS)
        catalogo_origen = "manantial_local"
        vocabulario = _enriquecer_vocabulario(vocabulario_manantial(catalogo), banco.mapa_opciones())
    elif banco.version == "evaluacion_conversacional_v1":
        catalogo = crear_catalogo_evaluacion_sintetico()
        catalogo_origen = "sintetico_representativo"
        etiquetas_cat = {
            x.strip()
            for d in catalogo.snapshot().values()
            for x in str(d.get("intereses_afines", "")).split(";")
            if x.strip()
        }
        etiquetas_banco = {e for p in banco.todas_las_preguntas() for o in p.alternativas for e in o.etiquetas}
        intereses_eval = etiquetas_banco | etiquetas_cat
        alias_validos = {
            k: [t for t in destinos if t in intereses_eval]
            for k, destinos in ALIAS_EVALUACION_SINTETICA.items()
            if any(t in intereses_eval for t in destinos)
        }
        vocabulario = Vocabulario(intereses_eval, alias_aprobados=alias_validos)
    else:
        catalogo = crear_catalogo_laboratorio()
        catalogo_origen = "sintetico"
        etiquetas_cat = {
            x.strip()
            for d in catalogo.snapshot().values()
            for x in str(d.get("intereses_afines", "")).split(";")
            if x.strip()
        }
        etiquetas_banco = {e for p in banco.todas_las_preguntas() for o in p.alternativas for e in o.etiquetas}
        vocabulario = Vocabulario(etiquetas_banco | etiquetas_cat)

    diagnostico_config = None
    if modo == "api_real":
        if not autorizar_api_real:
            raise ValueError("El perfil api_real exige confirmación explícita mediante --autorizar-api-real")
        if not banco.demostracion:
            raise ValueError("api_real bloqueado para bancos no marcados como demostración")
        values = combinar_entorno_externo_seguro(RUTA_ENV)
        sin_aprobacion_manual = (values.get("LLM_EXTERNAL_APPROVED") or "").strip().lower() != "true"
        sin_modelos_manuales = (values.get("LLM_APPROVED_MODELS") or "{}").strip() in ("", "{}")
        if preset_groq or sin_aprobacion_manual or sin_modelos_manuales:
            values = configurar_groq_openrouter_sintetico(
                values,
                autorizar=True,
                forzar_preset=preset_groq,
            )
        diagnostico_config = diagnosticar_configuracion_externa(
            RUTA_ENV,
            preset_groq=preset_groq,
            values_efectivos=values,
        )
        flujo = crear_orientacion_externa_sintetica(
            catalogo,
            vocabulario=vocabulario,
            opciones=banco.mapa_opciones(),
            env=values,
            autorizar_redaccion=values.get("TURUMBO_EXTERNO_REDACCION", "true").strip().lower() != "false",
            autorizar_verificador_llm=values.get("TURUMBO_EXTERNO_VERIFICADOR_LLM", "true").strip().lower() != "false",
            global_timeout_seconds=float(values.get("LLM_GLOBAL_TIMEOUT_SECONDS", "30")),
            max_llamadas=int(values.get("LLM_GLOBAL_MAX_CALLS", "8")),
        )
        entrevistador = flujo.entrevistador
        cliente = entrevistador.llm
        autorizar_llm = True
    elif modo == "simulado" and not banco.demostracion:
        cliente = SimpleNamespace(
            config=SimpleNamespace(model="determinista-local"),
            metrics={"calls": 0, "tokens": 0, "latency_seconds": 0.0},
            close=lambda: None,
        )
        autorizar_llm = False
        entrevistador = Entrevistador(InterpreteLocal(), vocabulario.intereses, vocabulario=vocabulario)
        analista = Analista(vocabulario, entrevistador, opciones=banco.mapa_opciones(), regiones=MAPA_REGIONES)
        flujo = Orquestador(
            analista,
            Buscador(catalogo),
            Explicador(),
            Verificador(),
            repositorio=catalogo,
            entrevistador=entrevistador,
        )
    else:
        if modo == "simulado":
            transporte = TransporteLaboratorioSimulado(set(vocabulario.intereses))
            cliente = LLMClient(LLMConfig("simulado-laboratorio", "sin-clave-real"), transporte)
            autorizar_llm = True
        else:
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

        entrevistador = Entrevistador(cliente, vocabulario.intereses, vocabulario=vocabulario)
        analista = Analista(vocabulario, entrevistador, opciones=banco.mapa_opciones(), regiones=MAPA_REGIONES)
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
    clientes_agentes = [
        obj
        for obj in (
            getattr(flujo.entrevistador, "llm", None),
            getattr(getattr(flujo.analista, "entrevistador", None), "llm", None),
            getattr(flujo.explicador, "llm", None),
            getattr(flujo.verificador, "llm", None),
        )
        if obj is not None and hasattr(obj, "metrics")
    ]
    entorno = {
        "modo": modo,
        "banco": banco,
        "banco_archivo": Path(banco_path).name,
        "catalogo": catalogo,
        "catalogo_origen": catalogo_origen,
        "vocabulario": vocabulario,
        "cliente": cliente,
        "clientes_agentes": clientes_agentes,
        "entrevistador": entrevistador,
        "flujo": flujo,
        "sesion": sesion,
        "diagnostico_config": diagnostico_config,
    }
    entorno["modelos"] = _modelos_por_agente(entorno)
    return entorno


_PATRON_SELECCION_OPCION = re.compile(
    r"(?i)\b(?:(?:elijo|escojo|selecciono|tomo|prefiero|me\s+quedo\s+con|vamos\s+con|ir[ií]a\s+por|ser[ií]a|es)\s+)?"
    r"(?:(?:la|las)\s+)?(?:opci[oó]n(?:es)?|alternativa(?:s)?)\s+([1-9](?:\s*(?:,|y|e)\s*[1-9])*)\b"
)
_PATRON_SELECCION_NUMERAL = re.compile(
    r"(?i)\b(?:elijo|escojo|selecciono|prefiero|me\s+quedo\s+con|vamos\s+con|ir[ií]a\s+por)\s+(?:la\s+|las\s+)?([1-9](?:\s*(?:,|y|e)\s*[1-9])*)\b"
)
_PATRON_CLAUSULA_NEGATIVA = re.compile(
    r"(?i)\b(?:no|ni|ninguna?|ning[uú]n|tampoco|descarto|quito|retiro|sin|excepto|menos)\b"
)
_MULETILLAS_CONFIRMACION = frozenset({
    "ayaa", "aya", "aja", "ah ya", "ah ok", "ok", "okey", "okay", "vale",
    "si", "claro", "bueno", "listo", "perfecto", "esa", "eso", "va", "dale",
})


def _extraer_opciones_naturales(texto: str, alternativas: list[dict]) -> tuple[list[str], str]:
    elegidas: list[str] = []
    spans: list[tuple[int, int]] = []
    for patron in (_PATRON_SELECCION_OPCION, _PATRON_SELECCION_NUMERAL):
        for match in patron.finditer(texto):
            if any(a <= match.start() < b or a < match.end() <= b for a, b in spans):
                continue
            clausula_previa = re.split(r"[,.;!?]|\bpero\b|\baunque\b", texto[: match.start()], flags=re.I)[-1]
            if _PATRON_CLAUSULA_NEGATIVA.search(clausula_previa):
                continue
            nums = [int(n) for n in re.findall(r"\d+", match.group(1))]
            if not nums or any(not (1 <= n <= len(alternativas)) for n in nums):
                continue
            for n in nums:
                op_id = alternativas[n - 1]["id"]
                if op_id not in elegidas:
                    elegidas.append(op_id)
            spans.append(match.span())
    if not elegidas:
        return [], texto
    partes: list[str] = []
    cursor = 0
    for ini, fin in sorted(spans):
        partes.append(texto[cursor:ini])
        cursor = fin
    partes.append(texto[cursor:])
    remanente = re.sub(r"\s{2,}", " ", " ".join(partes)).strip(" ,.;:-")
    if normalizar(remanente) in _MULETILLAS_CONFIRMACION:
        remanente = ""
    return elegidas, remanente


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

    elegidas_nat, remanente = _extraer_opciones_naturales(parte_op, alternativas)
    if elegidas_nat:
        texto_extra = " | ".join(p for p in (remanente, parte_libre) if p).strip()
        return {
            "turno_id": vista["turno_id"],
            "pregunta_id": pregunta["id"],
            "opciones": elegidas_nat,
            "texto_libre": texto_extra or None,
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
        self.ultima_orientacion_latencia_ms: float | None = None
        self.ultima_orientacion_tokens: int = 0
        self.ultimo_grounding: PaqueteGrounding | None = None
        self.activo = True

    def _emitir(self, texto: str = "") -> None:
        print(texto, file=self.out)

    def _resumen_banco(self) -> str:
        banco = self.entorno["banco"]
        clase = "demostración" if banco.demostracion else "definitivo"
        return f"{banco.version} ({banco.total_preguntas} preguntas, {clase}, {self.entorno.get('banco_archivo', 'desconocido')})"

    def _metricas_agregadas(self) -> dict[str, float | int]:
        vistos: set[int] = set()
        calls = 0
        tokens = 0
        latency_seconds = 0.0
        for cli in self.entorno.get("clientes_agentes") or [self.entorno["cliente"]]:
            if id(cli) in vistos or not hasattr(cli, "metrics"):
                continue
            vistos.add(id(cli))
            m = cli.metrics
            calls += int(m.get("calls", 0) or 0)
            tokens += int(m.get("tokens", 0) or 0)
            latency_seconds += float(m.get("latency_seconds", 0.0) or 0.0)
        return {"calls": calls, "tokens": tokens, "latency_seconds": latency_seconds}

    def _cerrar_clientes(self) -> None:
        vistos: set[int] = set()
        for cli in self.entorno.get("clientes_agentes") or [self.entorno.get("cliente")]:
            for sub in (cli, getattr(cli, "principal", None), getattr(cli, "alternativa", None)):
                if sub is None or id(sub) in vistos:
                    continue
                vistos.add(id(sub))
                cerrar = getattr(sub, "close", None)
                if cerrar:
                    cerrar()

    def _etiqueta_origen(self, raw_origen: str) -> str:
        if self.entorno["modo"] == "simulado" and raw_origen in ("llm", "llm_sanitizado"):
            return f"simulado(transporte_local:{raw_origen})"
        return raw_origen

    def _mostrar_meta_turno(self) -> None:
        ses = self.entorno["sesion"]
        info = ses.inspeccion_laboratorio() if hasattr(ses, "inspeccion_laboratorio") else {}
        traza = info.get("ultima_traza") or {}
        if not traza:
            return
        raw_origen = str(traza.get("origen") or "determinista")
        origen = self._etiqueta_origen(raw_origen)
        if raw_origen == "determinista":
            proveedor = str(traza.get("proveedor") or "determinista")
            modelo = "determinista (sin llamada LLM)"
        elif raw_origen == "respaldo":
            proveedor = str(traza.get("proveedor") or "determinista")
            modelo = str(traza.get("modelo") or "respaldo")
        else:
            prov_cli, mod_cli = identificar_proveedor(getattr(self.entorno.get("entrevistador"), "llm", None))
            proveedor = str(traza.get("proveedor") or prov_cli)
            modelo = str(traza.get("modelo") or mod_cli or self.entorno["modelos"]["entrevistador"])
        tokens = int(traza.get("tokens", 0) or 0)
        extra_error = (
            f" | error={traza.get('categoria_error')}"
            if traza.get("categoria_error")
            else ""
        )
        self._emitir(
            f"[Meta turno]: perfil={self.entorno['modo']} | banco={self.entorno['banco'].version} | "
            f"proveedor={proveedor} | modelo={modelo} | origen={origen}{extra_error} | "
            f"latencia={float(traza.get('latencia_ms', 0.0)):.1f} ms | tokens={tokens}"
        )

    def _emitir_precedencia_config(self) -> None:
        diag = self.entorno.get("diagnostico_config")
        if not isinstance(diag, dict):
            return
        self._emitir(f"Precedencia config: {diag.get('precedencia')}")
        resumen_ag = ", ".join(
            f"{ag}={info['proveedor']}:{info['modelo']}({info['origen']})"
            for ag, info in (diag.get("agentes") or {}).items()
        )
        if resumen_ag:
            self._emitir(f"Resolución agentes: {resumen_ag}")

    def iniciar(self) -> None:
        modelos = self.entorno["modelos"]
        self._emitir("=== Laboratorio TuRumbo ===")
        self._emitir(f"Perfil: {_etiqueta_perfil(self.entorno['modo'])}")
        self._emitir(f"Banco: {self._resumen_banco()} | Catálogo: {self.entorno['catalogo_origen']}")
        self._emitir(
            f"Modelos: Entrevistador={modelos['entrevistador']} | Analista={modelos['analista']} | "
            f"Explicador={modelos['explicador']} | Verificador={modelos['verificador']}"
        )
        self._emitir_precedencia_config()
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
            pausa_txt = (
                " (profundizando / reformulación)"
                if vista.get("esperando_respuesta_misma_pregunta")
                else ""
            )
            self._emitir(f"\nPregunta {p['id']} ({prog['respondidas']}/{prog['total']}){pausa_txt}: {p['texto']}")
            if p.get("entrada_retenida"):
                self._emitir("  [Nota]: Tu respuesta anterior quedó guardada. Escribe 'reintentar', otra frase, una opción o /omitir.")
            if p.get("es_reformulacion_abierta"):
                self._emitir("  [Responde con tus palabras, o elige una alternativa del escenario original:]")
            for idx, alt in enumerate(p["alternativas"], 1):
                self._emitir(f"  {idx}. {alt['texto']} [{alt['id']}]")
            if p.get("tipo_respuesta") == "notas_cursos":
                cursos = ", ".join(p.get("cursos") or [])
                escala = " / ".join(p.get("escala") or ["AD", "A", "B", "C", "No sé"])
                self._emitir(f"  Cursos: {cursos} | Escala: {escala}")
                self._emitir("  (Escribe 'Matemática: A, Comunicación: AD' o '/omitir' si prefieres no indicarlo)")
            elif p.get("permite_texto_libre"):
                self._emitir("  (Escribe número/s como '1', texto libre, '1 | comentario' o '/omitir')")
            else:
                self._emitir("  (Elige número como '1' o '/omitir')")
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
        agg = self._metricas_agregadas()
        self._emitir("\n--- Inspección interna de agentes (solo laboratorio) ---")
        if traza:
            self._emitir(
                f"  Origen respuesta: {self._etiqueta_origen(str(traza.get('origen')))} | Validación OK: {traza.get('validacion_ok')} | "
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
                f"llamadas LLM acumuladas={agg['calls']} | tokens acumulados={agg['tokens']}"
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
        ses = self.entorno["sesion"]
        info = ses.inspeccion_laboratorio() if hasattr(ses, "inspeccion_laboratorio") else {}
        ia_res = info.get("ultimo_resultado_ia") or {}
        if res.get("estado") == "apoyo":
            self._emitir(f"\n[APOYO]: {res['mensaje']}")
            return
        if ia_res.get("respaldo"):
            raw_origen = "respaldo"
        elif int(ia_res.get("llamadas", 0) or 0) > 0:
            raw_origen = "llm"
        else:
            raw_origen = "determinista"
        modelos = self.entorno["modelos"]
        flujo = self.entorno["flujo"]
        if raw_origen in ("determinista", "respaldo"):
            prov_exp = "determinista"
            mod_exp = raw_origen if raw_origen == "respaldo" else modelos["explicador"]
            mod_ver = raw_origen if raw_origen == "respaldo" else modelos["verificador"]
        else:
            prov_exp, mod_exp = identificar_proveedor(getattr(flujo.explicador, "llm", None))
            _, mod_ver = identificar_proveedor(getattr(flujo.verificador, "llm", None))
        agg = self._metricas_agregadas()
        lat_txt = f"{self.ultima_orientacion_latencia_ms:.1f} ms" if self.ultima_orientacion_latencia_ms is not None else "n/d"
        self._emitir(
            f"\n[Meta orientación]: perfil={self.entorno['modo']} | banco={self.entorno['banco'].version} | "
            f"proveedor={prov_exp} | explicador={mod_exp} | verificador={mod_ver} | "
            f"origen={self._etiqueta_origen(raw_origen)} | latencia={lat_txt} | "
            f"llamadas_llm={ia_res.get('llamadas', 0)} | tokens={self.ultima_orientacion_tokens} | tokens_sesion={agg['tokens']}"
        )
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
        diag = (
            diagnostico_desde_buscador(flujo.buscador)
            if self.entorno.get("catalogo_origen") == "manantial_local"
            else diagnostico_laboratorio
        )
        tokens_antes = int(self._metricas_agregadas().get("tokens", 0) or 0)
        t0 = time.perf_counter()
        salida = ses.orientar(flujo, habilitar_aclaraciones=True, diagnosticar=diag)
        self.ultima_orientacion_latencia_ms = (time.perf_counter() - t0) * 1000.0
        tokens_despues = int(self._metricas_agregadas().get("tokens", 0) or 0)
        self.ultima_orientacion_tokens = max(0, tokens_despues - tokens_antes)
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
        self._cerrar_clientes()
        self.entorno = self.fabrica_entorno()
        self.ultima_salida = None
        self.ultima_orientacion_latencia_ms = None
        self.ultima_orientacion_tokens = 0
        self.ultimo_grounding = None
        self._emitir("\nConversación reiniciada desde la primera pregunta.")
        self._mostrar_turno_actual()

    def procesar_linea(self, linea: str) -> bool:
        """Procesa una línea del usuario; devuelve False cuando se solicita salir."""
        cmd = linea.strip()
        if not cmd:
            return True
        if cmd == "/salir":
            self.activo = False
            m = self._metricas_agregadas()
            prov, mod = identificar_proveedor(getattr(self.entorno.get("entrevistador"), "llm", None))
            self._emitir(
                f"Sesión interactiva finalizada. (perfil={self.entorno['modo']} | proveedor_actual={prov} | "
                f"modelo_actual={mod} | llamadas_llm={m['calls']} | tokens_totales={m['tokens']} | latencia_llm={m['latency_seconds']:.2f}s)"
            )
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
            m = self._metricas_agregadas()
            modelos = self.entorno["modelos"]
            self._emitir(
                f"Perfil={_etiqueta_perfil(self.entorno['modo'])} | Banco={self._resumen_banco()} | "
                f"Modelos=Entrevistador:{modelos['entrevistador']}, Analista:{modelos['analista']}, "
                f"Explicador:{modelos['explicador']}, Verificador:{modelos['verificador']} | "
                f"Llamadas={m['calls']} | Tokens={m['tokens']} | Latencia={m['latency_seconds']:.2f}s"
            )
            self._emitir_precedencia_config()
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
            self._mostrar_meta_turno()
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
            tokens_antes = int(self._metricas_agregadas().get("tokens", 0) or 0)
            t0 = time.perf_counter()
            salida = ses.aclarar(payload)
            self.ultima_orientacion_latencia_ms = (time.perf_counter() - t0) * 1000.0
            tokens_despues = int(self._metricas_agregadas().get("tokens", 0) or 0)
            self.ultima_orientacion_tokens = max(0, tokens_despues - tokens_antes)
            self._mostrar_resultados(salida)
            if salida["conversacion"]["estado_conversacion"] == "aclarando":
                self._mostrar_turno_actual()
            else:
                self._emitir("\nAclaraciones cerradas. Escribe /reiniciar o /salir.")
            return True

        self._emitir("La sesión ya terminó. Escribe /reiniciar para iniciar una nueva o /salir.")
        return True

    def cerrar(self) -> None:
        self._cerrar_clientes()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Laboratorio interactivo de Rumbo sin consumo externo por defecto")
    parser.add_argument("--modo", choices=MODOS_LABORATORIO, default="simulado")
    parser.add_argument("--groq", action="store_true", help="Atajo para --modo api_real con Groq principal y OpenRouter de respaldo (requiere --autorizar-api-real)")
    parser.add_argument("--banco", type=Path, default=BANCO_DEMO)
    parser.add_argument("--modelo-local", help="Modelo de Ollama local ya descargado (ej. qwen3:4b-instruct-2507-q4_K_M)")
    parser.add_argument("--ollama-url", default=OLLAMA_BASE_LOCAL)
    parser.add_argument("--autorizar-api-real", action="store_true", help="Requerido explícitamente para --modo api_real")
    parser.add_argument("--inspeccionar", action="store_true", help="Muestra etiquetas, grounding y verificador por turno")
    parser.add_argument("--diagnostico-ollama", action="store_true", help="Solo inspecciona Ollama local sin iniciar chat")
    args = parser.parse_args(argv)
    if args.groq:
        args.modo = "api_real"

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
                preset_groq=args.groq,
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
