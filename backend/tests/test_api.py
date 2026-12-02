"""Pruebas HTTP de la API (Rol A).

Requieren app.contrato_publico e app.integracion (rama de integración de B); si aún no
están en la rama, se omiten. Las pruebas con CSV reales se omiten si no están en data/.
"""
import asyncio
import concurrent.futures

import pytest

pytest.importorskip("app.contrato_publico")
pytest.importorskip("app.integracion")

from fastapi.testclient import TestClient  # noqa: E402

from app.catalogo_manantial import RUTA_CARRERAS, RUTA_PERFILES  # noqa: E402
from app.main import crear_app  # noqa: E402
from app.workflows.nodos import ErrorOrientacion  # noqa: E402

CAMPOS_ERROR = {"estado", "codigo", "mensaje"}


def resultado_verificado(n=3, explorar=False):
    caminos = [{
        "carrera_id": f"DEMO-{i}", "ranking": i, "puntaje": 0.5, "evidencias": ["interna"],
        "opcion_para_explorar": explorar,
        "datos_catalogo": {"nombre": f"Ruta ficticia {i}", "tipo": "Programa técnico", "area": "Ensayo",
                           "duracion_anios": 2, "pension_mensual_min_soles_ref": 25,
                           "pension_mensual_max_soles_ref": 175, "requisitos": "Ficticio",
                           "salidas_laborales": "Ficticia", "costo_total_min_est": 500},
    } for i in range(1, n + 1)]
    return {"estado": "completado", "verificado": True, "perfil": {"intereses": ["x"]}, "caminos": caminos,
            "textos": {"explicaciones": [{"carrera_id": c["carrera_id"], "por_que_tu": "Porque sí.",
                                          "siguiente_paso": "Conversa con tu tutor."} for c in caminos],
                       "respuesta_preocupacion": "Tranquilo.", "familia": "Conversen juntos."}}


class FlujoFalso:
    def __init__(self, orientar=None, reaccionar=None):
        self._orientar, self._reaccionar = orientar, reaccionar
        self.entradas = []

    async def aorientar(self, entrada):
        self.entradas.append(entrada)
        if isinstance(self._orientar, BaseException):
            raise self._orientar
        return self._orientar

    async def areaccionar(self, pregunta_id, texto_libre):
        if isinstance(self._reaccionar, BaseException):
            raise self._reaccionar
        return self._reaccionar


def cliente(flujo, perfiles=None):
    return TestClient(crear_app(flujo, perfiles=perfiles or {}, fabrica=lambda: None))


# --- /api/orientar -------------------------------------------------------------

def test_orientar_devuelve_solo_la_proyeccion_publica():
    with cliente(FlujoFalso(resultado_verificado())) as c:
        r = c.post("/api/orientar", json={"intereses": ["programar"]})
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["estado"] == "orientacion" and cuerpo["verificado"] is True
    assert len(cuerpo["caminos"]) == 3
    assert not {"perfil", "textos", "puntaje"} & set(cuerpo)
    assert all(not {"puntaje", "evidencias", "datos_catalogo", "costo_total_min_est"} & set(x)
               for x in cuerpo["caminos"])


def test_orientar_apoyo_es_200_sin_carreras():
    with cliente(FlujoFalso({"estado": "apoyo", "mensaje": "Busca apoyo."})) as c:
        r = c.post("/api/orientar", json={"preocupacion": "..."})
    assert r.status_code == 200 and r.json() == {"estado": "apoyo", "mensaje": "Busca apoyo."}


@pytest.mark.parametrize("cuerpo", [
    {"campo_desconocido": 1},
    {"notas": {"Matemática": "Z"}},
    {"presupuesto_mensual_soles": -5},
    {"escenarios": [{"id": "e9"}]},
])
def test_esquema_invalido_es_422_sin_eco_de_la_entrada(cuerpo):
    with cliente(FlujoFalso(resultado_verificado())) as c:
        r = c.post("/api/orientar", json=cuerpo)
    assert r.status_code == 422
    assert set(r.json()) == CAMPOS_ERROR and r.json()["codigo"] == "ENTRADA_INVALIDA"
    assert "campo_desconocido" not in r.text and "Z" not in r.json()["mensaje"]


def test_json_malformado_es_422():
    with cliente(FlujoFalso(resultado_verificado())) as c:
        r = c.post("/api/orientar", content=b"{no es json", headers={"Content-Type": "application/json"})
    assert r.status_code == 422 and r.json()["codigo"] == "ENTRADA_INVALIDA"


def test_rechazo_del_flujo_por_datos_personales_es_422_sin_detalle():
    secreto = "No incluyas correos: alguien@ejemplo.com"
    with cliente(FlujoFalso(ValueError(secreto))) as c:
        r = c.post("/api/orientar", json={"preocupacion": "mi correo es alguien@ejemplo.com"})
    assert r.status_code == 422 and "ejemplo.com" not in r.text


@pytest.mark.parametrize("fallo", [ErrorOrientacion("Tiempo global agotado"), RuntimeError("interno"),
                                   KeyError("caminos")])
def test_fallo_interno_es_503_sin_detalle(fallo):
    with cliente(FlujoFalso(fallo)) as c:
        r = c.post("/api/orientar", json={})
    assert r.status_code == 503 and r.json()["codigo"] == "ORIENTACION_NO_DISPONIBLE"
    assert "agotado" not in r.text and "interno" not in r.text


def test_resultado_sin_verificar_nunca_se_entrega():
    no_verificado = resultado_verificado() | {"verificado": False}
    with cliente(FlujoFalso(no_verificado)) as c:
        r = c.post("/api/orientar", json={})
    assert r.status_code == 503


def test_sin_catalogo_responde_503():
    with cliente(None) as c:
        assert c.post("/api/orientar", json={}).status_code == 503
        assert c.get("/api/salud").json()["orientacion_disponible"] is False


def test_cancelacion_no_se_convierte_en_respuesta():
    app = crear_app(FlujoFalso(asyncio.CancelledError()), perfiles={}, fabrica=lambda: None)
    with pytest.raises((asyncio.CancelledError, concurrent.futures.CancelledError)):  # se propaga, sin 422/503
        with TestClient(app) as c:
            c.post("/api/orientar", json={})


# --- /api/reaccion -------------------------------------------------------------

def test_reaccion_normal():
    r_flujo = {"frase": "¡Qué interesante!", "etiquetas": ["arreglar cosas"], "alerta_bienestar": False}
    with cliente(FlujoFalso(reaccionar=r_flujo)) as c:
        r = c.post("/api/reaccion", json={"pregunta_id": "e3", "texto_libre": "Arreglo cosas"})
    assert r.status_code == 200
    assert r.json() == {"estado": "reaccion", **r_flujo}


@pytest.mark.parametrize("cuerpo", [{"pregunta_id": "e9", "texto_libre": "x"},
                                    {"pregunta_id": "e1", "texto_libre": ""},
                                    {"pregunta_id": "e1", "texto_libre": "x" * 1001},
                                    {"pregunta_id": "e1"}])
def test_reaccion_invalida_es_422(cuerpo):
    with cliente(FlujoFalso(reaccionar={})) as c:
        r = c.post("/api/reaccion", json=cuerpo)
    assert r.status_code == 422 and r.json()["codigo"] == "ENTRADA_INVALIDA"


def test_reaccion_apoyo():
    with cliente(FlujoFalso(reaccionar={"estado": "apoyo", "mensaje": "Busca apoyo."})) as c:
        r = c.post("/api/reaccion", json={"pregunta_id": "e1", "texto_libre": "..."})
    assert r.status_code == 200 and r.json()["estado"] == "apoyo"


# --- /api/demo, /api/salud, Swagger, CORS --------------------------------------

def test_demo_usa_el_perfil_del_csv():
    flujo = FlujoFalso(resultado_verificado())
    perfiles = {"P01": {"id": "P01", "intereses": "programar;tecnología", "fortalezas": "", "grado": "5"}}
    with cliente(flujo, perfiles) as c:
        r = c.get("/api/demo/P01")
    assert r.status_code == 200 and r.json()["estado"] == "orientacion"
    assert flujo.entradas[0]["intereses"] == ["programar", "tecnología"]


@pytest.mark.parametrize("perfil_id", ["P00", "P11", "X01", "p01", "P1"])
def test_demo_id_invalido_es_422(perfil_id):
    with cliente(FlujoFalso(resultado_verificado())) as c:
        assert c.get(f"/api/demo/{perfil_id}").status_code == 422


def test_demo_sin_perfiles_es_503():
    with cliente(FlujoFalso(resultado_verificado())) as c:
        assert c.get("/api/demo/P01").status_code == 503


def test_swagger_documenta_los_endpoints():
    with cliente(FlujoFalso(resultado_verificado())) as c:
        esquema = c.get("/openapi.json").json()
        assert c.get("/docs").status_code == 200
    assert {"/api/orientar", "/api/reaccion", "/api/demo/{perfil_id}", "/api/salud"} <= set(esquema["paths"])
    orientar = esquema["paths"]["/api/orientar"]["post"]
    assert {"200", "422", "503"} <= set(orientar["responses"])
    assert orientar["requestBody"]["content"]["application/json"]["examples"]


def test_cors_permite_el_frontend_local():
    with cliente(FlujoFalso(resultado_verificado())) as c:
        r = c.options("/api/orientar", headers={"Origin": "http://localhost:5173",
                                                "Access-Control-Request-Method": "POST"})
        otro = c.options("/api/orientar", headers={"Origin": "https://sitio-ajeno.example",
                                                   "Access-Control-Request-Method": "POST"})
    assert r.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert "access-control-allow-origin" not in otro.headers


def test_no_expone_los_csv():
    with cliente(FlujoFalso(resultado_verificado())) as c:
        for ruta in ["/data/manantial-carreras.csv", "/manantial-carreras.csv", "/static/manantial-perfiles.csv"]:
            assert c.get(ruta).status_code == 404


# --- Flujo real con los CSV de Manantial (se omite si no están) -----------------

reales = pytest.mark.skipif(not (RUTA_CARRERAS.exists() and RUTA_PERFILES.exists()),
                            reason="CSV de Manantial no disponibles localmente (no se versionan)")


@pytest.fixture(scope="module")
def cliente_real():
    from app.main import crear_app as fabrica_app
    with TestClient(fabrica_app()) as c:
        yield c


@reales
@pytest.mark.parametrize("perfil_id", [f"P{i:02d}" for i in range(1, 11)])
def test_demo_real_diez_perfiles(cliente_real, perfil_id):
    r = cliente_real.get(f"/api/demo/{perfil_id}")
    assert r.status_code == 200, r.text
    cuerpo = r.json()
    assert cuerpo["verificado"] is True and len(cuerpo["caminos"]) == 3
    assert [c["ranking"] for c in cuerpo["caminos"]] == [1, 2, 3]


@reales
def test_orientar_real_con_datos_personales_es_422(cliente_real):
    r = cliente_real.post("/api/orientar", json={"preocupacion": "escríbeme a alguien@ejemplo.com"})
    assert r.status_code == 422 and "ejemplo.com" not in r.text


@reales
def test_orientar_real_y_salud(cliente_real):
    r = cliente_real.post("/api/orientar", json={"intereses": ["programar"], "presupuesto_mensual_soles": 600})
    assert r.status_code == 200 and r.json()["estado"] == "orientacion"
    assert cliente_real.get("/api/salud").json() == {"estado": "ok", "orientacion_disponible": True,
                                                     "demo_disponible": True}
