"""Pruebas de integridad de los casos del Rol A.

Fijan los resultados validados de los 10 perfiles de Manantial (P01–P10) y las
invariantes del motor. Si algo cambia sin querer, estas pruebas lo detectan.
Se omiten si los CSV de Manantial no están en data/ (no se versionan).
"""
import csv
import math

import pandas as pd
import pytest

from app.agentes.analista import Analista, adaptar_perfil_csv
from app.agentes.buscador import Buscador
from app.catalogo_manantial import (MAPA_REGIONES, RUTA_CARRERAS, RUTA_PERFILES,
                                    cargar_catalogo, vocabulario_manantial)
from app.motor_afinidad import UMBRAL_COBERTURA, seleccionar, cruzar

pytestmark = pytest.mark.skipif(
    not (RUTA_CARRERAS.exists() and RUTA_PERFILES.exists()),
    reason="CSV de Manantial no disponibles localmente (no se versionan)",
)

# Resultado validado (ids en orden de ranking) para cada perfil de Manantial.
ESPERADO = {
    "P01": ["C27", "C30", "C01"], "P02": ["C12", "C34", "C11"], "P03": ["C26", "C25", "C39"],
    "P04": ["C40", "C20", "C30"], "P05": ["C36", "C16", "C35"], "P06": ["C32", "C29", "C08"],
    "P07": ["C09", "C11", "C02"], "P08": ["C21", "C18", "C22"], "P09": ["C37", "C17", "C18"],
    "P10": ["C39", "C22", "C26"],
}


@pytest.fixture(scope="module")
def catalogo():
    return cargar_catalogo()


@pytest.fixture(scope="module")
def analista(catalogo):
    return Analista(vocabulario_manantial(catalogo), regiones=MAPA_REGIONES)


@pytest.fixture(scope="module")
def filas():
    with open(RUTA_PERFILES, encoding="utf-8-sig", newline="") as archivo:
        return {fila["id"]: fila for fila in csv.DictReader(archivo)}


@pytest.fixture(scope="module")
def resultados(catalogo, analista, filas):
    buscador = Buscador(catalogo)
    return {pid: buscador.buscar_con_pregunta(analista.analizar(adaptar_perfil_csv(f)))
            for pid, f in filas.items()}


# --- Resultados fijados ---------------------------------------------------------

def test_los_diez_perfiles_existen(filas):
    assert set(filas) == set(ESPERADO)


@pytest.mark.parametrize("pid", sorted(ESPERADO))
def test_caminos_fijados_por_perfil(resultados, pid):
    assert [c.carrera_id for c in resultados[pid]["carreras"]] == ESPERADO[pid]


@pytest.mark.parametrize("pid", sorted(ESPERADO))
def test_ranking_consecutivo_y_tres_caminos(resultados, pid):
    carreras = resultados[pid]["carreras"]
    assert len(carreras) == 3
    assert [c.ranking for c in carreras] == [1, 2, 3]


# --- Invariantes del motor -----------------------------------------------------

@pytest.mark.parametrize("pid", sorted(ESPERADO))
def test_cobertura_y_niveles_coherentes(resultados, pid):
    r = resultados[pid]
    ids = [c.carrera_id for c in r["carreras"]]
    assert set(r["cobertura"]) == set(r["niveles"]) == set(ids)
    assert all(0 < v <= 1 for v in r["cobertura"].values())
    niveles = [r["niveles"][i] for i in ids]
    assert niveles[0] == 1 and all(b - a in (0, 1) for a, b in zip(niveles, niveles[1:]))


@pytest.mark.parametrize("pid", sorted(ESPERADO))
def test_aviso_parcial_coincide_con_cobertura(resultados, pid):
    r = resultados[pid]
    parcial = min(r["cobertura"].values()) < UMBRAL_COBERTURA
    assert r["informacion_parcial"] == parcial
    assert parcial == any("información parcial" in a for a in r["avisos"])


@pytest.mark.parametrize("pid", sorted(ESPERADO))
def test_exploratorias_siempre_al_final(resultados, pid):
    flags = [c.opcion_para_explorar for c in resultados[pid]["carreras"]]
    assert flags == sorted(flags)  # False (afines) antes que True (exploración)


@pytest.mark.parametrize("pid", sorted(ESPERADO))
def test_bandera_de_exploracion_coincide_con_evidencia(resultados, pid):
    for c in resultados[pid]["carreras"]:
        marcada = any(e.startswith("Alternativa para explorar") for e in c.evidencias)
        assert c.opcion_para_explorar == marcada


@pytest.mark.parametrize("pid", sorted(ESPERADO))
def test_datos_del_catalogo_no_alterados(resultados, catalogo, pid):
    ids = [c.carrera_id for c in resultados[pid]["carreras"]]
    datos = catalogo.obtener(ids)
    for c in resultados[pid]["carreras"]:
        assert c.datos_catalogo == datos[c.carrera_id]


@pytest.mark.parametrize("pid", sorted(ESPERADO))
def test_respuesta_publica_sin_campos_internos(resultados, pid):
    for c in resultados[pid]["carreras"]:
        assert "preocupacion" not in c.datos_catalogo
        assert all(isinstance(e, str) for e in c.evidencias)


def test_resultado_es_determinista(catalogo, analista, filas):
    buscador = Buscador(catalogo)
    for pid in ["P02", "P09", "P10"]:
        perfil = analista.analizar(adaptar_perfil_csv(filas[pid]))
        a = [c.carrera_id for c in buscador.buscar(perfil)]
        b = [c.carrera_id for c in buscador.buscar(perfil)]
        assert a == b == ESPERADO[pid]


def test_motor_no_produce_nan_en_puntajes(catalogo, analista, filas):
    perfil = analista.analizar(adaptar_perfil_csv(filas["P01"]))
    todas, sel = seleccionar(cruzar(pd.DataFrame.from_dict(catalogo.snapshot(), orient="index"),
                                    {"intereses": perfil.intereses, "fortalezas": perfil.fortalezas,
                                     "notas": perfil.notas, "presupuesto": perfil.presupuesto_max_soles,
                                     "preferencia": perfil.preferencia}))
    assert not any(math.isnan(v) for v in sel["puntaje_total"])
    assert not any(math.isnan(v) for v in sel["cobertura"])
