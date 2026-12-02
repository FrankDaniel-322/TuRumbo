import pytest
from app.agentes.analista import Analista, adaptar_perfil_csv
from app.vocabulario import Vocabulario


def test_normalizacion_sin_inferir_consumo_como_creacion():
    analista = Analista(Vocabulario({'crear prototipos'}, {'atención'}))
    p = analista.analizar({'intereses': [' CREAR  PROTOTIPOS ', 'crear prototipos', 'videojuegos'],
                           'fortalezas': ['ATENCION', 'talento desconocido']})
    assert p.intereses == ['crear prototipos']
    assert p.fortalezas == ['atención']
    assert 'videojuegos' in p.desconocidos
    assert p.presupuesto_max_soles is None


@pytest.mark.parametrize('entrada', [{}, {'presupuesto_rango': 'no-se'}, {'presupuesto_rango': '1500+'}])
def test_datos_faltantes(entrada):
    p = Analista(Vocabulario(set())).analizar(entrada)
    assert p.exploratorio and p.presupuesto_max_soles is None and not p.notas


def test_csv_independiente():
    r = adaptar_perfil_csv({'intereses': 'crear prototipos', 'nota_Curso ficticio': 'A',
                           'presupuesto_mensual_soles': '275'})
    p = Analista(Vocabulario({'crear prototipos'})).analizar(r)
    assert p.notas == {'Curso ficticio': 'A'} and p.presupuesto_max_soles == 275


def test_opciones_validas_y_no_confia_en_etiquetas_browser():
    a = Analista(Vocabulario({'crear prototipos'}), opciones={('e1','A'): ['crear prototipos']})
    assert a.analizar({'escenarios': [{'id': 'e1', 'opciones':['A']}]}).intereses
    assert not a.analizar({'escenarios': [{'id': 'e1', 'etiquetas_extra':['crear prototipos']}]}).intereses
    with pytest.raises(ValueError):
        a.analizar({'escenarios': [{'id': 'e1', 'opciones':['Z']}]})


def test_alias_aprobados_normalizados_sin_inferir_consumo():
    vocab = Vocabulario({'tecnología', 'programar', 'medios'}, alias_aprobados={'Computación': ['tecnología', 'programar']})
    p = Analista(vocab).analizar({'intereses': ['computacion', 'música', 'videos', 'varias cosas']})
    assert p.intereses == ['tecnología', 'programar']
    assert p.desconocidos == ['música', 'videos', 'varias cosas']
