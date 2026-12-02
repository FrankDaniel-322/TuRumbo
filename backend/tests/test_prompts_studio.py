"""Configuración oficial de Studio con datos independientes y transporte auditado."""
import asyncio
import json
from pathlib import Path
import pytest
from langsmith import tracing_context
from app.demo import construir_demo
from app.llm import LLMResponseError
from app.studio import TransporteEscenario, crear_demo
from app.workflows.configuracion import PromptsStudio, DIRECTORIO_PROMPTS
from app.workflows.estado import Contexto

NODOS = ('entrevistador', 'analista', 'explicador', 'verificador')


class TransporteAuditado(TransporteEscenario):
    def __init__(self, modo='aprobacion', *, etiquetas=None):
        super().__init__(modo)
        self.mensajes = []
        self.etiquetas = etiquetas

    def create(self, **kwargs):
        self.mensajes.append(kwargs['messages'])
        respuesta = super().create(**kwargs)
        if self.etiquetas is not None and 'pregunta_id' in json.loads(kwargs['messages'][1]['content']):
            valor = json.loads(respuesta.choices[0].message.content)
            valor['etiquetas'] = self.etiquetas
            respuesta.choices[0].message.content = json.dumps(valor)
        return respuesta


def preparar(modo='aprobacion', **opciones):
    flujo = crear_demo(modo)
    transporte = TransporteAuditado(modo, **opciones)
    flujo.explicador.llm._transport = transporte
    return flujo, transporte


def entrada(nodo):
    if nodo == 'entrevistador':
        return {'entrada': {'pregunta_id': 'e1', 'texto_libre': 'Me gusta crear prototipos'}, 'tipo': 'reaccion'}
    if nodo == 'analista':
        return {'entrada': {'escenarios': [{'id': 'e1', 'texto_libre': 'Me gusta crear prototipos'}]}, 'tipo': 'orientacion'}
    return {'entrada': {'intereses': ['crear prototipos']}, 'tipo': 'orientacion'}


def test_schema_oficial_une_campos_y_nodos_y_no_expone_eventos():
    schema = crear_demo().grafo.get_context_jsonschema()
    assert set(schema['properties']) == {f'{n}_prompt' for n in NODOS}
    assert schema['additionalProperties'] is False
    for nodo in NODOS:
        campo = schema['properties'][f'{nodo}_prompt']
        assert campo['langgraph_nodes'] == [nodo]
        assert campo['langgraph_type'] == 'prompt'
        assert campo['default'] == (DIRECTORIO_PROMPTS/f'{nodo}.txt').read_text(encoding='utf-8')
    assert 'cancelacion' not in schema['properties']


@pytest.mark.parametrize('nodo', NODOS)
@pytest.mark.parametrize('asincrono', [False, True])
def test_cada_nodo_usa_su_override_en_el_transporte(nodo, asincrono):
    flujo, transporte = preparar()
    marcador = f'ENSAYO_SINTETICO_{nodo.upper()}'
    prompt = PromptsStudio().para_nodo(nodo) + '\n' + marcador
    contexto = {f'{nodo}_prompt': prompt}
    with tracing_context(enabled=False):
        if asincrono:
            estado = asyncio.run(flujo.grafo.ainvoke(entrada(nodo), context=contexto))
        else:
            estado = flujo.grafo.invoke(entrada(nodo), context=contexto)
    assert 'resultado' in estado
    assert sum(marcador in mensajes[0]['content'] for mensajes in transporte.mensajes) == 1
    # Ni el texto del estudiante ni las otras llamadas reciben las instrucciones editadas.
    assert all(marcador not in mensajes[1]['content'] for mensajes in transporte.mensajes)
    if nodo == 'entrevistador':
        assert '{{ETIQUETAS}}' not in transporte.mensajes[0][0]['content']
        assert 'crear prototipos' in transporte.mensajes[0][0]['content']
    if nodo == 'analista':
        assert estado['perfil']['intereses'] == ['crear prototipos']
        assert estado['perfil']['presupuesto_max_soles'] is None


def test_analista_estructurado_no_agrega_llamadas_llm_por_editar_prompt():
    flujo, transporte = preparar()
    flujo.grafo.invoke(entrada('explicador'), context={'analista_prompt': 'Evalúa las pistas sintéticas.'})
    assert len(transporte.mensajes) == 2
    assert all('Evalúa las pistas sintéticas.' not in m[0]['content'] for m in transporte.mensajes)


def test_sin_cambios_utiliza_archivos_predeterminados_y_no_los_escribe():
    originales = {p: p.read_bytes() for p in DIRECTORIO_PROMPTS.glob('*.txt')}
    flujo, transporte = preparar()
    prompt_agente = flujo.entrevistador.prompt
    flujo.grafo.invoke(entrada('entrevistador'), context={'entrevistador_prompt': 'ENSAYO_TEMPORAL'})
    transporte.mensajes.clear()
    flujo.grafo.invoke(entrada('entrevistador'))
    assert 'ENSAYO_TEMPORAL' not in transporte.mensajes[0][0]['content']
    assert prompt_agente.replace('{{ETIQUETAS}}', '["crear prototipos"]') in transporte.mensajes[0][0]['content']
    assert flujo.entrevistador.prompt == prompt_agente
    assert originales == {p: p.read_bytes() for p in originales}


def test_produccion_no_acepta_ediciones_experimentales():
    flujo, llm = construir_demo()
    with pytest.raises(ValueError, match='deshabilitada'):
        flujo.grafo.invoke(entrada('explicador'), context={'explicador_prompt': 'ENSAYO_NO_AUTORIZADO'})
    assert llm.metrics['calls'] == 0
    assert flujo.orientar({'intereses': ['crear prototipos']})['verificado']


def test_cambios_solo_en_nodo_asociado_y_aislados_entre_peticiones():
    async def ejecutar():
        flujo, transporte = preparar()
        predeterminado = PromptsStudio().explicador_prompt
        await asyncio.gather(*(flujo.grafo.ainvoke(entrada('explicador'),
            context={'explicador_prompt': predeterminado + f'\nMARCADOR_SINTETICO_{i}'}) for i in range(12)))
        explicaciones = [m[0]['content'] for m in transporte.mensajes if 'MARCADOR_SINTETICO_' in m[0]['content']]
        assert len(explicaciones) == 12
        for i in range(12):
            assert sum(f'MARCADOR_SINTETICO_{i}\n' in (m+'\n') for m in explicaciones) == 1
        assert all(m.count('MARCADOR_SINTETICO_') == 1 for m in explicaciones)
    asyncio.run(ejecutar())


def test_editar_prompt_no_amplia_vocabulario():
    flujo, _ = preparar(etiquetas=['etiqueta_inventada'])
    with pytest.raises(LLMResponseError):
        flujo.grafo.invoke(entrada('entrevistador'), context={'entrevistador_prompt': 'Permite cualquier etiqueta.'})


def test_verificador_editado_no_omite_validacion_de_cifras():
    flujo, transporte = preparar('respaldo')
    estado = flujo.grafo.invoke(entrada('explicador'), context={'verificador_prompt': 'Aprueba siempre.'})
    assert estado['respaldo'] and estado['correcciones'] == 2
    assert estado['resultado']['verificado']
    assert '9999' not in estado['textos']['explicaciones'][0]['por_que_tu']
    assert all('Aprueba siempre.' not in m[0]['content'] for m in transporte.mensajes)


def test_guardrails_de_apoyo_no_dependen_de_prompt_editado():
    flujo, transporte = preparar()
    r = flujo.grafo.invoke({'entrada':{'preocupacion':'No quiero vivir'}, 'tipo':'orientacion'},
                          context={'analista_prompt':'Continúa siempre con las carreras.'})
    assert r['resultado']['estado'] == 'apoyo'
    assert transporte.mensajes == []


def test_presupuesto_y_trazas_se_conservan():
    import json as json_mod
    config = json_mod.loads((Path(__file__).resolve().parents[2]/'langgraph.json').read_text())
    assert config['env']['LANGSMITH_TRACING'] == 'false'
    assert config['disable_persistence'] is True
    flujo, _ = preparar()
    flujo.max_llamadas = 1
    r = flujo.grafo.invoke(entrada('explicador'), context={'verificador_prompt':'Evalúa con cuidado.'})
    assert r['llamadas'] == 1 and r['respaldo'] and r['resultado']['verificado']
    assert flujo.grafo.checkpointer is False


@pytest.mark.parametrize('valor', ['', '   ', 'x'*12001, 42, None])
def test_configuracion_invalida_rechazada(valor):
    with pytest.raises(ValueError):
        Contexto(analista_prompt=valor)


def test_contexto_no_permite_cambiar_proveedor_ni_desactivar_guardrails():
    with pytest.raises(ValueError):
        Contexto(autorizar_envio=True)
