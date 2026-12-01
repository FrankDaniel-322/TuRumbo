import asyncio
import time
import pytest
from app.demo import construir_demo
from app.studio import crear_demo
from app.orquestador import ErrorOrientacion


def test_construccion_y_diagrama_sin_checkpoints():
    flujo, _ = construir_demo()
    assert flujo.grafo.checkpointer is False
    nombres = set(flujo.grafo.get_graph().nodes)
    assert {'validacion','guardrails','enrutamiento','entrevistador','analista','buscador',
            'explicador','verificador','correccion','respaldo','resultado','apoyo'} <= nombres
    assert 'correccion' in flujo.grafo.get_graph().draw_mermaid()


@pytest.mark.parametrize('modo,correcciones,respaldo,llamadas', [
    ('aprobacion',0,False,2), ('correccion',1,False,3), ('respaldo',2,True,3)])
def test_rutas_reales_del_grafo(modo, correcciones, respaldo, llamadas):
    flujo = crear_demo(modo)
    s = flujo.grafo.invoke({'entrada':{'intereses':['crear prototipos']},'tipo':'orientacion'})
    assert s['resultado']['verificado'] and s['correcciones'] == correcciones
    assert s['respaldo'] is respaldo and s['llamadas'] == llamadas
    assert s['nodos'].count('correccion') == correcciones
    assert s['nodos'][-1] == 'resultado'


def test_entrevistador_independiente_no_busca():
    flujo = crear_demo()
    flujo.buscador.buscar = lambda p: pytest.fail('No debe buscar')
    r = flujo.reaccionar('e1','Me interesa crear prototipos')
    assert r['etiquetas'] == ['crear prototipos']


def test_apoyo_interrumpe_reaccion():
    flujo = crear_demo()
    r = flujo.reaccionar('e1', 'No puedo más')
    assert r['estado'] == 'apoyo' and r['llamadas'] == 0


def test_estado_no_reutilizado_ni_controlado_por_entrada():
    flujo = crear_demo('correccion')
    s = flujo.grafo.invoke({'entrada':{'intereses':['crear prototipos']}, 'tipo':'orientacion',
                           'correcciones':999,'llamadas':999})
    assert s['correcciones'] == 1
    siguiente = flujo.grafo.invoke({'entrada':{}, 'tipo':'orientacion'})
    assert siguiente['perfil']['intereses'] == []
    assert siguiente['correcciones'] == 1
    assert siguiente['nodos'][0] == 'validacion'


def test_estado_aislado_concurrente():
    async def ejecutar():
        flujo = crear_demo()
        resultados = await asyncio.gather(*(flujo.aorientar(
            {'intereses':['crear prototipos']} if i % 2 else {}) for i in range(30)))
        for i,r in enumerate(resultados):
            assert r['perfil']['intereses'] == (['crear prototipos'] if i % 2 else [])
            assert r['llamadas'] == 2 and r['correcciones'] == 0
    asyncio.run(ejecutar())


def test_presupuesto_temporal_antes_de_generar():
    flujo = crear_demo()
    buscar = flujo.buscador.buscar
    def lento(perfil):
        time.sleep(0.01)
        return buscar(perfil)
    flujo.buscador.buscar = lento
    flujo.segundos = 0.001
    r = flujo.orientar({})
    assert r['respaldo'] and r['llamadas'] == 0


def test_cancelacion_async_no_inicia_nodos_posteriores():
    async def ejecutar():
        flujo = crear_demo()
        buscar = flujo.buscador.buscar
        def lento(perfil):
            time.sleep(0.05)
            return buscar(perfil)
        flujo.buscador.buscar = lento
        tarea = asyncio.create_task(flujo.aorientar({}))
        await asyncio.sleep(0.02)
        tarea.cancel()
        with pytest.raises(asyncio.CancelledError):
            await tarea
        await asyncio.sleep(0.08)
        assert flujo.explicador.llm.metrics['calls'] == 0
    asyncio.run(ejecutar())


def test_timeout_async_controlado():
    async def ejecutar():
        flujo = crear_demo()
        flujo.segundos = 0.001
        buscar = flujo.buscador.buscar
        def lento(p):
            time.sleep(0.2)
            return buscar(p)
        flujo.buscador.buscar = lento
        with pytest.raises(ErrorOrientacion):
            await flujo.aorientar({})
    asyncio.run(ejecutar())


def test_guardrails_no_permiten_datos_de_contacto():
    flujo = crear_demo()
    with pytest.raises(ValueError):
        flujo.orientar({'grado':'persona@ejemplo.invalid'})


def test_areaccionar_y_concurrencia_asincrona_real():
    import json
    from types import SimpleNamespace
    from app.llm import LLMClient, LLMConfig
    from app.demo import construir_demo, CATALOGO_DEMO
    from app.agentes.entrevistador import Entrevistador

    class AsyncCompletions:
        async def create(self, **kwargs):
            await asyncio.sleep(0.04)
            system = kwargs['messages'][0]['content']
            user = json.loads(kwargs['messages'][1]['content'])
            if 'pregunta_id' in user:
                val = {'frase': 'Crear prototipos aporta ideas prácticas.', 'etiquetas': ['crear prototipos'], 'alerta_bienestar': False}
            elif 'explicaciones' in system:
                val = {'explicaciones': [{'carrera_id': 'DEMO-A', 'por_que_tu': 'Tu interés por crear prototipos conecta con esta ruta.', 'siguiente_paso': 'Revisa el plan de estudios.'}],
                       'respuesta_preocupacion': 'Explora con calma.', 'familia': 'Esta herramienta orienta y no decide.'}
            else:
                val = {'aprobado': True, 'errores': [], 'correcciones': [], 'severidad': 'ninguna'}
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(val)))], usage=None)

    async def ejecutar():
        async_transport = SimpleNamespace(chat=SimpleNamespace(completions=AsyncCompletions()))
        llm = LLMClient(LLMConfig('simulado', 'sin-clave'), transport=SimpleNamespace(), async_transport=async_transport)
        flujo, _ = construir_demo(llm)
        flujo.entrevistador = Entrevistador(llm, {'crear prototipos'})

        reac = await flujo.areaccionar('e1', 'Me gusta crear prototipos')
        assert reac['etiquetas'] == ['crear prototipos']
        apoyo = await flujo.areaccionar('e1', 'No vale la pena vivir')
        assert apoyo['estado'] == 'apoyo'

        inicio = time.perf_counter()
        resultados = await asyncio.gather(*(flujo.aorientar({'intereses': ['crear prototipos']}) for _ in range(12)))
        duracion = time.perf_counter() - inicio
        assert len(resultados) == 12 and all(r['verificado'] for r in resultados)
        # 12 flujos x 2 llamadas x 0.04s en serie tomarían ~0.96s; en paralelo deben ser muy inferiores.
        assert duracion < 0.6

    asyncio.run(ejecutar())
