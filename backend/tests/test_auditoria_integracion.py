"""Regresiones independientes de los hallazgos; no incluyen registros Manantial."""
import asyncio
import json
import pytest
from app.preocupaciones import categorizar_preocupacion
from app.modelos import Perfil, Carrera
from app.agentes.explicador import Explicador
from app.agentes.verificador import Verificador
from app.motor_afinidad import asequibilidad, ajuste_preferencia, cruzar, top3
from test_integracion_backend import construir_sintetico
from test_llm import fake_client
import pandas as pd


@pytest.mark.parametrize('texto,categoria', [
    (None,'no_indicada'), ('  ','no_indicada'),
    ('Me preocupa pagar los estudios','costo'),
    ('Mi familia espera otra decisión','familia'),
    ('No sé si aguantaré una carrera larga','duracion'),
    ('No quiero mudarme lejos de mi ciudad','ciudad'),
    ('Mis notas no me alcanzan','rendimiento'),
    ('Me inquieta encontrar trabajo','empleabilidad'),
    ('Todos decidieron menos yo','indecision'),
    ('Quiero una carrera','otra'), ('SINTETICO_RESERVADO no clasificado','otra')])
def test_categorias_cerradas_sin_reproducir_texto(texto,categoria):
    assert categorizar_preocupacion(texto)==categoria


def carrera_fortalezas(explorar=False):
    return Carrera(carrera_id='DEMO-F',ranking=1,puntaje=0.2,datos_catalogo={},
                   evidencias=['Fortalezas que encajan: explorar patrones'],opcion_para_explorar=explorar)


@pytest.mark.parametrize('asincrono',[False,True])
def test_no_sale_preocupacion_cruda_del_explicador(asincrono):
    p=Perfil(intereses=['crear prototipos'],preocupacion='SINTETICO_RESERVADO preocupa el costo')
    c=construir_sintetico().buscador.buscar(p)
    respuesta=Explicador.respaldo(p,c)
    llm, calls=fake_client([respuesta.model_dump_json()])
    explicador=Explicador(llm,autorizar_envio=True)
    if asincrono:
        # El transporte async también inspecciona el mismo payload minimizado.
        async def achat_json(system,user,**kwargs):
            return llm.chat_json(system,user,**kwargs)
        llm.achat_json=achat_json
        asyncio.run(explicador.aexplicar(p,c))
    else:
        explicador.explicar(p,c)
    payload=json.loads(calls.calls[0]['messages'][1]['content'])
    assert payload['categoria_preocupacion']=='costo'
    assert 'preocupacion' not in payload
    assert 'SINTETICO_RESERVADO' not in json.dumps(calls.calls)
    assert p.preocupacion=='SINTETICO_RESERVADO preocupa el costo'
    assert all('opcion_para_explorar' in x for x in payload['caminos'])


def test_respaldo_reconoce_fortalezas_sin_intereses():
    perfil=Perfil(fortalezas=['atención'],exploratorio=True)
    carrera=carrera_fortalezas()
    t=Explicador.respaldo(perfil,[carrera])
    razon=t.explicaciones[0].por_que_tu
    assert 'tus fortalezas' in razon and 'explorar patrones' in razon
    assert 'faltan evidencias' not in razon
    assert Verificador().verificar(perfil,[carrera],t).aprobado


def test_exploracion_no_afirma_afinidad_aunque_haya_evidencia():
    perfil=Perfil(fortalezas=['atención'])
    carrera=carrera_fortalezas(True)
    t=Explicador.respaldo(perfil,[carrera])
    assert 'faltan evidencias' in t.explicaciones[0].por_que_tu
    assert Verificador().verificar(perfil,[carrera],t).aprobado
    t.explicaciones[0].por_que_tu='Tienes afinidad y encaja contigo.'
    assert not Verificador().verificar(perfil,[carrera],t).aprobado


def test_no_niega_evidencias_de_fortalezas_que_aporto_buscador():
    perfil=Perfil(fortalezas=['atención'])
    carrera=carrera_fortalezas()
    t=Explicador.respaldo(perfil,[carrera])
    t.explicaciones[0].por_que_tu='Faltan evidencias de afinidad.'
    assert not Verificador().verificar(perfil,[carrera],t).aprobado


def test_preocupacion_no_cambia_el_ranking():
    f=construir_sintetico()
    a=f.buscador.buscar(Perfil(intereses=['crear prototipos'],preocupacion='costo'))
    b=f.buscador.buscar(Perfil(intereses=['crear prototipos'],preocupacion='familia'))
    assert a==b


def test_caso_independiente_vacio_desconocido_y_notas_parciales():
    f=construir_sintetico()
    assert f.analista.analizar({'intereses':['afición sintética desconocida']}).exploratorio
    tabla=cruzar(pd.DataFrame.from_dict(f.catalogo,orient='index'),{'notas':{'Curso de ensayo':'AD'}})
    assert all(tabla['afinidad_academica']==1)
    assert all(top3(tabla)['opcion_para_explorar'])
    # Correcciones de A integradas sin alterar su fórmula.
    assert tabla['afinidad_intereses'].isna().all()
    assert all('intereses' in x for x in tabla['no_evaluados'])


def test_umbral_economico_y_preferencia_normalizada_por_rol_a():
    assert asequibilidad(None,25,175)[1] is None
    assert asequibilidad(0,25,175)[1]==0
    assert asequibilidad(24,25,175)[1]==0
    assert asequibilidad(25,25,175)[1]==0.7
    assert ajuste_preferencia('carrera técnica',True,False,'Área de ensayo',{'crear prototipos'})==1.0


def test_campos_derivados_no_se_publican_en_contrato():
    from app.contrato_publico import orientacion_publica
    f=construir_sintetico()
    publico=orientacion_publica(f.orientar({'intereses':['crear prototipos']}))
    assert all(not any(k.startswith('costo_total') for k in c) for c in publico['caminos'])


def test_flujo_completo_fortalezas_sin_intereses_con_buscador_real():
    from app.contrato_publico import orientacion_publica
    from app.conocimiento import CatalogoEnMemoria
    from app.agentes.buscador import Buscador
    from app.agentes.analista import Analista
    from app.catalogo_manantial import vocabulario_manantial
    f=construir_sintetico()
    datos=f.catalogo
    for c in datos.values():
        c['intereses_afines']='orden'
    f.repositorio=CatalogoEnMemoria(datos)
    f.buscador=Buscador(f.repositorio)
    f.analista=Analista(vocabulario_manantial(f.repositorio))
    resultado=f.orientar({'fortalezas':['responsabilidad']})
    assert resultado['perfil']['exploratorio']
    caminos=orientacion_publica(resultado)['caminos']
    assert all(not c['opcion_para_explorar'] and 'tus fortalezas' in c['por_que_tu'] for c in caminos)


def test_diversidad_y_empates_caracterizados_para_coordinar_con_rol_a():
    # Puntajes fabricados, independientes: no reproducen ningún catálogo.
    tabla=pd.DataFrame([
        {'id':f'ENSAYO-{i}','tipo':'Carrera universitaria','puntaje_total':s,
         'afinidad_intereses':1.0,'afinidad_fortalezas':0.0}
        for i,s in enumerate([0.95,0.90,0.85])
    ]+[{'id':'ENSAYO-T','tipo':'Programa técnico','puntaje_total':0.05,
         'afinidad_intereses':0.0,'afinidad_fortalezas':0.01}]).set_index('id')
    tabla=tabla.assign(puntaje_asequibilidad=None,afinidad_academica=None,ajuste_preferencia=None)
    assert list(top3(tabla).index)==['ENSAYO-0','ENSAYO-1','ENSAYO-2']
    empate=tabla.iloc[:3].assign(puntaje_total=0.5)
    assert list(top3(empate).index)==list(top3(empate.iloc[::-1]).index)


@pytest.mark.parametrize('texto', ['costo','familia','duración','ciudad','rendimiento',
                                  'empleabilidad','indecisión','otra',''])
def test_respuestas_locales_de_categorias_siguen_siendo_seguras(texto):
    perfil=Perfil(preocupacion=texto)
    carreras=construir_sintetico().buscador.buscar(perfil)
    assert Verificador().verificar(perfil,carreras,Explicador.respaldo(perfil,carreras)).aprobado


@pytest.mark.parametrize('indice',range(8))
def test_ocho_ejemplos_publicos_coinciden_con_ejecucion_sintetica(indice):
    from pathlib import Path
    from app.contrato_publico import orientacion_publica, reaccion_publica, error_publico, ReaccionSolicitud
    from app.agentes.entrevistador import Entrevistador
    from app.integracion import InterpreteLocal
    from app.modelos import Solicitud
    ruta=Path(__file__).resolve().parents[2]/'docs/ejemplos-api.json'
    caso=json.loads(ruta.read_text(encoding='utf-8'))['casos'][indice]
    f=construir_sintetico()
    f.entrevistador=Entrevistador(InterpreteLocal(),{'crear prototipos'})
    solicitud=caso['solicitud']
    es_orientar=caso['endpoint']=='/api/orientar'
    if caso['http_status']==503:
        # Ejemplo del formato de error; no declara un servidor HTTP desplegado.
        obtenido=error_publico('ORIENTACION_NO_DISPONIBLE')
    elif caso['http_status']==422:
        with pytest.raises(ValueError):
            (Solicitud if es_orientar else ReaccionSolicitud).model_validate(solicitud)
        obtenido=error_publico('ENTRADA_INVALIDA')
    elif es_orientar:
        obtenido=orientacion_publica(f.orientar(solicitud))
    else:
        obtenido=reaccion_publica(f.reaccionar(**solicitud))
    assert obtenido==caso['respuesta']
