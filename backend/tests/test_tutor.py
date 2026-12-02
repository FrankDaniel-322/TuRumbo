"""GET /api/tutor: panel con el top 3 de los perfiles ficticios, sin datos personales."""
import pytest

from app.catalogo_manantial import RUTA_CARRERAS, RUTA_PERFILES
from fastapi.testclient import TestClient

from app.main import crear_app

reales = pytest.mark.skipif(not (RUTA_CARRERAS.exists() and RUTA_PERFILES.exists()),
                            reason="CSV de Manantial no disponibles localmente (no se versionan)")


def test_tutor_sin_catalogo_responde_503():
    with TestClient(crear_app(None, perfiles={}, fabrica=lambda *a, **k: None)) as c:
        r = c.get("/api/tutor")
    assert r.status_code == 503 and r.json()["codigo"] == "ORIENTACION_NO_DISPONIBLE"


@reales
def test_tutor_lista_los_diez_perfiles_con_tres_caminos():
    with TestClient(crear_app()) as c:
        r = c.get("/api/tutor")
        again = c.get("/api/tutor")
    assert r.status_code == 200
    perfiles = r.json()["perfiles"]
    assert [p["perfil_id"] for p in perfiles] == [f"P{i:02d}" for i in range(1, 11)]
    for p in perfiles:
        assert [x["ranking"] for x in p["caminos"]] == [1, 2, 3]
        assert set(p["caminos"][0]) == {"ranking", "carrera_id", "nombre", "tipo", "opcion_para_explorar"}
    assert again.json() == r.json()  # se calcula una vez y se reutiliza


@reales
def test_tutor_no_expone_datos_del_perfil():
    with TestClient(crear_app()) as c:
        texto = c.get("/api/tutor").text.lower()
    for campo in ["ciudad", "edad", "preocupacion", "intereses", "presupuesto", "notas"]:
        assert f'"{campo}"' not in texto
