"""Pruebas del motor con datos sintéticos (no requieren los CSV de Manantial)."""
import math

import pandas as pd
import pytest

from app.catalogo_manantial import MESES_POR_ANIO, convertir_carrera
from app.motor_afinidad import UMBRAL_DIVERSIDAD, ajuste_preferencia, cruzar, top3


def catalogo_sintetico():
    filas = [
        {"id": "U1", "tipo": "Carrera universitaria", "area": "Tecnología", "intereses_afines": "programar; datos",
         "cursos_relacionados": "Matemática", "pension_mensual_min_soles_ref": 0,
         "pension_mensual_max_soles_ref": 900, "opcion_publica_o_gratuita": True},
        {"id": "T1", "tipo": "Programa técnico", "area": "Salud", "intereses_afines": "salud; ayudar a personas",
         "cursos_relacionados": "Ciencia y Tecnología", "pension_mensual_min_soles_ref": 0,
         "pension_mensual_max_soles_ref": 700, "opcion_publica_o_gratuita": True},
    ]
    return pd.DataFrame(filas).set_index("id")


# --- 1. Dato desconocido vs afinidad cero real ---------------------------------

def test_intereses_desconocidos_no_se_evaluan():
    x = cruzar(catalogo_sintetico(), {"intereses": ["videojuegos"], "fortalezas": []})
    assert x["afinidad_intereses"].isna().all()
    assert all("intereses" in n and "fortalezas" in n for n in x["no_evaluados"])


def test_intereses_vacios_no_se_evaluan():
    x = cruzar(catalogo_sintetico(), {"intereses": [], "fortalezas": []})
    assert x["afinidad_intereses"].isna().all() and x["afinidad_fortalezas"].isna().all()


def test_cero_real_cuando_hay_intereses_sin_coincidencia():
    x = cruzar(catalogo_sintetico(), {"intereses": ["programar"]})
    assert x.loc["U1", "afinidad_intereses"] == 0.5
    assert x.loc["T1", "afinidad_intereses"] == 0.0
    assert "intereses" not in x.loc["T1", "no_evaluados"]


def test_fortaleza_sin_equivalencia_no_se_evalua():
    x = cruzar(catalogo_sintetico(), {"intereses": ["programar"], "fortalezas": ["constancia"]})
    assert x["afinidad_fortalezas"].isna().all()


def test_sin_informacion_suficiente_todo_es_exploratorio():
    sel = top3(cruzar(catalogo_sintetico(), {"intereses": [], "fortalezas": [], "notas": {"Matemática": "AD"}}))
    assert sel["opcion_para_explorar"].all()


# --- 2. Diversidad técnica/universitaria ---------------------------------------

def tabla(*filas):
    columnas = ["id", "tipo", "puntaje_total", "puntaje_asequibilidad",
                "afinidad_intereses", "afinidad_fortalezas", "afinidad_academica"]
    return pd.DataFrame(filas, columns=columnas).set_index("id")


U = "Carrera universitaria"
T = "Programa técnico"


def test_diversidad_reemplaza_si_esta_cerca_y_tiene_afinidad():
    x = tabla(("U1", U, 0.90, 1.0, 0.5, 0, 0.5), ("U2", U, 0.85, 1.0, 0.5, 0, 0.5),
              ("U3", U, 0.80, 1.0, 0.5, 0, 0.5), ("T1", T, 0.80 - UMBRAL_DIVERSIDAD, 1.0, 0.5, 0, 0.5))
    assert list(top3(x).index) == ["U1", "U2", "T1"]


def test_diversidad_no_reemplaza_si_la_diferencia_supera_el_umbral():
    x = tabla(("U1", U, 0.90, 1.0, 0.5, 0, 0.5), ("U2", U, 0.85, 1.0, 0.5, 0, 0.5),
              ("U3", U, 0.80, 1.0, 0.5, 0, 0.5), ("T1", T, 0.65, 1.0, 0.5, 0, 0.5))
    assert list(top3(x).index) == ["U1", "U2", "U3"]


def test_diversidad_no_reemplaza_sin_afinidad_real():
    x = tabla(("U1", U, 0.90, 1.0, 0.5, 0, 0.5), ("U2", U, 0.85, 1.0, 0.5, 0, 0.5),
              ("U3", U, 0.80, 1.0, 0.5, 0, 0.5), ("T1", T, 0.79, 1.0, 0.0, 0.0, 1.0))
    assert "T1" not in top3(x).index


def test_diversidad_no_empeora_la_compatibilidad_economica():
    x = tabla(("U1", U, 0.90, 1.0, 0.5, 0, 0.5), ("U2", U, 0.85, 1.0, 0.5, 0, 0.5),
              ("U3", U, 0.80, 0.7, 0.5, 0, 0.5), ("T1", T, 0.78, 0.0, 0.5, 0, 0.5))
    assert "T1" not in top3(x).index


# --- 3. Empates ----------------------------------------------------------------

def test_empate_no_depende_del_orden_de_entrada():
    x = tabla(("A", U, 0.80, 0.7, 1.0, 0, 1.0), ("B", T, 0.80, 0.7, 1.0, 0, 1.0),
              ("C", U, 0.80, 0.7, 1.0, 0, 1.0), ("D", T, 0.80, 0.7, 1.0, 0, 1.0))
    assert list(top3(x).index) == list(top3(x.iloc[::-1]).index)


def test_empate_usa_criterios_con_datos():
    x = tabla(("A", U, 0.80, 0.7, 1.0, 0, 0.75), ("B", T, 0.80, 0.7, 1.0, 0, 1.0))
    assert list(top3(x).index) == ["B", "A"]


def test_dato_faltante_no_penaliza_en_el_desempate():
    con_faltante = tabla(("A", U, 0.80, 0.7, 1.0, 0, math.nan), ("B", T, 0.80, 0.7, 1.0, 0, 0.25))
    ambos_faltantes = tabla(("A", U, 0.80, 0.7, 1.0, 0, math.nan), ("B", T, 0.80, 0.7, 1.0, 0, math.nan))
    assert list(top3(con_faltante).index) == list(top3(ambos_faltantes).index)


# --- 4. Variantes de preferencia -----------------------------------------------

@pytest.mark.parametrize("pref", ["Carrera técnica", "carrera tecnica", "programa técnico",
                                  "INSTITUTO", "carrera corta para trabajar pronto"])
def test_variantes_de_preferencia_tecnica(pref):
    assert ajuste_preferencia(pref, True, False, "Tecnología", set()) == 1.0
    assert ajuste_preferencia(pref, False, False, "Tecnología", set()) == 0.0


@pytest.mark.parametrize("pref, esperado", [
    ("universidad publica", 1.0), ("Universidad Nacional", 1.0), ("universidad", 1.0),
    ("opción pública o con beca", 1.0), ("algo creativo con salida laboral", 0.3),
])
def test_variantes_de_preferencia_universitaria(pref, esperado):
    assert ajuste_preferencia(pref, False, True, "Tecnología", set()) == esperado


@pytest.mark.parametrize("pref", ["estudiar cerca de casa", "todavía no sabe", "por otra parte no sé", None, ""])
def test_preferencia_no_reconocida_no_se_evalua(pref):
    assert ajuste_preferencia(pref, True, True, "Arte y diseño", set()) is None


# --- 5. Costos totales como estimaciones ---------------------------------------

def test_costos_totales_identificados_como_estimacion():
    _, datos = convertir_carrera({
        "id": "X1", "nombre": "Carrera ficticia", "tipo": "Programa técnico", "area": "Servicios",
        "duracion_anios": "3", "pension_mensual_min_soles_ref": "100", "pension_mensual_max_soles_ref": "200",
        "requisitos": "Secundaria completa", "cursos_relacionados": "Matemática",
        "intereses_afines": "cocinar", "salidas_laborales": "Cocina",
    })
    assert datos["costo_total_es_estimado"] is True
    assert datos["supuesto_meses_por_anio"] == MESES_POR_ANIO == 10
    assert datos["costo_total_min_est"] == 100 * 10 * 3
    assert "Estimación" in datos["nota_costo_total"]


def test_empate_prioriza_la_preferencia_explicita():
    x = tabla(("A", U, 0.80, 0.7, 1.0, 0, 1.0), ("B", T, 0.80, 0.7, 1.0, 0, 0.5)).assign(
        ajuste_preferencia=[0.3, 1.0])
    assert list(top3(x).index) == ["B", "A"]


def test_empate_absoluto_se_marca_y_el_parcial_no():
    from app.motor_afinidad import ordenar
    x = ordenar(tabla(("A", U, 0.80, 0.7, 1.0, 0, 1.0), ("B", T, 0.80, 0.7, 1.0, 0, 1.0),
                      ("C", U, 0.80, 0.7, 1.0, 0, 0.5)))
    assert pd.notna(x.loc["A", "grupo_empate"]) and x.loc["A", "grupo_empate"] == x.loc["B", "grupo_empate"]
    assert pd.isna(x.loc["C", "grupo_empate"])


def test_afines_van_antes_que_las_exploratorias_aunque_tengan_menos_puntaje():
    x = tabla(("AFIN", U, 0.24, 0.0, 0.5, 0, 0.5), ("E1", T, 0.27, 1.0, 0.0, 0.0, 1.0),
              ("E2", U, 0.26, 1.0, 0.0, 0.0, 1.0))
    sel = top3(x)
    assert list(sel.index) == ["AFIN", "E1", "E2"]
    assert list(sel["opcion_para_explorar"]) == [False, True, True]
