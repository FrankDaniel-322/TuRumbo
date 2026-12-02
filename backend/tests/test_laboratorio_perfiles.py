"""Validación con el laboratorio: recorre los perfiles de calidad respuesta a respuesta y revisa
que lo que muestra el laboratorio sea coherente con el producto y con el diseño del puntaje.

Se omite si los CSV de Manantial no están en data/ (no se versionan).
"""
import pytest
from fastapi.testclient import TestClient

from app.catalogo_manantial import RUTA_CARRERAS, RUTA_PERFILES
from app.main import crear_app
from tests.test_perfiles_calidad import ESPERADO, PERFILES

pytestmark = pytest.mark.skipif(
    not (RUTA_CARRERAS.exists() and RUTA_PERFILES.exists()),
    reason="CSV de Manantial no disponibles localmente (no se versionan)",
)

AREA_DE_CARRERA_ESPERADA = {  # área del catálogo que debe dominar el top 3 de cada perfil
    "tecnologico": {"Tecnología"},
    "creativo": {"Arte y diseño"},
    "indeciso_presupuesto_limitado": {"Salud"},
}
# El indeciso responde "Todavía no sé" en preferencia (c3=E): ese criterio queda sin evaluar,
# la cobertura máxima es 0.75 (85 % menos el 10 % de preferencia) y es lo correcto.
COBERTURA_FINAL = {"tecnologico": 0.85, "creativo": 0.85, "indeciso_presupuesto_limitado": 0.75}


@pytest.fixture(scope="module")
def cliente(monkeypatch_module):
    with TestClient(crear_app()) as c:
        yield c


@pytest.fixture(scope="module")
def monkeypatch_module():
    mp = pytest.MonkeyPatch()
    mp.setenv("TURUMBO_LABORATORIO", "true")
    yield mp
    mp.undo()


def recorrer_con_laboratorio(c, respuestas, c4=None):
    """Responde las 11 preguntas; devuelve (cid, pasos del laboratorio, resultado final)."""
    r = c.post("/api/conversaciones").json()
    cid = r["conversacion_id"]
    pasos = [("inicio", c.get(f"/api/laboratorio/sesiones/{cid}").json())]
    while r.get("siguiente_pregunta"):
        p = r["siguiente_pregunta"]
        valor = respuestas[p["id"][:2]]
        if c4 is not None and p["id"] == "c4":
            valor = [c4]
        cuerpo = {"turno_id": r["turno_id"], "pregunta_id": p["id"]}
        cuerpo.update({"notas": valor} if isinstance(valor, dict) else {"opciones": valor})
        pid = p["id"]
        r = c.post(f"/api/conversaciones/{cid}/respuestas", json=cuerpo).json()
        assert r.get("estado") != "error", r
        pasos.append((pid, c.get(f"/api/laboratorio/sesiones/{cid}").json()))
    final = c.post(f"/api/conversaciones/{cid}/orientar?habilitar_aclaraciones=true").json()
    pasos.append(("resultado", c.get(f"/api/laboratorio/sesiones/{cid}").json()))
    return cid, pasos, final


@pytest.fixture(scope="module")
def corridas(cliente):
    return {n: recorrer_con_laboratorio(cliente, r) for n, r in PERFILES.items()}


@pytest.mark.parametrize("nombre", sorted(PERFILES))
def test_el_laboratorio_muestra_los_mismos_tres_caminos_que_el_producto(corridas, nombre):
    _, pasos, final = corridas[nombre]
    lab = {f["posicion_top3"]: f["carrera_id"] for f in pasos[-1][1]["filas"] if f["posicion_top3"]}
    api = [c["carrera_id"] for c in final["resultado"]["caminos"]]
    assert [lab[i] for i in sorted(lab)] == api == ESPERADO[nombre]["caminos"]


@pytest.mark.parametrize("nombre", sorted(PERFILES))
def test_cobertura_nunca_baja_y_termina_en_lo_esperado(corridas, nombre):
    _, pasos, _ = corridas[nombre]
    cob = [max(f["cobertura"] for f in s["filas"][:10]) for _, s in pasos]
    assert cob == sorted(cob), cob  # cada respuesta agrega información, nunca la quita
    assert cob[0] == 0 and cob[-1] == pytest.approx(COBERTURA_FINAL[nombre])  # fortalezas no se pregunta


@pytest.mark.parametrize("nombre", sorted(PERFILES))
def test_aportes_suman_el_puntaje_en_cada_paso(corridas, nombre):
    for etiqueta, s in corridas[nombre][1]:
        for f in s["filas"][:10]:
            aportes = sum(v["aporte"] for v in f["componentes"].values() if v)
            assert aportes == pytest.approx(f["puntaje"], abs=0.01), (etiqueta, f["nombre"])


@pytest.mark.parametrize("nombre", sorted(PERFILES))
def test_cada_criterio_aparece_cuando_se_responde_su_pregunta(corridas, nombre):
    """Notas con c1, presupuesto con c2, preferencia con c3; antes no se evalúan."""
    primera = {}
    for etiqueta, s in corridas[nombre][1]:
        top = s["filas"][0]["componentes"]
        for criterio, v in top.items():
            if v is not None:
                primera.setdefault(criterio, etiqueta)
    assert primera["intereses"] in {"a1", "a2", "a3", "a4", "a5"}
    assert primera["academico"] == "c1"
    assert primera["asequibilidad"] == "c2"
    if nombre == "indeciso_presupuesto_limitado":
        assert "preferencia" not in primera  # "Todavía no sé": no se inventa una preferencia
    else:
        assert primera["preferencia"] == "c3"
    assert "fortalezas" not in primera  # el cuestionario no recolecta fortalezas


@pytest.mark.parametrize("nombre", sorted(PERFILES))
def test_c4_no_cambia_ranking_ni_puntajes(corridas, nombre):
    _, pasos, _ = corridas[nombre]
    antes_c4 = dict(pasos)["c3"]["filas"][:10]
    despues_c4 = dict(pasos)["c4"]["filas"][:10]
    assert [(f["carrera_id"], f["puntaje"]) for f in antes_c4] == [(f["carrera_id"], f["puntaje"]) for f in despues_c4] or \
        {f["puntaje"] for f in antes_c4} == {f["puntaje"] for f in despues_c4}


@pytest.mark.parametrize("nombre", sorted(PERFILES))
def test_el_area_detectada_y_el_top3_tienen_sentido(corridas, nombre):
    _, pasos, _ = corridas[nombre]
    ultimo = pasos[-1][1]
    assert ultimo["area"] in AREA_DE_CARRERA_ESPERADA[nombre]  # el laboratorio muestra el nombre del área
    tres = sorted((f for f in ultimo["filas"] if f["posicion_top3"]), key=lambda f: f["posicion_top3"])
    assert tres[0]["area"] in AREA_DE_CARRERA_ESPERADA[nombre]  # la primera es del área esperada
    for f in tres:  # ninguna recomendada sin coincidencias reales con lo que el estudiante dijo
        assert f["intereses_en_comun"], f["nombre"]
        assert not f["exploratoria"]


@pytest.mark.parametrize("nombre", sorted(PERFILES))
def test_las_tres_recomendadas_mezclan_tipo_solo_si_no_sacrifican_compatibilidad(corridas, nombre):
    """Diversidad técnica/universitaria: lo que se aparta del orden por puntaje cuesta ≤ UMBRAL_DIVERSIDAD."""
    from app.motor_afinidad import UMBRAL_DIVERSIDAD
    filas = corridas[nombre][1][-1][1]["filas"]
    elegidas = [f for f in filas if f["posicion_top3"]]
    sacadas = [f for f in filas[:3] if not f["posicion_top3"]]  # del top 3 por puntaje que no entraron
    for entra in elegidas:
        if entra["posicion_puntaje"] > 3:
            assert max(s["puntaje"] for s in sacadas) - entra["puntaje"] <= UMBRAL_DIVERSIDAD + 1e-9, entra["nombre"]


@pytest.mark.parametrize("nombre", sorted(PERFILES))
@pytest.mark.parametrize("c4", list("ABCDEFG"))
def test_las_siete_preocupaciones_cambian_a_lo_sumo_el_orden_de_empates(cliente, nombre, c4):
    base = corridas_cache(cliente, nombre, None)
    otra = corridas_cache(cliente, nombre, c4)
    pb = {f["carrera_id"]: f["puntaje"] for f in base["filas"]}
    po = {f["carrera_id"]: f["puntaje"] for f in otra["filas"]}
    assert pb == po  # ningún puntaje cambia con ninguna preocupación
    assert {f["cobertura"] for f in base["filas"]} == {f["cobertura"] for f in otra["filas"]}
    # el orden solo puede diferir entre carreras con el mismo puntaje
    orden_b = [f["carrera_id"] for f in base["filas"]]
    orden_o = [f["carrera_id"] for f in otra["filas"]]
    if orden_b != orden_o:
        for i, (x, y) in enumerate(zip(orden_b, orden_o)):
            assert pb[x] == pb[y], (i, x, y)


_cache = {}


def corridas_cache(c, nombre, c4):
    if (nombre, c4) not in _cache:
        _cache[(nombre, c4)] = recorrer_con_laboratorio(c, PERFILES[nombre], c4)[1][-1][1]
    return _cache[(nombre, c4)]
