"""Laboratorio visual de desarrollo: apagado por defecto y, encendido, devuelve la instantánea."""
import pytest
from fastapi.testclient import TestClient

from app.catalogo_manantial import RUTA_CARRERAS, RUTA_PERFILES
from app.main import crear_app

pytestmark = pytest.mark.skipif(
    not (RUTA_CARRERAS.exists() and RUTA_PERFILES.exists()),
    reason="CSV de Manantial no disponibles localmente (no se versionan)",
)


def test_laboratorio_apagado_por_defecto(monkeypatch):
    monkeypatch.delenv("TURUMBO_LABORATORIO", raising=False)
    with TestClient(crear_app()) as c:
        assert c.get("/laboratorio").status_code == 404
        assert c.get("/api/laboratorio/sesiones").status_code == 404


def test_laboratorio_encendido_devuelve_ranking_con_aportes(monkeypatch):
    monkeypatch.setenv("TURUMBO_LABORATORIO", "true")
    with TestClient(crear_app()) as c:
        assert c.get("/laboratorio").status_code == 200
        r = c.post("/api/conversaciones").json()
        cid = r["conversacion_id"]
        p = r["siguiente_pregunta"]
        c.post(f"/api/conversaciones/{cid}/respuestas",
               json={"turno_id": r["turno_id"], "pregunta_id": p["id"], "opciones": ["B"]})
        assert c.get("/api/laboratorio/sesiones").json()[0]["id"] == cid
        s = c.get(f"/api/laboratorio/sesiones/{cid}").json()
        assert set(s["pesos"]) == {"intereses", "fortalezas", "academico", "asequibilidad", "preferencia"}
        assert len(s["filas"]) >= 10
        for f in s["filas"][:10]:
            aportes = sum(v["aporte"] for v in f["componentes"].values() if v)
            assert aportes == pytest.approx(f["puntaje"], abs=0.01)
        assert c.get("/api/laboratorio/sesiones/no-existe").status_code == 404
