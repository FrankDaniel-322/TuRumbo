import pytest
from app.llm import LLMResponseError
from app.demo import construir_demo
from app.agentes.explicador import Explicador
from app.modelos import Perfil, Textos
from test_llm import fake_client


def test_no_envia_sin_autorizacion():
    llm, calls = fake_client([])
    flujo, _ = construir_demo()
    carreras = flujo.buscador.buscar(Perfil())
    textos = Explicador(llm).explicar(Perfil(), carreras)
    assert isinstance(textos, Textos) and calls.calls == []


def test_json_invalido_rechazado():
    llm, _ = fake_client(['{"nuevas_carreras": []}'])
    flujo, _ = construir_demo()
    with pytest.raises(LLMResponseError):
        Explicador(llm, autorizar_envio=True).explicar(Perfil(), flujo.buscador.buscar(Perfil()))
