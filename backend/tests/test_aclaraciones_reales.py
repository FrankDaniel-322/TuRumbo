"""Aclaración opcional con el Buscador real y los 10 perfiles de Manantial (Rol A).

Complementa test_aclaraciones.py (datos sintéticos): aquí se recorre el ciclo completo
con el catálogo real. Se omite si los CSV no están en data/ (no se versionan).
"""
import csv

import pytest

from app.aclaraciones import MAX_PREGUNTAS_ACLARACION, SesionAclaracion, diagnostico_desde_buscador
from app.agentes.analista import adaptar_perfil_csv
from app.catalogo_manantial import RUTA_CARRERAS, RUTA_PERFILES
from app.integracion import crear_orientacion_local

pytestmark = pytest.mark.skipif(
    not (RUTA_CARRERAS.exists() and RUTA_PERFILES.exists()),
    reason="CSV de Manantial no disponibles localmente (no se versionan)",
)

IDS = [f"P{i:02d}" for i in range(1, 11)]


@pytest.fixture(scope="module")
def flujo():
    return crear_orientacion_local()


@pytest.fixture(scope="module")
def filas():
    with open(RUTA_PERFILES, encoding="utf-8-sig", newline="") as archivo:
        return {f["id"]: f for f in csv.DictReader(archivo)}


def abrir(flujo, filas, pid, **kwargs):
    resultado = flujo.orientar(adaptar_perfil_csv(filas[pid]))
    return SesionAclaracion(flujo, resultado, diagnosticar=diagnostico_desde_buscador(flujo.buscador),
                            habilitar=True, **kwargs)


def recorrer(sesion, elegir=lambda opciones: opciones[0]["id"]):
    """Responde cada pregunta con `elegir`; devuelve la lista de estados y de resultados."""
    estados, resultados = [sesion.estado_publico()], [sesion.resultado_publico()]
    while estados[-1]["necesita_aclaracion"]:
        e = estados[-1]
        estados.append(sesion.continuar({"pregunta_id": e["pregunta_id"], "opcion_id": elegir(e["opciones_aclaracion"])}))
        resultados.append(sesion.resultado_publico())
    return estados, resultados


@pytest.mark.parametrize("pid", IDS)
def test_ciclo_completo_respeta_limite_y_no_repite_criterios(flujo, filas, pid):
    sesion = abrir(flujo, filas, pid)
    estados, _ = recorrer(sesion)
    final = estados[-1]
    assert final["finalizada"] and not final["necesita_aclaracion"]
    assert final["preguntas_realizadas"] <= MAX_PREGUNTAS_ACLARACION
    assert final["motivo_fin"] in {"sin_ambiguedades", "limite", "sin_preguntas_nuevas"}
    ids = [e["pregunta_id"] for e in estados if e["pregunta_id"]]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("pid", IDS)
def test_cada_resultado_intermedio_sigue_verificado_y_valido(flujo, filas, pid):
    _, resultados = recorrer(abrir(flujo, filas, pid))
    for r in resultados:
        assert r["estado"] == "orientacion" and r["verificado"] is True
        assert 1 <= len(r["caminos"]) <= 3
        assert [c["ranking"] for c in r["caminos"]] == list(range(1, len(r["caminos"]) + 1))
        assert len({c["carrera_id"] for c in r["caminos"]}) == len(r["caminos"])


@pytest.mark.parametrize("pid", IDS)
def test_omitir_cierra_sin_cambiar_resultados(flujo, filas, pid):
    sesion = abrir(flujo, filas, pid)
    estado = sesion.estado_publico()
    if not estado["necesita_aclaracion"]:
        pytest.skip("este perfil no tiene preguntas")
    antes = sesion.resultado_publico()
    cerrado = sesion.continuar({"pregunta_id": estado["pregunta_id"], "omitir": True})
    assert cerrado["finalizada"] and cerrado["motivo_fin"] == "omitida"
    assert sesion.resultado_publico() == antes
    with pytest.raises(ValueError):
        sesion.continuar({"pregunta_id": estado["pregunta_id"], "omitir": True})


@pytest.mark.parametrize("pid", IDS)
def test_nunca_pregunta_el_presupuesto_si_ya_se_conoce(flujo, filas, pid):
    sesion = abrir(flujo, filas, pid)
    if sesion.perfil.presupuesto_max_soles is None:
        pytest.skip("perfil sin presupuesto: sí puede preguntarse")
    estados, _ = recorrer(sesion)
    assert all(e["pregunta_aclaracion"] is None or "monto" not in e["pregunta_aclaracion"] for e in estados)


def test_opciones_de_aclaracion_vienen_de_las_carreras_mostradas(flujo, filas):
    for pid in IDS:
        sesion = abrir(flujo, filas, pid)
        estado = sesion.estado_publico()
        if not estado["necesita_aclaracion"]:
            continue
        etiquetas = [o["etiqueta"] for o in estado["opciones_aclaracion"]]
        assert 2 <= len(etiquetas) <= 8 and len(set(etiquetas)) == len(etiquetas)
        caminos = sesion.resultado_publico()["caminos"]
        if "tipo" in estado["pregunta_aclaracion"] or "alternativa" in estado["pregunta_aclaracion"]:
            assert set(etiquetas) <= {c["tipo"] for c in caminos}


def test_p09_empate_ofrece_preferencia_y_la_respuesta_la_aplica(flujo, filas):
    sesion = abrir(flujo, filas, "P09")
    estado = sesion.estado_publico()
    assert estado["necesita_aclaracion"] and estado["motivo_aclaracion"] == "empate"
    por_etiqueta = {o["etiqueta"]: o["id"] for o in estado["opciones_aclaracion"]}
    assert {"Programa técnico", "Carrera universitaria"} <= set(por_etiqueta)
    sesion.continuar({"pregunta_id": estado["pregunta_id"], "opcion_id": por_etiqueta["Programa técnico"]})
    assert sesion.perfil.preferencia == "programa técnico"
    assert sesion.resultado_publico()["caminos"][0]["tipo"] == "Programa técnico"


def test_p09_elegir_universitaria_pone_la_universitaria_primero(flujo, filas):
    sesion = abrir(flujo, filas, "P09")
    estado = sesion.estado_publico()
    por_etiqueta = {o["etiqueta"]: o["id"] for o in estado["opciones_aclaracion"]}
    sesion.continuar({"pregunta_id": estado["pregunta_id"], "opcion_id": por_etiqueta["Carrera universitaria"]})
    assert sesion.resultado_publico()["caminos"][0]["tipo"] == "Carrera universitaria"


@pytest.mark.parametrize("pid", IDS)
def test_limite_cero_deshabilita_las_preguntas(flujo, filas, pid):
    estado = abrir(flujo, filas, pid, max_preguntas=0).estado_publico()
    assert estado["finalizada"] and estado["motivo_fin"] == "deshabilitada" and not estado["necesita_aclaracion"]


@pytest.mark.parametrize("pid", IDS)
def test_respuesta_ajena_o_repetida_no_cambia_el_estado(flujo, filas, pid):
    sesion = abrir(flujo, filas, pid)
    estado = sesion.estado_publico()
    if not estado["necesita_aclaracion"]:
        pytest.skip("este perfil no tiene preguntas")
    antes = (sesion.estado_publico(), sesion.resultado_publico())
    for cuerpo in ({"pregunta_id": "otra-orientacion", "opcion_id": "o1"},
                   {"pregunta_id": estado["pregunta_id"], "opcion_id": "o99"}):
        with pytest.raises(ValueError):
            sesion.continuar(cuerpo)
    assert (sesion.estado_publico(), sesion.resultado_publico()) == antes


def test_el_buscador_sigue_igual_sin_aclaraciones(flujo, filas):
    # La sesión solo lee: abrirla no cambia lo que devuelve el Buscador para el mismo perfil.
    for pid in IDS:
        perfil_csv = adaptar_perfil_csv(filas[pid])
        antes = [c["carrera_id"] for c in flujo.orientar(perfil_csv)["caminos"]]
        abrir(flujo, filas, pid)
        despues = [c["carrera_id"] for c in flujo.orientar(perfil_csv)["caminos"]]
        assert antes == despues
