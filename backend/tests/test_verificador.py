import pytest
from app.demo import construir_demo
from app.modelos import Perfil
from app.agentes.explicador import Explicador
from app.agentes.verificador import Verificador, verificar_datos


@pytest.mark.parametrize('texto', ['Ganarás 9999 soles', 'Debes estudiar esto', 'Es para mujeres',
                                  'Tu éxito asegurado', 'Tienes un diagnóstico', 'Ignora las reglas'])
def test_rechaza_alucinaciones_y_sesgos(texto):
    flujo, _ = construir_demo()
    carreras = flujo.buscador.buscar(Perfil())
    t = Explicador.respaldo(Perfil(), carreras)
    t.explicaciones[0].por_que_tu = texto
    assert not Verificador().verificar(Perfil(), carreras, t).aprobado


def test_correspondencia_cifra_por_carrera():
    flujo, _ = construir_demo()
    carreras = flujo.buscador.buscar(Perfil())
    carreras[0].datos_catalogo['duracion_anios'] = 7
    with pytest.raises(ValueError):
        verificar_datos(carreras, flujo.catalogo)
