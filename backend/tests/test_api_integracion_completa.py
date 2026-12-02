"""Pruebas HTTP completas de SesionConversacion, SesionAclaracion, banco intercambiable y CORS Vite."""

import json
import pytest
from fastapi.testclient import TestClient

from app.agentes.entrevistador import Entrevistador
from app.catalogo_manantial import RUTA_CARRERAS, RUTA_PERFILES
from app.dialogo import BancoPreguntas
from app.integracion import InterpreteLocal
from app.main import RUTA_BANCO_DEMO, _cargar_banco, crear_app
from app.vocabulario import Vocabulario
from test_api import FlujoFalso, cliente, resultado_verificado
from test_integracion_backend import construir_sintetico


def cliente_conversacional():
    flujo = construir_sintetico()
    banco = BancoPreguntas.cargar(RUTA_BANCO_DEMO)
    flujo.analista.opciones = banco.mapa_opciones()
    vocab = Vocabulario(set(flujo.analista.vocabulario.intereses) | {"crear prototipos", "explorar materiales"})
    flujo.analista.vocabulario = vocab
    flujo.entrevistador = Entrevistador(InterpreteLocal(), vocab.intereses)
    flujo.analista.entrevistador = flujo.entrevistador
    app = crear_app(flujo, perfiles={}, banco=banco, fabrica=lambda: None)
    return TestClient(app), flujo


def test_swagger_documenta_rutas_conversacion_y_aclaracion():
    with cliente(FlujoFalso(resultado_verificado())) as c:
        esquema = c.get("/openapi.json").json()
    esperadas = {
        "/api/salud",
        "/api/orientar",
        "/api/orientaciones/{continuacion_id}/aclaraciones",
        "/api/reaccion",
        "/api/demo/{perfil_id}",
        "/api/conversaciones",
        "/api/conversaciones/{conversacion_id}",
        "/api/conversaciones/{conversacion_id}/respuestas",
        "/api/conversaciones/{conversacion_id}/orientar",
        "/api/conversaciones/{conversacion_id}/aclaraciones",
    }
    assert esperadas <= set(esquema["paths"])


def test_flujo_http_completo_conversacion_y_aclaraciones_con_banco_demo():
    c, _ = cliente_conversacional()
    with c:
        inicio = c.post("/api/conversaciones")
        assert inicio.status_code == 200
        data = inicio.json()
        cid = data["conversacion_id"]
        assert data["estado_conversacion"] == "entrevistando"
        assert data["siguiente_pregunta"]["id"] == "e1"
        assert data["banco"]["demostracion"] is True

        # e1 con alternativa del banco-demo
        r1 = c.post(
            f"/api/conversaciones/{cid}/respuestas",
            json={"turno_id": data["turno_id"], "pregunta_id": "e1", "opciones": ["crear"]},
        )
        assert r1.status_code == 200
        d = r1.json()
        assert d["progreso"]["respondidas"] == 1
        assert d["siguiente_pregunta"]["id"] == "e2"

        # e2 con duda conceptual: no debe avanzar el índice
        r_duda = c.post(
            f"/api/conversaciones/{cid}/respuestas",
            json={
                "turno_id": d["turno_id"],
                "pregunta_id": "e2",
                "texto_libre": "¿Qué diferencia hay entre carrera técnica y universitaria?",
            },
        )
        assert r_duda.status_code == 200
        d = r_duda.json()
        assert d["ultima_intencion"] == "solicitar_explicacion"
        assert d["esperando_respuesta_misma_pregunta"] is True
        assert d["progreso"]["respondidas"] == 1
        assert d["siguiente_pregunta"]["id"] == "e2"

        # Responder e2..e8 (mezclando alternativas y omitir)
        r_e2 = c.post(
            f"/api/conversaciones/{cid}/respuestas",
            json={"turno_id": d["turno_id"], "pregunta_id": "e2", "opciones": ["explorar"]},
        )
        assert r_e2.status_code == 200
        d = r_e2.json()
        for idx in range(3, 9):
            resp = c.post(
                f"/api/conversaciones/{cid}/respuestas",
                json={"turno_id": d["turno_id"], "pregunta_id": f"e{idx}", "omitir": True},
            )
            assert resp.status_code == 200
            d = resp.json()

        assert d["estado_conversacion"] == "lista_para_orientar"

        estado = c.get(f"/api/conversaciones/{cid}").json()
        assert estado["progreso"] == {"respondidas": 8, "total": 8}

        orient = c.post(f"/api/conversaciones/{cid}/orientar")
        assert orient.status_code == 200
        o_data = orient.json()
        assert o_data["resultado"]["estado"] == "orientacion"
        assert o_data["resultado"]["verificado"] is True
        assert len(o_data["resultado"]["caminos"]) == 3

        ac = o_data["conversacion"]["aclaracion"]
        if ac and ac["necesita_aclaracion"]:
            acl_resp = c.post(
                f"/api/conversaciones/{cid}/aclaraciones",
                json={"pregunta_id": ac["pregunta_id"], "omitir": True},
            )
            assert acl_resp.status_code == 200
            assert acl_resp.json()["conversacion"]["estado_conversacion"] == "finalizada"


def test_errores_http_conversacion_409_410_422_y_apoyo_200():
    c, _ = cliente_conversacional()
    with c:
        assert c.get("/api/conversaciones/no-existe").status_code == 410
        assert (
            c.post(
                "/api/conversaciones/no-existe/respuestas",
                json={"turno_id": "x", "pregunta_id": "e1", "omitir": True},
            ).status_code
            == 410
        )

        inicio = c.post("/api/conversaciones").json()
        cid = inicio["conversacion_id"]

        # Turno inválido o desactualizado -> 409
        conflicto = c.post(
            f"/api/conversaciones/{cid}/respuestas",
            json={"turno_id": "turno-viejo", "pregunta_id": "e1", "omitir": True},
        )
        assert conflicto.status_code == 409
        assert conflicto.json()["codigo"] == "CONFLICTO_ESTADO"

        # Opción inexistente -> 422 sin eco
        inval = c.post(
            f"/api/conversaciones/{cid}/respuestas",
            json={"turno_id": inicio["turno_id"], "pregunta_id": "e1", "opciones": ["inventada"]},
        )
        assert inval.status_code == 422
        assert "inventada" not in inval.text

        # Señal de riesgo -> HTTP 200 estado apoyo
        apoyo = c.post(
            f"/api/conversaciones/{cid}/respuestas",
            json={"turno_id": inicio["turno_id"], "pregunta_id": "e1", "texto_libre": "No quiero vivir"},
        )
        assert apoyo.status_code == 200
        assert apoyo.json()["estado_conversacion"] == "apoyo"


def test_orientar_con_aclaracion_opcional_y_cors_vite():
    c, _ = cliente_conversacional()
    with c:
        pre = c.options(
            "/api/conversaciones",
            headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "POST"},
        )
        assert pre.headers.get("access-control-allow-origin") == "http://localhost:5173"

        r = c.post("/api/orientar?ofrecer_aclaracion=true", json={"intereses": ["crear prototipos"]})
        assert r.status_code == 200
        body = r.json()
        assert body["resultado"]["estado"] == "orientacion"
        assert "aclaracion" in body and body["continuacion_id"]
        ac = body["aclaracion"]
        if ac["necesita_aclaracion"]:
            cont = c.post(
                f"/api/orientaciones/{body['continuacion_id']}/aclaraciones",
                json={"pregunta_id": ac["pregunta_id"], "opcion_id": ac["opciones_aclaracion"][0]["id"]},
            )
            assert cont.status_code == 200
            assert cont.json()["resultado"]["verificado"] is True


def test_banco_definitivo_intercambiable_por_variable_de_entorno(tmp_path, monkeypatch):
    banco = json.loads(RUTA_BANCO_DEMO.read_text(encoding="utf-8"))
    banco["version"] = "banco-personalizado-v2"
    banco["preguntas"][0]["alternativas"][0]["id"] = "alt_custom"
    ruta = tmp_path / "banco-personalizado.json"
    ruta.write_text(json.dumps(banco, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setenv("TURUMBO_BANCO_PREGUNTAS", str(ruta))
    cargado = _cargar_banco()
    assert cargado is not None
    assert cargado.version == "banco-personalizado-v2"
    assert ("e1", "alt_custom") in cargado.mapa_opciones()


reales = pytest.mark.skipif(
    not (RUTA_CARRERAS.exists() and RUTA_PERFILES.exists()),
    reason="CSV de Manantial no disponibles localmente",
)


@reales
def test_api_real_con_banco_demo_conversaciones_y_orientar_entrevista(monkeypatch):
    from app.main import crear_app as fabrica_app

    monkeypatch.setenv("TURUMBO_BANCO_PREGUNTAS", str(RUTA_BANCO_DEMO))
    with TestClient(fabrica_app()) as c:
        # 1. /api/orientar acepta escenario con opción real de banco-demo.json
        r_dir = c.post("/api/orientar", json={"escenarios": [{"id": "e1", "opciones": ["crear"]}]})
        assert r_dir.status_code == 200
        assert r_dir.json()["verificado"] is True

        # 2. Recorrido completo /api/conversaciones con Manantial real + aclaraciones
        d = c.post("/api/conversaciones").json()
        cid = d["conversacion_id"]
        for i in range(1, 9):
            payload = (
                {"turno_id": d["turno_id"], "pregunta_id": f"e{i}", "opciones": ["crear"]}
                if i == 1
                else {"turno_id": d["turno_id"], "pregunta_id": f"e{i}", "omitir": True}
            )
            resp = c.post(f"/api/conversaciones/{cid}/respuestas", json=payload)
            assert resp.status_code == 200
            d = resp.json()
        orient = c.post(f"/api/conversaciones/{cid}/orientar")
        assert orient.status_code == 200
        o = orient.json()
        assert o["resultado"]["verificado"] is True
        assert len(o["resultado"]["caminos"]) == 3
        ac = o["conversacion"]["aclaracion"]
        if ac and ac["necesita_aclaracion"]:
            acl = c.post(
                f"/api/conversaciones/{cid}/aclaraciones",
                json={"pregunta_id": ac["pregunta_id"], "opcion_id": ac["opciones_aclaracion"][0]["id"]},
            )
            assert acl.status_code == 200
            assert acl.json()["resultado"]["verificado"] is True
