"""Pruebas automatizadas del laboratorio interactivo y compuertas de los tres perfiles."""

import io
import json
import pytest
from app.chat_interactivo import ControladorChatInteractivo, construir_entorno_laboratorio
from app.proveedores import crear_cliente_ollama_local, inspeccionar_ollama_local


def test_chat_interactivo_recorrido_completo_simulado_con_duda_cambio_opinion_omision_y_reinicio():
    salida_consola = io.StringIO()
    ctrl = ControladorChatInteractivo(
        lambda: construir_entorno_laboratorio(modo="simulado"),
        inspeccionar=True,
        out=salida_consola,
    )
    ctrl.iniciar()
    assert ctrl.entorno["cliente"].metrics["calls"] == 0

    # e1: seleccionar alternativa por número
    assert ctrl.procesar_linea("1") is True
    assert ctrl.entorno["sesion"].vista()["progreso"]["respondidas"] == 1

    # e2: duda antes de contestar -> no avanza índice
    assert ctrl.procesar_linea("¿Qué diferencia hay entre una carrera técnica y una universitaria?") is True
    vista_duda = ctrl.entorno["sesion"].vista()
    assert vista_duda["progreso"]["respondidas"] == 1
    assert vista_duda["esperando_respuesta_misma_pregunta"] is True

    # e2: cambio de opinión retractando crear prototipos y declarando explorar materiales
    assert ctrl.procesar_linea("Ya no quiero crear prototipos, ahora prefiero explorar materiales") is True
    assert ctrl.entorno["sesion"].vista()["progreso"]["respondidas"] == 2
    assert "crear prototipos" not in ctrl.entorno["sesion"]._intereses_vigentes
    assert "explorar materiales" in ctrl.entorno["sesion"]._intereses_vigentes

    # e3..e7: /omitir pregunta y avanzar limpiamente
    for _ in range(5):
        assert ctrl.procesar_linea("/omitir") is True
    assert ctrl.entorno["sesion"].vista()["progreso"]["respondidas"] == 7

    # e8: última alternativa -> orienta automáticamente
    assert ctrl.procesar_linea("2") is True
    assert ctrl.ultima_salida is not None
    assert ctrl.ultima_salida["resultado"]["verificado"] is True
    assert ctrl.ultimo_grounding is not None
    assert "crear prototipos" in ctrl.ultimo_grounding.intereses_retirados

    # Aclaración opcional si aplica
    if ctrl.entorno["sesion"].vista()["estado_conversacion"] == "aclarando":
        assert ctrl.procesar_linea("1") is True

    # /reiniciar restaura a e1
    assert ctrl.procesar_linea("/reiniciar") is True
    assert ctrl.entorno["sesion"].vista()["siguiente_pregunta"]["id"] == "e1"
    assert ctrl.ultima_salida is None
    ctrl.cerrar()


def test_perfiles_ollama_local_y_api_real_conservan_compuertas(monkeypatch):
    # api_real sin autorización explícita debe bloquearse inmediatamente
    with pytest.raises(ValueError, match="autorizar-api-real"):
        construir_entorno_laboratorio(modo="api_real", autorizar_api_real=False)

    # Ollama local bloquea hosts externos no loopback
    with pytest.raises(ValueError, match="loopback"):
        inspeccionar_ollama_local("https://externo.ejemplo.invalid/v1")
    with pytest.raises(ValueError, match="loopback"):
        crear_cliente_ollama_local(base_url="http://192.168.1.25:11434/v1")

    # Si Ollama local no responde o no está instalado el modelo, falla sin descargar nada
    monkeypatch.setattr(
        "app.chat_interactivo.inspeccionar_ollama_local",
        lambda url: {"disponible": False, "base_url": url, "modelos": [], "modelo_sugerido": None, "detalle": "inactivo"},
    )
    with pytest.raises(RuntimeError, match="Ollama local no está disponible"):
        construir_entorno_laboratorio(modo="modelo_local")


def test_modo_local_ollama_conecta_solo_en_loopback():
    cliente = crear_cliente_ollama_local(
        modelo="qwen3:4b-instruct-2507-q4_K_M",
        fabrica=lambda cfg: cfg,
    )
    assert cliente.base_url == "http://127.0.0.1:11434/v1"
    assert cliente.api_key == "ollama-local"
    assert "ollama-local" in json.dumps({"ok": True}) or cliente.model == "qwen3:4b-instruct-2507-q4_K_M"


def test_laboratorio_identifica_banco_modelo_origen_latencia_y_bloqueo_definitivo_en_api_real():
    from app.chat_interactivo import BANCO_DEFINITIVO

    salida_consola = io.StringIO()
    ctrl = ControladorChatInteractivo(
        lambda: construir_entorno_laboratorio(modo="simulado"),
        inspeccionar=False,
        out=salida_consola,
    )
    ctrl.iniciar()
    assert ctrl.procesar_linea("1") is True
    assert ctrl.procesar_linea("quiero crear prototipos") is True
    for _ in range(5):
        assert ctrl.procesar_linea("/omitir") is True
    assert ctrl.procesar_linea("2") is True
    texto = salida_consola.getvalue()
    assert "SIN LLM REAL" in texto
    assert "demostracion_independiente_v1" in texto
    assert "origen=determinista" in texto
    assert "simulado(transporte_local:llm)" in texto
    assert "[Meta orientación]:" in texto
    assert "latencia=" in texto
    ctrl.cerrar()

    with pytest.raises(ValueError, match="demostración"):
        construir_entorno_laboratorio(modo="api_real", banco_path=BANCO_DEFINITIVO, autorizar_api_real=True)

    ent_def = construir_entorno_laboratorio(modo="simulado", banco_path=BANCO_DEFINITIVO)
    assert ent_def["banco"].total_preguntas == 11
    assert "programar" in ent_def["vocabulario"].intereses
    ent_def["cliente"].close()


def test_laboratorio_api_real_usa_entrevistador_llm_y_env_aislado(monkeypatch, tmp_path):
    env_tmp = tmp_path / ".env"
    env_tmp.write_text("GROQ_API_KEY=gsk-clave-ficticia-sintetica\n", encoding="utf-8")
    monkeypatch.setattr("app.chat_interactivo.RUTA_ENV", env_tmp)
    monkeypatch.setenv("LLM_EXTERNAL_APPROVED", "true")
    monkeypatch.setenv("LLM_OPERATION_MODE", "pruebas_sinteticas")
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_MODEL", "openai/gpt-oss-120b")
    monkeypatch.setenv("LLM_ENTREVISTADOR_MODEL", "openai/gpt-oss-120b")
    monkeypatch.setenv("LLM_ANALISTA_MODEL", "openai/gpt-oss-120b")
    monkeypatch.setenv("LLM_EXPLICADOR_MODEL", "qwen/qwen3.8-27b")
    monkeypatch.setenv("LLM_VERIFICADOR_MODEL", "qwen/qwen3.8-27b")
    monkeypatch.setenv("LLM_APPROVED_MODELS", '{"groq":["openai/gpt-oss-120b","qwen/qwen3.8-27b"]}')

    ent_real = construir_entorno_laboratorio(modo="api_real", autorizar_api_real=True)
    assert ent_real["cliente"] is ent_real["entrevistador"].llm
    assert ent_real["modelos"] == {
        "entrevistador": "openai/gpt-oss-120b",
        "analista": "openai/gpt-oss-120b",
        "explicador": "qwen/qwen3.8-27b",
        "verificador": "qwen/qwen3.8-27b",
    }
    assert len(ent_real["clientes_agentes"]) == 4
    ent_real["clientes_agentes"][0].principal.metrics["calls"] = 1
    ctrl = ControladorChatInteractivo(lambda: ent_real, out=io.StringIO())
    assert ctrl._metricas_agregadas()["calls"] >= 1
    ctrl.cerrar()


def test_laboratorio_api_real_autoconfigura_groq_y_openrouter_desde_env_seguro(monkeypatch, tmp_path):
    env_tmp = tmp_path / ".env"
    env_tmp.write_text(
        "\n".join(
            [
                "GROQ_API_KEY=gsk-clave-ficticia-sintetica",
                "OPENROUTER_API_KEY=sk-or-clave-ficticia-sintetica",
                "LLM_EXTERNAL_APPROVED=false",
                "LLM_OPERATION_MODE=simulacion",
                "LLM_STUDENT_PRODUCTION_APPROVED=false",
                "LLM_APPROVED_MODELS={}",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr("app.chat_interactivo.RUTA_ENV", env_tmp)
    for var in (
        "LLM_EXTERNAL_APPROVED",
        "LLM_OPERATION_MODE",
        "LLM_PROVIDER",
        "GROQ_MODEL",
        "OPENROUTER_MODEL",
        "LLM_APPROVED_MODELS",
        "LLM_FALLBACK_PROVIDER",
        "LLM_FALLBACK_MODEL",
        "LLM_ENTREVISTADOR_MODEL",
        "LLM_ANALISTA_MODEL",
        "LLM_EXPLICADOR_MODEL",
        "LLM_VERIFICADOR_MODEL",
    ):
        monkeypatch.delenv(var, raising=False)

    ent = construir_entorno_laboratorio(modo="api_real", autorizar_api_real=True)
    assert ent["modelos"] == {
        "entrevistador": "openai/gpt-oss-120b",
        "analista": "openai/gpt-oss-20b",
        "explicador": "openai/gpt-oss-120b",
        "verificador": "openai/gpt-oss-20b",
    }
    cli_ent = ent["entrevistador"].llm
    assert cli_ent.alternativa is not None
    assert cli_ent.alternativa.config.model == "baidu/ernie-5.5-flash-preview:free"
    assert cli_ent.alternativa.config.base_url == "https://openrouter.ai/api/v1"

    salida = io.StringIO()
    ctrl = ControladorChatInteractivo(lambda: ent, out=salida)
    ctrl.iniciar()
    assert ctrl.procesar_linea("1") is True
    assert ctrl.procesar_linea("/salir") is True or ctrl.activo is False
    texto = salida.getvalue()
    assert "proveedor=determinista" in texto
    assert "tokens=" in texto
    assert "tokens_totales=" in texto
    ctrl.cerrar()


def test_banco_evaluacion_sintetico_independiente_con_alias_y_profundizacion():
    from app.agentes.entrevistador import Entrevistador
    from app.chat_interactivo import BANCO_EVALUACION, BANCO_DEFINITIVO
    from app.dialogo import BancoPreguntas, SesionConversacion
    from app.llm import LLMClient, LLMConfig
    from test_llm import FakeCompletions

    banco_eval = BancoPreguntas.cargar(BANCO_EVALUACION)
    banco_def = BancoPreguntas.cargar(BANCO_DEFINITIVO)
    assert banco_eval.demostracion is True
    assert banco_eval.total_preguntas == 8
    textos_def = {p.texto for p in banco_def.todas_las_preguntas()}
    assert all(p.texto not in textos_def for p in banco_eval.todas_las_preguntas())

    ent_eval = construir_entorno_laboratorio(modo="simulado", banco_path=BANCO_EVALUACION)
    assert ent_eval["catalogo_origen"] == "sintetico_representativo"
    assert "robótica" in ent_eval["vocabulario"].intereses
    ent_eval["cliente"].close()

    # Verificar reformulacion dinamica, respuesta_parcial + profundizar, y resolucion semantica por alias
    respuestas_stub = [
        json.dumps(
            {
                "intencion": "respuesta_parcial",
                "actividades_declaradas": ["algo con compus"],
                "etiquetas": [],
                "retirar_etiquetas": [],
                "requiere_conservar_turno": True,
                "profundizar": True,
                "frase": "Es una buena pista inicial para explorar.",
                "respuesta_duda": "",
                "transicion": "Aterricemos esa idea.",
                "reformulacion": "Cuéntame si con computadoras prefieres diseñar pantallas o programar cómo funcionan.",
                "redaccion_id": "base",
                "alerta_bienestar": False,
            },
            ensure_ascii=False,
        ),
        json.dumps(
            {
                "intencion": "responder",
                "actividades_declaradas": ["armar robots", "cohetes"],
                "etiquetas": [],
                "retirar_etiquetas": [],
                "requiere_conservar_turno": False,
                "profundizar": False,
                "frase": "Excelente, conectamos eso con prototipos.",
                "respuesta_duda": "",
                "transicion": "Sigamos adelante.",
                "reformulacion": "",
                "redaccion_id": "base",
                "alerta_bienestar": False,
            },
            ensure_ascii=False,
        ),
    ]
    transporte = type("T", (), {"chat": type("C", (), {"completions": FakeCompletions(respuestas_stub)})()})()
    vocab = ent_eval["vocabulario"]
    ent = Entrevistador(LLMClient(LLMConfig("stub", "k"), transporte), vocab.intereses, vocabulario=vocab)
    ses = SesionConversacion(banco_eval, ent, permitir_llm_sintetico=True, catalogo=ent_eval["catalogo"])

    v0 = ses.vista()
    v1 = ses.responder({"turno_id": v0["turno_id"], "pregunta_id": "e1", "texto_libre": "algo con compus pero no se bien"})
    assert v1["ultima_intencion"] == "respuesta_parcial"
    assert v1["esperando_respuesta_misma_pregunta"] is True
    assert v1["siguiente_pregunta"]["id"] == "e1"
    assert v1["siguiente_pregunta"]["texto"] != v0["siguiente_pregunta"]["texto"]
    assert "Cuéntame" in v1["siguiente_pregunta"]["texto"]

    v2 = ses.responder({"turno_id": v1["turno_id"], "pregunta_id": "e1", "texto_libre": "me gusta armar robots y cohetes"})
    assert v2["siguiente_pregunta"]["id"] == "e2"
    insp = ses.inspeccion_laboratorio()
    assert "robótica" in insp["intereses_vigentes"]
    assert "construir prototipos" in insp["intereses_vigentes"]
    assert "armar circuitos" in insp["intereses_vigentes"]

    # Confirmar bloqueo PII en reformulacion (sin bloquear 'cuéntame' legítimo)
    from app.llm import LLMResponseError
    with pytest.raises(LLMResponseError, match="reformulacion"):
        Entrevistador._validar_payload_conversacion(
            {
                "intencion": "incertidumbre",
                "actividades_declaradas": [],
                "etiquetas": [],
                "retirar_etiquetas": [],
                "requiere_conservar_turno": True,
                "profundizar": False,
                "frase": "Anotado.",
                "respuesta_duda": "",
                "transicion": "Seguimos.",
                "reformulacion": "Dime tu dirección exacta para continuar.",
                "redaccion_id": "base",
                "alerta_bienestar": False,
            },
            etiquetas=frozenset(vocab.intereses),
            redacciones_permitidas={"base"},
            validador_base=ent._validar,
        )
