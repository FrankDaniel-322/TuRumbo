import csv

import pytest

from app.agentes.analista import Analista, adaptar_perfil_csv
from app.agentes.buscador import Buscador
from app.agentes.verificador import verificar_datos
from app.catalogo_manantial import (MAPA_REGIONES, RUTA_CARRERAS, RUTA_PERFILES,
                                    cargar_catalogo, vocabulario_manantial)
from app.conocimiento import CatalogoEnMemoria
from app.modelos import Perfil

pytestmark = pytest.mark.skipif(
    not (RUTA_CARRERAS.exists() and RUTA_PERFILES.exists()),
    reason="CSV de Manantial no disponibles localmente (no se versionan)",
)


@pytest.fixture(scope="module")
def catalogo():
    return cargar_catalogo()


@pytest.fixture(scope="module")
def analista(catalogo):
    return Analista(vocabulario_manantial(catalogo), regiones=MAPA_REGIONES)


@pytest.fixture(scope="module")
def filas_perfiles():
    with open(RUTA_PERFILES, encoding="utf-8-sig", newline="") as archivo:
        return list(csv.DictReader(archivo))


def test_diez_perfiles_tres_caminos_validos(catalogo, analista, filas_perfiles):
    buscador = Buscador(catalogo)
    assert len(filas_perfiles) == 10
    for fila in filas_perfiles:
        perfil = analista.analizar(adaptar_perfil_csv(fila))
        carreras = buscador.buscar(perfil)
        ids = [c.carrera_id for c in carreras]
        assert len(carreras) == 3, fila["id"]
        assert len(set(ids)) == 3, fila["id"]
        assert [c.ranking for c in carreras] == [1, 2, 3], fila["id"]
        verificar_datos(carreras, catalogo.obtener(ids))  # lanza ValueError si hay discrepancias


def test_videojuegos_musica_videos_no_se_infieren(analista, filas_perfiles):
    p01 = analista.analizar(adaptar_perfil_csv(filas_perfiles[0]))
    assert "programar" in p01.intereses and "tecnología" in p01.intereses
    assert "videojuegos" not in p01.intereses
    assert "videojuegos" in p01.desconocidos

    p10 = analista.analizar(adaptar_perfil_csv(filas_perfiles[9]))
    assert p10.intereses == []
    assert {"música", "videos", "varias cosas"} <= set(p10.desconocidos)
    assert p10.exploratorio


def test_presupuesto_no_indicado_no_rompe_el_buscador(catalogo):
    perfil = Perfil(intereses=["programar"], presupuesto_max_soles=None)
    carreras = Buscador(catalogo).buscar(perfil)
    assert len(carreras) == 3
    assert all(any("No evaluado por falta de datos" in e and "asequibilidad" in e for e in c.evidencias)
               for c in carreras)


def test_notas_faltantes_no_rompen_el_buscador(catalogo):
    perfil = Perfil(intereses=["programar"], notas={})
    assert len(Buscador(catalogo).buscar(perfil)) == 3


def test_resultado_no_depende_del_orden_del_csv(catalogo, analista, filas_perfiles):
    invertido = CatalogoEnMemoria(dict(reversed(list(catalogo.snapshot().items()))))
    for fila in filas_perfiles:
        perfil = analista.analizar(adaptar_perfil_csv(fila))
        normal = [c.carrera_id for c in Buscador(catalogo).buscar(perfil)]
        al_reves = [c.carrera_id for c in Buscador(invertido).buscar(perfil)]
        assert normal == al_reves, fila["id"]


def test_intereses_desconocidos_se_reportan_como_no_evaluados(analista, catalogo, filas_perfiles):
    p10 = analista.analizar(adaptar_perfil_csv(filas_perfiles[9]))
    carreras = Buscador(catalogo).buscar(p10)
    assert all(any("No evaluado" in e and "intereses" in e for e in c.evidencias) for c in carreras)


def test_perfil_sin_intereses_marca_exploracion(catalogo):
    carreras = Buscador(catalogo).buscar(Perfil(intereses=[], fortalezas=[]))
    assert len(carreras) == 3
    assert all(any("Alternativa para explorar" in e for e in c.evidencias) for c in carreras)


# --- Decisiones del equipo: empates, exploración y pregunta opcional ------------

def _resultado(analista, catalogo, filas_perfiles, indice):
    perfil = analista.analizar(adaptar_perfil_csv(filas_perfiles[indice]))
    return Buscador(catalogo).buscar_con_pregunta(perfil)


def test_p02_en_empate_prioriza_la_preferencia_explicita(analista, catalogo, filas_perfiles):
    r = _resultado(analista, catalogo, filas_perfiles, 1)
    ids = [c.carrera_id for c in r["carreras"]]
    assert ids[:2] == ["C12", "C34"]  # prefiere "universidad": Enfermería antes que Enfermería Técnica


def test_p09_muestra_ambas_como_igual_de_compatibles_y_pregunta_tipo(analista, catalogo, filas_perfiles):
    r = _resultado(analista, catalogo, filas_perfiles, 8)
    primeras = {c.carrera_id: c for c in r["carreras"][:2]}
    assert set(primeras) == {"C17", "C37"}
    assert any("Igual de compatible que: Contabilidad (técnica) (C37)" in e for e in primeras["C17"].evidencias)
    assert any("Igual de compatible que: Contabilidad (C17)" in e for e in primeras["C37"].evidencias)
    p = r["pregunta"]
    assert p["motivo"] == "empate" and p["criterio"] == "tipo" and p["obligatoria"] is False
    assert [o["valor"] for o in p["opciones"]][-1] == "Todavía no lo sé"
    assert {o["valor"] for o in p["opciones"]} == {"Programa técnico", "Carrera universitaria", "Todavía no lo sé"}
    assert set(p["datos"]) == {"C17", "C37"}
    assert p["datos"]["C37"]["duracion_anios"] == catalogo.obtener(["C37"])["C37"]["duracion_anios"]


def test_p04_dos_afines_y_una_alternativa_para_explorar(analista, catalogo, filas_perfiles):
    r = _resultado(analista, catalogo, filas_perfiles, 3)
    c1, c2, c3 = r["carreras"]
    assert {c1.carrera_id, c2.carrera_id} == {"C40", "C20"}
    assert not any("Alternativa para explorar" in e for e in c1.evidencias + c2.evidencias)
    assert any("Alternativa para explorar: no coincide" in e for e in c3.evidencias)
    assert not any("Intereses en común" in e for e in c3.evidencias)  # no se inventa afinidad
    p = r["pregunta"]
    assert p["motivo"] == "pocas_afines" and p["criterio"] == "carrera" and p["obligatoria"] is False
    assert c3.carrera_id in p["candidatas"] and len(p["candidatas"]) > 1
    assert p["opciones"][-1] == {"valor": "Todavía no lo sé", "carreras": []}


def test_p10_empate_con_mas_candidatas_que_lugares(analista, catalogo, filas_perfiles):
    r = _resultado(analista, catalogo, filas_perfiles, 9)
    p = r["pregunta"]
    assert p["motivo"] == "empate" and len(p["candidatas"]) > 2
    elegidas = {c.carrera_id for c in r["carreras"]}
    assert elegidas & set(p["candidatas"]) and set(p["candidatas"]) - elegidas


def test_pregunta_no_es_requisito_para_obtener_resultados(analista, catalogo, filas_perfiles):
    buscador = Buscador(catalogo)
    for fila in filas_perfiles:
        perfil = analista.analizar(adaptar_perfil_csv(fila))
        r = buscador.buscar_con_pregunta(perfil)
        assert len(r["carreras"]) == 3
        assert [c.carrera_id for c in r["carreras"]] == [c.carrera_id for c in buscador.buscar(perfil)]
        if r["pregunta"]:
            assert r["pregunta"]["obligatoria"] is False


# --- Recomendaciones aplicadas (ver docs/cambios-buscador-rol-a.md) -------------

def test_p09_empatadas_comparten_nivel(analista, catalogo, filas_perfiles):
    r = _resultado(analista, catalogo, filas_perfiles, 8)
    assert r["niveles"]["C17"] == r["niveles"]["C37"] == 1
    assert [c.ranking for c in r["carreras"]] == [1, 2, 3]


def test_resultado_incluye_cobertura_y_avisos(analista, catalogo, filas_perfiles):
    buscador = Buscador(catalogo)
    for fila in filas_perfiles:
        r = buscador.buscar_con_pregunta(analista.analizar(adaptar_perfil_csv(fila)))
        ids = [c.carrera_id for c in r["carreras"]]
        assert set(r["cobertura"]) == set(r["niveles"]) == set(ids)
        assert all(0 < v <= 1 for v in r["cobertura"].values())
        for c in r["carreras"]:
            assert any(e.startswith("Cobertura de datos:") for e in c.evidencias)
        assert r["informacion_parcial"] == (min(r["cobertura"].values()) < 0.70)
        assert r["informacion_parcial"] == any("información parcial" in a for a in r["avisos"])


def test_perfil_solo_con_intereses_es_informacion_parcial(catalogo):
    r = Buscador(catalogo).buscar_con_pregunta(Perfil(intereses=["programar"]))
    assert r["informacion_parcial"] is True
    assert {"notas", "presupuesto"} <= set(r["datos_faltantes"])


def test_preferencia_cerca_de_casa_avisa_que_no_se_evaluo(catalogo):
    r = Buscador(catalogo).buscar_con_pregunta(Perfil(intereses=["programar"], preferencia="estudiar cerca de casa"))
    assert any("estudiar cerca de casa" in a and "ubicación" in a for a in r["avisos"])
