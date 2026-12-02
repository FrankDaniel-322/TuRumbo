"""Soporte del botón "Continuar": GET /api/conversaciones/{id} reanuda en cualquier etapa."""
import pytest
from fastapi.testclient import TestClient

from app.catalogo_manantial import RUTA_CARRERAS, RUTA_PERFILES
from app.main import crear_app

pytestmark = pytest.mark.skipif(
    not (RUTA_CARRERAS.exists() and RUTA_PERFILES.exists()),
    reason="CSV de Manantial no disponibles localmente (no se versionan)",
)

NOTAS = {"Matemática": "AD", "Comunicación": "A", "Ciencia y Tecnología": "AD", "Ciencias Sociales": "B",
         "Inglés": "A", "Arte y Cultura": "B", "Educación para el Trabajo": "A"}


@pytest.fixture(scope="module")
def cliente():
    with TestClient(crear_app()) as c:
        yield c


def responder(c, cid, r):
    p = r["siguiente_pregunta"]
    cuerpo = {"turno_id": r["turno_id"], "pregunta_id": p["id"]}
    cuerpo.update({"notas": NOTAS} if p.get("tipo_respuesta") == "notas_cursos" else {"opciones": ["A"]})
    return c.post(f"/api/conversaciones/{cid}/respuestas", json=cuerpo).json()


def test_continuar_a_mitad_devuelve_la_misma_pregunta_sin_resultado(cliente):
    r = cliente.post("/api/conversaciones").json()
    cid = r["conversacion_id"]
    for _ in range(3):
        r = responder(cliente, cid, r)
    g = cliente.get(f"/api/conversaciones/{cid}").json()
    assert g["progreso"]["respondidas"] == 3 and g["resultado"] is None
    assert g["siguiente_pregunta"]["id"] == r["siguiente_pregunta"]["id"]
    # el turno devuelto por GET es válido para seguir respondiendo
    assert responder(cliente, cid, g)["progreso"]["respondidas"] == 4


def test_continuar_tras_resultados_devuelve_el_resultado(cliente):
    r = cliente.post("/api/conversaciones").json()
    cid = r["conversacion_id"]
    while r.get("siguiente_pregunta"):
        r = responder(cliente, cid, r)
    antes = cliente.post(f"/api/conversaciones/{cid}/orientar").json()
    g = cliente.get(f"/api/conversaciones/{cid}").json()
    assert g["estado_conversacion"] in {"aclarando", "finalizada"}
    assert g["resultado"] == antes["resultado"]
    assert g["siguiente_pregunta"] is None


def test_sesion_inexistente_responde_410_para_ocultar_el_boton(cliente):
    r = cliente.get("/api/conversaciones/no-existe")
    assert r.status_code == 410 and r.json()["codigo"] == "SESION_CADUCADA"
