"""Pruebas de regresión para la corrección de raíz del Entrevistador conversacional."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.agentes.entrevistador import (
    ESQUEMA_CONVERSACION_JSON,
    PROMPT,
    PROMPT_CONVERSACION,
    PROMPT_IDENTIDAD,
    Entrevistador,
    _es_endpoint_ollama_local,
)
from app.chat_interactivo import BANCO_DEMO, crear_catalogo_laboratorio
from app.dialogo import BancoPreguntas, SesionConversacion
from app.grounding import construir_grounding
from app.llm import LLMClient, LLMConfig
from app.modelos import Perfil
from app.agentes.analista import Analista
from app.agentes.buscador import Buscador
from app.agentes.explicador import Explicador
from app.agentes.verificador import Verificador
from app.orquestador import Orquestador
from app.vocabulario import Vocabulario
from app.workflows.configuracion import PromptsStudio


class _TransporteSecuencial:
    """Transporte determinista por respuesta JSON preconfigurada o excepción."""

    def __init__(self, respuestas: list[object]):
        self.chat = SimpleNamespace(completions=self)
        self._respuestas = list(respuestas)
        self.llamadas: list[dict] = []

    def create(self, **kwargs):
        self.llamadas.append(kwargs)
        if not self._respuestas:
            raise AssertionError("No quedaron respuestas simuladas disponibles")
        siguiente = self._respuestas.pop(0)
        if isinstance(siguiente, BaseException):
            raise siguiente
        contenido = siguiente if isinstance(siguiente, str) else json.dumps(siguiente, ensure_ascii=False)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=contenido))],
            usage=SimpleNamespace(prompt_tokens=900, completion_tokens=110, total_tokens=1010),
        )


def _banco_y_vocabulario() -> tuple[BancoPreguntas, Vocabulario, set[str]]:
    banco = BancoPreguntas.cargar(Path(BANCO_DEMO))
    catalogo = crear_catalogo_laboratorio()
    etiquetas_banco = {e for p in banco.preguntas for o in p.alternativas for e in o.etiquetas}
    etiquetas_cat = {
        t.strip()
        for d in catalogo.snapshot().values()
        for t in d.get("intereses_afines", "").split(";")
        if t.strip()
    }
    return banco, Vocabulario(etiquetas_banco | etiquetas_cat), etiquetas_banco


def _construir_sesion(respuestas: list[object], *, llm_en_alternativas: bool = False):
    banco, vocab, _ = _banco_y_vocabulario()
    transporte = _TransporteSecuencial(respuestas)
    cliente = LLMClient(LLMConfig("simulado-local", "sin-clave-real", base_url="http://127.0.0.1:11434/v1"), transporte)
    ent = Entrevistador(cliente, vocab.intereses)
    sesion = SesionConversacion(
        banco,
        ent,
        permitir_llm_sintetico=True,
        llm_en_alternativas=llm_en_alternativas,
    )
    return sesion, ent, transporte, vocab, banco


def test_separacion_de_prompts_evita_esquemas_contrapuestos():
    _, vocab, _ = _banco_y_vocabulario()
    cliente = LLMClient(LLMConfig("simulado", "sin-clave-real"), _TransporteSecuencial([]))
    ent = Entrevistador(cliente, vocab.intereses)

    prompt_conv = ent._construir_prompt_conversacion(ent.etiquetas_permitidas, None)
    assert PROMPT_IDENTIDAD.read_text(encoding="utf-8").strip() in prompt_conv
    assert "actividades_declaradas" in prompt_conv
    assert "requiere_conservar_turno" in prompt_conv
    assert "Solo tres claves" not in prompt_conv
    assert "tres claves" not in prompt_conv
    assert "Solo tres claves" not in PROMPT_CONVERSACION.read_text(encoding="utf-8")

    # El modo Studio de reacción independiente conserva su propio prompt de 3 claves sin contaminarse.
    studio = PromptsStudio()
    assert '{"frase":' in studio.entrevistador_prompt
    assert "actividades_declaradas" not in PROMPT.read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "duda_texto",
    [
        "a que te refieres con eso?",
        "que significa esa palabra en esta pregunta",
        "no entiendo bien de que trata",
    ],
)
def test_clasificacion_local_y_respaldo_dudas_informales_sin_regex_de_dominio(duda_texto: str):
    sesion, _, _, _, _ = _construir_sesion([ConnectionError("red caída")] * 3)
    prev = sesion.vista()
    vista = sesion.responder(
        {
            "turno_id": prev["turno_id"],
            "pregunta_id": prev["siguiente_pregunta"]["id"],
            "texto_libre": duda_texto,
        }
    )
    insp = sesion.inspeccion_laboratorio()
    traza = insp["ultima_traza"]

    assert vista["progreso"]["respondidas"] == 0
    assert vista["esperando_respuesta_misma_pregunta"] is True
    assert vista["ultima_intencion"] == "solicitar_explicacion"
    assert vista["siguiente_pregunta"]["id"] == "e1"
    assert traza["origen"] == "respaldo"
    assert traza["validacion_ok"] is False
    assert "LLMUnavailableError" in (traza["motivo_respaldo"] or "")
    assert traza["etiquetas_validadas"] == []


def test_errores_ortograficos_y_multi_intencion_preservan_actividad_no_reconocida_y_turno():
    respuesta_llm = {
        "intencion": "solicitar_explicacion",
        "actividades_declaradas": ["construir un cohete"],
        "etiquetas": [],
        "retirar_etiquetas": [],
        "requiere_conservar_turno": True,
        "frase": "Qué buena idea mencionas; aclaramos ese término primero.",
        "respuesta_duda": "Se refiere a probar una actividad práctica paso a paso para descubrir qué te atrae.",
        "transicion": "Continuemos con esta misma pregunta cuando quieras.",
        "redaccion_id": "base",
        "alerta_bienestar": False,
    }
    sesion, _, _, _, _ = _construir_sesion([respuesta_llm])
    prev = sesion.vista()
    vista = sesion.responder(
        {
            "turno_id": prev["turno_id"],
            "pregunta_id": prev["siguiente_pregunta"]["id"],
            "texto_libre": "te duhe que no se que significa esa palabra, yo quisiera construir un cohete",
        }
    )
    insp = sesion.inspeccion_laboratorio()
    traza = insp["ultima_traza"]

    assert vista["progreso"]["respondidas"] == 0
    assert vista["esperando_respuesta_misma_pregunta"] is True
    assert vista["ultima_intencion"] == "solicitar_explicacion"
    assert vista["siguiente_pregunta"]["id"] == "e1"
    assert traza["origen"] == "llm"
    assert traza["validacion_ok"] is True
    assert traza["actividades_declaradas"] == ["construir un cohete"]
    assert traza["etiquetas_validadas"] == []
    assert traza["intereses_no_reconocidos"] == ["construir un cohete"]
    assert insp["intereses_no_reconocidos"] == ["construir un cohete"]
    assert insp["intereses_vigentes"] == []


def test_actividad_fuera_de_vocabulario_se_conserva_en_perfil_y_grounding_sin_afinidad_inventada():
    respuesta_no_vocab = {
        "intencion": "responder",
        "actividades_declaradas": ["diseñar drones acuáticos"],
        "etiquetas": [],
        "retirar_etiquetas": [],
        "requiere_conservar_turno": False,
        "frase": "Qué interesante lo que propones explorar en tu tiempo libre.",
        "respuesta_duda": "",
        "transicion": "Pasemos al siguiente escenario.",
        "redaccion_id": "base",
        "alerta_bienestar": False,
    }
    sesion, ent, _, vocab, banco = _construir_sesion([respuesta_no_vocab], llm_en_alternativas=False)
    catalogo = crear_catalogo_laboratorio()
    flujo = Orquestador(
        Analista(vocab, ent, opciones=banco.mapa_opciones()),
        Buscador(catalogo),
        Explicador(ent.llm, autorizar_envio=False),
        Verificador(ent.llm, autorizar_envio=False),
        repositorio=catalogo,
        entrevistador=ent,
    )

    prev = sesion.vista()
    sesion.responder(
        {
            "turno_id": prev["turno_id"],
            "pregunta_id": "e1",
            "texto_libre": "me gustaría diseñar drones acuáticos",
        }
    )
    while sesion.vista()["estado_conversacion"] == "entrevistando":
        v = sesion.vista()
        preg = v["siguiente_pregunta"]
        sesion.responder({"turno_id": v["turno_id"], "pregunta_id": preg["id"], "omitir": True})

    out = sesion.orientar(flujo)
    perfil = sesion._aclaracion._perfil
    assert isinstance(perfil, Perfil)
    assert "diseñar drones acuáticos" in perfil.desconocidos
    assert "no_reconocido:diseñar drones acuáticos" in perfil.evidencias
    assert "diseñar drones acuáticos" not in perfil.intereses

    caminos = list(sesion._aclaracion._carreras)
    paquete = construir_grounding(perfil, caminos, repositorio=catalogo)
    assert "diseñar drones acuáticos" in paquete.intereses_no_reconocidos
    assert all("drones" not in i.lower() for i in paquete.intereses_vigentes)
    assert len(out["resultado"]["caminos"]) == 3


@pytest.mark.parametrize("falla", ["no es json valido", ConnectionError("timeout local")])
def test_fallo_transporte_y_json_invalido_marcan_origen_respaldo_sin_inventar_intereses(falla: object):
    respuestas = [falla, falla, falla] if isinstance(falla, ConnectionError) else [falla] * 3
    sesion, _, _, _, _ = _construir_sesion(respuestas)
    prev = sesion.vista()
    vista = sesion.responder(
        {
            "turno_id": prev["turno_id"],
            "pregunta_id": "e1",
            "texto_libre": "me gusta explorar ideas prácticas por mi cuenta",
        }
    )
    insp = sesion.inspeccion_laboratorio()
    traza = insp["ultima_traza"]

    assert vista["progreso"]["respondidas"] == 0
    assert vista["ultima_intencion"] == "error_tecnico"
    assert vista["siguiente_pregunta"].get("entrada_retenida") is True
    assert traza["origen"] == "respaldo"
    assert traza["validacion_ok"] is False
    assert traza["fallo_tecnico"] is True
    assert traza["motivo_respaldo"]
    assert traza["etiquetas_validadas"] == []
    assert traza["actividades_declaradas"] == []
    assert insp["intereses_vigentes"] == []


def test_signo_pregunta_residual_sanitizado_conserva_semantica_y_rechaza_contenido_prohibido():
    con_signo = {
        "intencion": "responder",
        "actividades_declaradas": ["crear prototipos prácticos"],
        "etiquetas": ["crear prototipos"],
        "retirar_etiquetas": [],
        "requiere_conservar_turno": False,
        "frase": "Excelente, ¿qué otros proyectos te motivan?",
        "respuesta_duda": "",
        "transicion": "¿Seguimos con la próxima pregunta?",
        "redaccion_id": "cercana",
        "alerta_bienestar": False,
    }
    con_prohibido = {
        "intencion": "solicitar_explicacion",
        "actividades_declaradas": [],
        "etiquetas": [],
        "retirar_etiquetas": [],
        "requiere_conservar_turno": True,
        "frase": "Buena duda.",
        "respuesta_duda": "Con eso ganarás 4000 soles en la Universidad Nacional.",
        "transicion": "Seguimos con calma.",
        "redaccion_id": "base",
        "alerta_bienestar": False,
    }
    sesion, _, _, _, _ = _construir_sesion([con_signo, con_prohibido, con_prohibido, con_prohibido])

    v1 = sesion.responder(
        {
            "turno_id": sesion.vista()["turno_id"],
            "pregunta_id": "e1",
            "texto_libre": "quiero crear prototipos prácticos",
        }
    )
    insp1 = sesion.inspeccion_laboratorio()
    traza1 = insp1["ultima_traza"]
    assert v1["progreso"]["respondidas"] == 1
    assert "¿" not in v1["reaccion_rumbo"] and "?" not in v1["reaccion_rumbo"]
    assert "¿" not in v1["transicion"] and "?" not in v1["transicion"]
    assert traza1["origen"] == "llm_sanitizado"
    assert traza1["validacion_ok"] is True
    assert "signo_pregunta_en_frase" in (traza1["motivo_respaldo"] or "")
    assert traza1["etiquetas_validadas"] == ["crear prototipos"]
    assert traza1["intereses_no_reconocidos"] == []

    sesion.responder(
        {
            "turno_id": v1["turno_id"],
            "pregunta_id": "e2",
            "texto_libre": "a que te refieres con eso?",
        }
    )
    traza2 = sesion.inspeccion_laboratorio()["ultima_traza"]
    assert traza2["origen"] == "respaldo"
    assert traza2["validacion_ok"] is False
    assert "Cifra no permitida" in (traza2["motivo_respaldo"] or "")


def test_continuidad_tras_resolver_duda_avanza_pregunta_siguiente():
    turno_duda = {
        "intencion": "solicitar_explicacion",
        "actividades_declaradas": [],
        "etiquetas": [],
        "retirar_etiquetas": [],
        "requiere_conservar_turno": True,
        "frase": "Claro, aclaremos qué busca esta pregunta.",
        "respuesta_duda": "Explora qué actividades prácticas te atraen en situaciones cotidianas.",
        "transicion": "Ahora puedes contarme qué actividad prefieres.",
        "redaccion_id": "base",
        "alerta_bienestar": False,
    }
    turno_respuesta = {
        "intencion": "responder",
        "actividades_declaradas": ["crear prototipos"],
        "etiquetas": ["crear prototipos"],
        "retirar_etiquetas": [],
        "requiere_conservar_turno": False,
        "frase": "Excelente elección para experimentar con tus propias ideas.",
        "respuesta_duda": "",
        "transicion": "Pasemos ahora al siguiente escenario.",
        "redaccion_id": "base",
        "alerta_bienestar": False,
    }
    sesion, _, _, _, _ = _construir_sesion([turno_duda, turno_respuesta])

    v1 = sesion.responder(
        {
            "turno_id": sesion.vista()["turno_id"],
            "pregunta_id": "e1",
            "texto_libre": "no entiendo a que se refiere esta pregunta?",
        }
    )
    assert v1["progreso"]["respondidas"] == 0
    assert v1["esperando_respuesta_misma_pregunta"] is True
    assert v1["siguiente_pregunta"]["id"] == "e1"

    v2 = sesion.responder(
        {
            "turno_id": v1["turno_id"],
            "pregunta_id": "e1",
            "texto_libre": "prefiero crear prototipos",
        }
    )
    assert v2["progreso"]["respondidas"] == 1
    assert v2["esperando_respuesta_misma_pregunta"] is False
    assert v2["duda_resuelta"] is None
    assert v2["siguiente_pregunta"]["id"] == "e2"


def test_vista_publica_no_filtra_trazas_internas_y_laboratorio_si_inspecciona():
    respuesta = {
        "intencion": "responder",
        "actividades_declaradas": ["armar aeromodelos"],
        "etiquetas": [],
        "retirar_etiquetas": [],
        "requiere_conservar_turno": False,
        "frase": "Interesante actividad para explorar cómo se diseña cada parte.",
        "respuesta_duda": "",
        "transicion": "Continuemos con el recorrido.",
        "redaccion_id": "base",
        "alerta_bienestar": False,
    }
    sesion, _, _, _, _ = _construir_sesion([respuesta])
    vista = sesion.responder(
        {
            "turno_id": sesion.vista()["turno_id"],
            "pregunta_id": "e1",
            "texto_libre": "me gusta armar aeromodelos",
        }
    )
    serializada = json.dumps(vista, ensure_ascii=False)
    for clave_privada in ("ultima_traza", "motivo_respaldo", "latencia_ms", "intereses_no_reconocidos", "etiquetas_validadas"):
        assert clave_privada not in vista
        assert clave_privada not in serializada

    insp = sesion.inspeccion_laboratorio()
    traza = insp["ultima_traza"]
    for campo in (
        "origen",
        "validacion_ok",
        "motivo_respaldo",
        "latencia_ms",
        "tokens",
        "intencion_detectada",
        "actividades_declaradas",
        "etiquetas_validadas",
        "intereses_no_reconocidos",
        "decision_avance",
    ):
        assert campo in traza


def test_esquema_json_solo_en_ollama_loopback_con_respaldo_a_json_object():
    ollama_cfg = LLMConfig("qwen3:4b", "ollama-local", base_url="http://127.0.0.1:11434/v1")
    groq_cfg = LLMConfig("openai/gpt-oss-120b", "clave", base_url="https://api.groq.com/openai/v1")
    assert _es_endpoint_ollama_local(LLMClient(ollama_cfg, _TransporteSecuencial([]))) is True
    assert _es_endpoint_ollama_local(LLMClient(groq_cfg, _TransporteSecuencial([]))) is False

    class _Error400(Exception):
        status_code = 400

    class _TransporteRechazaJsonSchema(_TransporteSecuencial):
        def create(self, **kwargs):
            self.llamadas.append(kwargs)
            fmt = kwargs.get("response_format") or {}
            if fmt.get("type") == "json_schema":
                raise _Error400("json_schema no soportado por servidor de prueba")
            if not self._respuestas:
                raise AssertionError("No quedaron respuestas simuladas disponibles")
            siguiente = self._respuestas.pop(0)
            contenido = json.dumps(siguiente, ensure_ascii=False)
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content=contenido))],
                usage=SimpleNamespace(prompt_tokens=800, completion_tokens=90, total_tokens=890),
            )

    _, vocab, _ = _banco_y_vocabulario()
    ok = {
        "intencion": "responder",
        "actividades_declaradas": ["crear prototipos"],
        "etiquetas": ["crear prototipos"],
        "retirar_etiquetas": [],
        "requiere_conservar_turno": False,
        "frase": "Buena elección para seguir explorando.",
        "respuesta_duda": "",
        "transicion": "Pasemos a la siguiente.",
        "redaccion_id": "base",
        "alerta_bienestar": False,
    }
    transporte = _TransporteRechazaJsonSchema([ok])
    cliente = LLMClient(ollama_cfg, transporte)
    ent = Entrevistador(cliente, vocab.intereses)
    salida = ent.conversar(
        {
            "banco_demostracion": True,
            "historial": [],
            "intereses_vigentes": [],
            "pregunta_actual": {"id": "e1", "texto": "Pregunta", "alternativas": []},
            "respuesta": {"texto_libre": "quiero crear prototipos", "opciones": []},
            "siguiente": {"id": "e2", "redacciones": [{"id": "base", "texto": "Siguiente"}]},
        },
        autorizar_envio=True,
    )
    assert salida["traza"]["origen"] == "llm"
    assert salida["etiquetas"] == ["crear prototipos"]
    assert any((c.get("response_format") or {}).get("type") == "json_schema" for c in transporte.llamadas)
    assert any((c.get("response_format") or {}).get("type") == "json_object" for c in transporte.llamadas)
    assert ESQUEMA_CONVERSACION_JSON["strict"] is True
