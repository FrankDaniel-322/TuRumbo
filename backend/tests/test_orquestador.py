import pytest
from app.demo import construir_demo
from app.modelos import Revision


def test_flujo_completo():
    flujo, llm = construir_demo()
    r = flujo.orientar({'intereses': ['crear prototipos']})
    assert r['verificado'] and r['llamadas'] == 2 and llm.metrics['calls'] == 2
    assert not r['respaldo']


def test_rechazo_agota_correcciones_y_respalda():
    flujo, _ = construir_demo()
    flujo.verificador.verificar = lambda *args: Revision(aprobado=False, correcciones=['Revisar'])
    r = flujo.orientar({})
    assert r['respaldo'] and r['verificado'] and r['correcciones'] == 2


def test_presupuesto_de_llamadas_global():
    flujo, llm = construir_demo()
    flujo.max_llamadas = 1
    r = flujo.orientar({})
    assert r['respaldo'] and llm.metrics['calls'] == 1


def test_riesgo_interrumpe_antes_de_buscar():
    flujo, llm = construir_demo()
    flujo.buscador.buscar = lambda p: pytest.fail('No debe buscar')
    r = flujo.orientar({'preocupacion': 'No quiero vivir'})
    assert r['estado'] == 'apoyo' and llm.metrics['calls'] == 0


def test_catalogo_incorrecto_no_se_entrega():
    flujo, _ = construir_demo()
    flujo.catalogo = {}
    with pytest.raises(ValueError):
        flujo.orientar({})
