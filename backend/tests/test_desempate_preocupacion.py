"""La preocupación declarada (c4) solo desempata: no cambia puntajes ni pesos (datos sintéticos)."""
import pandas as pd
import pytest

from app.motor_afinidad import cruzar, ordenar, seleccionar


def catalogo(afines=("programar", "programar", "programar")):
    filas = [
        {"id": "A", "tipo": "Carrera universitaria", "area": "Tecnología", "intereses_afines": afines[0],
         "cursos_relacionados": "Matemática", "duracion_anios": 5, "pension_mensual_min_soles_ref": 800,
         "pension_mensual_max_soles_ref": 2000, "opcion_publica_o_gratuita": False},
        {"id": "B", "tipo": "Carrera universitaria", "area": "Tecnología", "intereses_afines": afines[1],
         "cursos_relacionados": "Matemática", "duracion_anios": 4, "pension_mensual_min_soles_ref": 100,
         "pension_mensual_max_soles_ref": 2000, "opcion_publica_o_gratuita": False},
        {"id": "C", "tipo": "Carrera universitaria", "area": "Tecnología", "intereses_afines": afines[2],
         "cursos_relacionados": "Matemática", "duracion_anios": 3, "pension_mensual_min_soles_ref": 400,
         "pension_mensual_max_soles_ref": 2000, "opcion_publica_o_gratuita": False},
    ]
    return pd.DataFrame(filas).set_index("id")


def orden(preocupacion, **extra):
    perfil = {"intereses": ["programar"], "preocupacion": preocupacion, **extra}
    return list(ordenar(cruzar(catalogo(), perfil)).index)


def test_costo_pone_primero_la_de_menor_pension():
    assert orden("Que sea muy caro") == ["B", "C", "A"]


def test_duracion_pone_primero_la_de_menos_anios():
    assert orden("Que dure demasiado") == ["C", "B", "A"]


@pytest.mark.parametrize("texto", [None, "", "Lo que piensen en casa", "No encontrar trabajo",
                                   "Tener que mudarme de ciudad", "Mis notas", "No saber qué elegir"])
def test_otras_preocupaciones_no_alteran_el_orden_base(texto):
    assert orden(texto) == orden(None)


@pytest.mark.parametrize("texto", ["Que sea muy caro", "Que dure demasiado"])
def test_no_cambia_ningun_puntaje_ni_cobertura(texto):
    base = cruzar(catalogo(), {"intereses": ["programar"]})
    con = cruzar(catalogo(), {"intereses": ["programar"], "preocupacion": texto})
    columnas = ["puntaje_total", "cobertura", "afinidad_intereses", "puntaje_asequibilidad"]
    pd.testing.assert_frame_equal(base[columnas], con[columnas])


def test_no_pesa_mas_que_un_puntaje_distinto():
    # B es la más barata pero tiene menos afinidad: el puntaje manda, la preocupación solo desempata.
    cat = catalogo(afines=("programar; datos", "programar", "programar; datos"))
    perfil = {"intereses": ["programar", "datos"], "preocupacion": "Que sea muy caro"}
    assert list(ordenar(cruzar(cat, perfil)).index)[0] == "C"  # empata con A en puntaje y es más barata


def test_la_preferencia_explicita_sigue_primero():
    cat = catalogo()
    cat.loc["A", "tipo"] = "Programa técnico"
    perfil = {"intereses": ["programar"], "preferencia": "programa técnico", "preocupacion": "Que sea muy caro"}
    assert list(ordenar(cruzar(cat, perfil)).index)[0] == "A"


def test_alternativas_para_explorar_conservan_su_orden():
    cat = catalogo(afines=("salud", "salud", "salud"))  # ninguna afín a "programar": solo explorar
    base = list(ordenar(cruzar(cat, {"intereses": ["programar"]})).index)
    con = list(ordenar(cruzar(cat, {"intereses": ["programar"], "preocupacion": "Que sea muy caro"})).index)
    assert con == base


def test_el_empate_ya_no_es_absoluto_si_la_preocupacion_lo_resuelve():
    x = ordenar(cruzar(catalogo(), {"intereses": ["programar"], "preocupacion": "Que sea muy caro"}))
    assert x["grupo_empate"].isna().all()
    assert seleccionar(cruzar(catalogo(), {"intereses": ["programar"], "preocupacion": "Que sea muy caro"}))[1].index[0] == "B"
