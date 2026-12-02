"""Perfiles de validación de calidad: tecnológico, creativo e indeciso con presupuesto limitado.

Recorren las 11 preguntas oficiales (banco-turumbo.json) por la API real y fijan los
resultados documentados en docs/perfiles-validacion-calidad.md. Se omiten si los CSV
de Manantial no están en data/ (no se versionan).
"""
import pytest
from fastapi.testclient import TestClient

from app.catalogo_manantial import RUTA_CARRERAS, RUTA_PERFILES
from app.main import crear_app

pytestmark = pytest.mark.skipif(
    not (RUTA_CARRERAS.exists() and RUTA_PERFILES.exists()),
    reason="CSV de Manantial no disponibles localmente (no se versionan)",
)

# Respuestas por pregunta. b1/b2 son las dos preguntas del área que elige el sistema.
PERFILES = {
    "tecnologico": {
        "a1": ["B"], "a2": ["C"], "a3": ["A"], "a4": ["A"], "a5": ["D"], "b1": ["B"], "b2": ["A"],
        "c1": {"Matemática": "AD", "Comunicación": "A", "Ciencia y Tecnología": "AD", "Ciencias Sociales": "B",
               "Inglés": "A", "Arte y Cultura": "B", "Educación para el Trabajo": "A"},
        "c2": ["C"], "c3": ["A"], "c4": ["D"],
    },
    "creativo": {
        "a1": ["A"], "a2": ["A"], "a3": ["A"], "a4": ["D"], "a5": ["C"], "b1": ["A"], "b2": ["A"],
        "c1": {"Matemática": "B", "Comunicación": "A", "Ciencia y Tecnología": "B", "Ciencias Sociales": "A",
               "Inglés": "B", "Arte y Cultura": "AD", "Educación para el Trabajo": "A"},
        "c2": ["B"], "c3": ["B"], "c4": ["D"],
    },
    "indeciso_presupuesto_limitado": {
        "a1": ["C"], "a2": ["B"], "a3": ["D"], "a4": ["B"], "a5": ["B"], "b1": ["A"], "b2": ["A"],
        "c1": {"Matemática": "B", "Comunicación": "A", "Ciencia y Tecnología": "B", "Ciencias Sociales": "A",
               "Inglés": "No sé", "Arte y Cultura": "B", "Educación para el Trabajo": "No sé"},
        "c2": ["A"], "c3": ["E"], "c4": ["G"],
    },
}

ESPERADO = {
    "tecnologico": {"area": "tecnologia", "caminos": ["C02", "C08", "C27"],
                    "tipos": ["Carrera universitaria", "Carrera universitaria", "Programa técnico"]},
    "creativo": {"area": "arte_diseno", "caminos": ["C39", "C35", "C22"],
                 "tipos": ["Programa técnico", "Programa técnico", "Carrera universitaria"]},
    "indeciso_presupuesto_limitado": {"area": "salud", "caminos": ["C12", "C15", "C34"],
                                      "tipos": ["Carrera universitaria", "Carrera universitaria", "Programa técnico"]},
}

TUTOR = {
    "P01": ["C27", "C30", "C01"], "P02": ["C12", "C34", "C11"], "P03": ["C26", "C25", "C39"],
    "P04": ["C40", "C20", "C30"], "P05": ["C36", "C16", "C35"], "P06": ["C32", "C29", "C08"],
    "P07": ["C09", "C11", "C02"], "P08": ["C21", "C18", "C22"], "P09": ["C37", "C17", "C18"],
    "P10": ["C39", "C22", "C26"],
}


@pytest.fixture(scope="module")
def cliente():
    with TestClient(crear_app()) as c:
        yield c


def recorrer(c, respuestas):
    r = c.post("/api/conversaciones").json()
    cid, preguntas = r["conversacion_id"], []
    while r.get("siguiente_pregunta"):
        p = r["siguiente_pregunta"]
        valor = respuestas[p["id"][:2]]
        cuerpo = {"turno_id": r["turno_id"], "pregunta_id": p["id"]}
        cuerpo.update({"notas": valor} if isinstance(valor, dict) else {"opciones": valor})
        preguntas.append(p["id"])
        r = c.post(f"/api/conversaciones/{cid}/respuestas", json=cuerpo).json()
        assert r.get("estado") != "error", r
    final = c.post(f"/api/conversaciones/{cid}/orientar?habilitar_aclaraciones=true").json()
    return cid, preguntas, final


@pytest.fixture(scope="module")
def corridas(cliente):
    return {nombre: recorrer(cliente, r) for nombre, r in PERFILES.items()}


@pytest.mark.parametrize("nombre", sorted(PERFILES))
def test_once_preguntas_y_area_detectada(corridas, nombre):
    _, preguntas, _ = corridas[nombre]
    assert len(preguntas) == 11
    area = ESPERADO[nombre]["area"]
    assert preguntas[5:7] == [f"b1_{area}", f"b2_{area}"]


@pytest.mark.parametrize("nombre", sorted(PERFILES))
def test_caminos_esperados(corridas, nombre):
    resultado = corridas[nombre][2]["resultado"]
    assert resultado["estado"] == "orientacion" and resultado["verificado"] is True
    assert [c["carrera_id"] for c in resultado["caminos"]] == ESPERADO[nombre]["caminos"]
    assert [c["tipo"] for c in resultado["caminos"]] == ESPERADO[nombre]["tipos"]
    assert not any(c["opcion_para_explorar"] for c in resultado["caminos"])


def test_presupuesto_limitado_solo_recibe_opciones_con_alternativa_publica(corridas):
    for c in corridas["indeciso_presupuesto_limitado"][2]["resultado"]["caminos"]:
        assert c["pension_mensual_min_soles_ref"] == 0


def test_creativo_con_presupuesto_500_no_recibe_carreras_fuera_de_presupuesto(corridas):
    for c in corridas["creativo"][2]["resultado"]["caminos"]:
        assert c["pension_mensual_min_soles_ref"] <= 500


def test_solo_el_indeciso_recibe_aclaracion_de_tipo(corridas):
    for nombre, (_, _, final) in corridas.items():
        acl = final["conversacion"]["aclaracion"]
        if nombre == "indeciso_presupuesto_limitado":
            assert acl["necesita_aclaracion"] and acl["motivo_aclaracion"] == "informacion_insuficiente"
            assert [o["etiqueta"] for o in acl["opciones_aclaracion"]] == ["Programa técnico", "Carrera universitaria"]
        else:
            assert not acl["necesita_aclaracion"] and acl["motivo_fin"] == "sin_ambiguedades"


@pytest.mark.parametrize("opcion, primero", [("o1", "C34"), ("o2", "C12")])
def test_aclaracion_del_indeciso_reordena_segun_lo_elegido(cliente, opcion, primero):
    cid, _, final = recorrer(cliente, PERFILES["indeciso_presupuesto_limitado"])
    acl = final["conversacion"]["aclaracion"]
    r = cliente.post(f"/api/conversaciones/{cid}/aclaraciones",
                     json={"pregunta_id": acl["pregunta_id"], "opcion_id": opcion}).json()
    caminos = [c["carrera_id"] for c in r["resultado"]["caminos"]]
    assert caminos[0] == primero and set(caminos) == {"C12", "C15", "C34"}


def test_resultados_reproducibles(cliente):
    for nombre, respuestas in PERFILES.items():
        caminos = [c["carrera_id"] for c in recorrer(cliente, respuestas)[2]["resultado"]["caminos"]]
        assert caminos == ESPERADO[nombre]["caminos"]


def test_panel_de_tutor(cliente):
    r = cliente.get("/api/tutor")
    assert r.status_code == 200
    panel = {p["perfil_id"]: [c["carrera_id"] for c in p["caminos"]] for p in r.json()["perfiles"]}
    assert panel == TUTOR
    for p in r.json()["perfiles"]:
        for c in p["caminos"]:
            assert set(c) == {"ranking", "carrera_id", "nombre", "tipo", "opcion_para_explorar"}
        explora = [c["opcion_para_explorar"] for c in p["caminos"]]
        assert explora == sorted(explora)
