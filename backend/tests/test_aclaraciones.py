import copy
from concurrent.futures import ThreadPoolExecutor
import pytest
from app.aclaraciones import SesionAclaracion, limite_configurado
from app.agentes.buscador import Buscador
from app.conocimiento import CatalogoEnMemoria
from app.contrato_publico import orientacion_publica
from test_integracion_backend import construir_sintetico


def preparar():
    flujo = construir_sintetico()
    datos = flujo.catalogo
    datos['DEMO-2']['tipo'] = 'Carrera universitaria'
    for carrera in datos.values():
        carrera['intereses_afines'] = 'crear prototipos; explorar materiales'
        carrera['pension_mensual_min_soles_ref'] = 0
    flujo.repositorio = CatalogoEnMemoria(datos)
    flujo.buscador = Buscador(flujo.repositorio)
    resultado = flujo.orientar({})
    llamadas = []
    buscar = flujo.buscador.buscar
    def capturar(perfil):
        llamadas.append(perfil.model_copy(deep=True))
        return buscar(perfil)
    flujo.buscador.buscar = capturar
    return flujo, resultado, llamadas


def diagnostico(perfil, carreras):
    # Simula el contexto estructurado que A debe entregar; solo datos independientes.
    pendientes = []
    if not perfil.preferencia:
        pendientes.append({'campo':'preferencia','motivo':'empate',
                           'valores_autorizados':['programa técnico','universidad']})
    if not perfil.intereses:
        pendientes.append({'campo':'intereses','motivo':'informacion_insuficiente',
                           'valores_autorizados':['crear prototipos','explorar materiales']})
    if perfil.presupuesto_max_soles is None:
        pendientes.append({'campo':'presupuesto_max_soles','motivo':'informacion_insuficiente',
                           'valores_autorizados':[0,175]})
    return {'ambiguedades':pendientes}


def responder(sesion, indice=0):
    estado = sesion.estado_publico()
    return sesion.continuar({'pregunta_id':estado['pregunta_id'],
                            'opcion_id':estado['opciones_aclaracion'][indice]['id']})


def test_tres_preguntas_adaptativas_actualizan_perfil_y_rebuscan():
    flujo, resultado, llamadas = preparar()
    original = copy.deepcopy(resultado)
    observados = []
    def observar(perfil, carreras):
        observados.append(perfil.model_dump())
        return diagnostico(perfil,carreras)
    sesion = SesionAclaracion(flujo,resultado,habilitar=True,diagnosticar=observar)
    ids = []
    for _ in range(3):
        ids.append(sesion.estado_publico()['pregunta_id'])
        responder(sesion)
    assert len(set(ids))==3 and len(llamadas)==3
    assert llamadas[0].preferencia=='programa técnico'
    assert llamadas[1].intereses==['crear prototipos']
    assert llamadas[2].presupuesto_max_soles==0
    assert len(observados)==4 and observados[-1]['presupuesto_max_soles']==0
    assert sesion.estado_publico()['finalizada']
    assert sesion.estado_publico()['motivo_fin']=='sin_ambiguedades'
    assert sesion.estado_publico()['preguntas_realizadas']==3
    assert sesion.resultado_publico()['verificado']
    assert [c['carrera_id'] for c in sesion.resultado_publico()['caminos']] != [
        c['carrera_id'] for c in orientacion_publica(original)['caminos']]
    assert all(not c['opcion_para_explorar'] for c in sesion.resultado_publico()['caminos'])
    assert resultado==original  # No mutar el resultado original del grafo.


@pytest.mark.parametrize('limite',[0,1,2,3])
def test_limite_configurable_y_cierre_aunque_persistan_senales(limite):
    flujo,resultado,llamadas=preparar()
    def persistente(perfil,carreras):
        return diagnostico(type(perfil)(),carreras)
    s=SesionAclaracion(flujo,resultado,habilitar=True,diagnosticar=persistente,max_preguntas=limite)
    for _ in range(limite):
        responder(s)
    e=s.estado_publico()
    assert e['finalizada'] and e['preguntas_realizadas']==limite
    assert len(llamadas)==limite
    assert e['motivo_fin']==('limite' if limite else 'deshabilitada')


def test_mvp_sin_aclaraciones_y_sin_contexto_no_cambia_resultado():
    flujo,r,llamadas=preparar()
    s=SesionAclaracion(flujo,r,diagnosticar=lambda *a: pytest.fail('Opt-in obligatorio'))
    assert s.resultado_publico()==orientacion_publica(r)
    assert s.estado_publico()['preguntas_realizadas']==0
    s=SesionAclaracion(flujo,r,habilitar=True)
    assert s.estado_publico()['motivo_fin']=='sin_contexto' and not llamadas


def test_termina_anticipadamente_al_resolver_ambiguedad():
    f,r,llamadas=preparar()
    def una(p,c):
        return {'ambiguedades':diagnostico(p,c)['ambiguedades'][:1]} if not p.preferencia else {'ambiguedades':[]}
    s=SesionAclaracion(f,r,habilitar=True,diagnosticar=una)
    responder(s)
    assert s.estado_publico()['motivo_fin']=='sin_ambiguedades' and len(llamadas)==1


@pytest.mark.parametrize('despues',[0,1,2])
def test_omitir_detiene_sin_rebuscar_ni_alterar_perfil(despues):
    f,r,llamadas=preparar()
    s=SesionAclaracion(f,r,habilitar=True,diagnosticar=diagnostico)
    for _ in range(despues):
        responder(s)
    anterior=s.resultado_publico()
    perfil=s.perfil
    pregunta_id=s.estado_publico()['pregunta_id']
    s.continuar({'pregunta_id':pregunta_id,'omitir':True})
    assert s.estado_publico()['motivo_fin']=='omitida'
    assert len(llamadas)==despues and s.perfil==perfil and s.resultado_publico()==anterior
    with pytest.raises(ValueError):
        s.continuar({'pregunta_id':pregunta_id,'opcion_id':'o1'})


@pytest.mark.parametrize('cambio',[{'opcion_id':'ajena'}, {'pregunta_id':'anterior'},
    {'opcion_id':True}, {'opcion_id':None}, {'omitir':True,'opcion_id':'o1'},
    {'perfil':{'presupuesto_max_soles':999}}, {'preguntas_realizadas':0}])
def test_respuestas_invalidas_no_mutan_estado_ni_buscan(cambio):
    f,r,llamadas=preparar()
    s=SesionAclaracion(f,r,habilitar=True,diagnosticar=diagnostico)
    e=s.estado_publico()
    respuesta={'pregunta_id':e['pregunta_id'],'opcion_id':'o1',**cambio}
    with pytest.raises(ValueError):
        s.continuar(respuesta)
    assert s.estado_publico()==e and not llamadas and not s.perfil.preferencia


def test_reenvio_concurrente_y_respuesta_de_otra_orientacion_se_rechazan():
    f,r,llamadas=preparar()
    s=SesionAclaracion(f,r,habilitar=True,diagnosticar=diagnostico)
    otra=SesionAclaracion(f,r,habilitar=True,diagnosticar=diagnostico)
    e=s.estado_publico()
    respuesta={'pregunta_id':e['pregunta_id'],'opcion_id':'o1'}
    with pytest.raises(ValueError):
        otra.continuar(respuesta)
    def enviar():
        try:
            s.continuar(respuesta)
            return True
        except ValueError:
            return False
    with ThreadPoolExecutor(max_workers=2) as executor:
        assert list(executor.map(lambda _: enviar(),range(2))).count(True)==1
    assert len(llamadas)==1


def test_no_repite_campo_aunque_cambien_las_senales():
    f,r,llamadas=preparar()
    s=SesionAclaracion(f,r,habilitar=True,diagnosticar=lambda p,c:
        {'ambiguedades':diagnostico(type(p)(),c)['ambiguedades'][:1]})
    responder(s)
    assert s.estado_publico()['motivo_fin']=='sin_preguntas_nuevas'
    assert s.estado_publico()['preguntas_realizadas']==1 and len(llamadas)==1


@pytest.mark.parametrize('fallo',['buscador','catalogo','contexto'])
def test_fallo_opcional_conserva_la_ultima_orientacion_verificada(fallo):
    f,r,llamadas=preparar()
    s=SesionAclaracion(f,r,habilitar=True,diagnosticar=diagnostico)
    anterior=s.resultado_publico()
    def fallar(*a):
        raise RuntimeError('DETALLE_SINTETICO_RESERVADO')
    if fallo=='buscador':
        f.buscador.buscar=fallar
    elif fallo=='catalogo':
        buscar=f.buscador.buscar
        def alterar(p):
            carreras=buscar(p); carreras[0].datos_catalogo['nombre']='ALTERADO'
            return carreras
        f.buscador.buscar=alterar
    else:
        s._diagnosticar=fallar
    responder(s)
    assert s.estado_publico()['motivo_fin']=='no_disponible'
    assert s.resultado_publico()['verificado']
    if fallo!='contexto':
        assert s.resultado_publico()==anterior and s.perfil.preferencia is None
    assert 'DETALLE_SINTETICO_RESERVADO' not in str(s.estado_publico())


@pytest.mark.parametrize('valores',[['inventada','universidad'], ['programa técnico','programa técnico'],[True,False]])
def test_contexto_no_verificable_no_genera_preguntas(valores):
    f,r,_=preparar()
    s=SesionAclaracion(f,r,habilitar=True,diagnosticar=lambda *a:{'ambiguedades':[
        {'campo':'preferencia','motivo':'empate','valores_autorizados':valores}]})
    assert s.estado_publico()['motivo_fin']=='no_disponible'
    assert s.resultado_publico()==orientacion_publica(r)


def test_copias_de_vista_y_perfil_no_permiten_manipular_la_sesion():
    f,r,_=preparar()
    s=SesionAclaracion(f,r,habilitar=True,diagnosticar=diagnostico)
    e=s.estado_publico(); e['opciones_aclaracion'][0]['id']='inyectada'
    perfil=s.perfil; perfil.preferencia='inyectada'
    publico=s.resultado_publico(); publico['caminos'].clear()
    assert s.perfil.preferencia is None and s.resultado_publico()['caminos']
    assert s.estado_publico()['opciones_aclaracion'][0]['id']=='o1'


@pytest.mark.parametrize('valor',[-1,4,True,1.5,'invalido'])
def test_limites_invalidos_rechazados(valor):
    with pytest.raises(ValueError):
        limite_configurado(valor)


def test_variable_de_entorno_segura_y_cero_sin_senales(monkeypatch):
    monkeypatch.setenv('MAX_PREGUNTAS_ACLARACION','2')
    f,r,_=preparar()
    s=SesionAclaracion(f,r,habilitar=True,diagnosticar=lambda *a:{'ambiguedades':[]})
    assert s.estado_publico()['max_preguntas']==2
    assert s.estado_publico()['preguntas_realizadas']==0


@pytest.mark.parametrize('presupuesto',[0,175])
def test_no_repite_presupuesto_ya_declarado_incluso_si_el_diagnostico_lo_pide(presupuesto):
    f,r,llamadas=preparar()
    r=f.orientar({'presupuesto_mensual_soles':presupuesto})
    llamadas.clear()
    s=SesionAclaracion(f,r,habilitar=True,diagnosticar=lambda *a:{'ambiguedades':[
        {'campo':'presupuesto_max_soles','motivo':'informacion_insuficiente','valores_autorizados':[0,175]}]})
    assert s.estado_publico()['preguntas_realizadas']==0 and not llamadas
    assert s.perfil.presupuesto_max_soles==presupuesto


def test_limite_no_cambia_a_mitad_de_la_orientacion(monkeypatch):
    monkeypatch.setenv('MAX_PREGUNTAS_ACLARACION','2')
    f,r,llamadas=preparar()
    s=SesionAclaracion(f,r,habilitar=True,diagnosticar=diagnostico)
    responder(s)
    monkeypatch.setenv('MAX_PREGUNTAS_ACLARACION','3')
    responder(s)
    assert s.estado_publico()['max_preguntas']==2 and s.estado_publico()['motivo_fin']=='limite'
    assert len(llamadas)==2


def test_apoyo_no_pasa_por_aclaraciones():
    f,_,llamadas=preparar()
    r=f.orientar({'preocupacion':'No quiero vivir'})
    s=SesionAclaracion(f,r,habilitar=True,diagnosticar=lambda *a:pytest.fail('No diagnosticar apoyo'))
    assert s.resultado_publico()['estado']=='apoyo' and not llamadas
    assert s.estado_publico()['motivo_fin']=='apoyo'


def test_continuacion_no_usa_clientes_llm_configurados_en_los_agentes():
    f,r,_=preparar()
    class NuncaLlamar:
        def chat_json(self,*a,**k):
            pytest.fail('Las aclaraciones no deben consumir LLM')
    f.explicador.llm=f.verificador.llm=NuncaLlamar()
    f.explicador.autorizar_envio=f.verificador.autorizar_envio=True
    s=SesionAclaracion(f,r,habilitar=True,diagnosticar=diagnostico)
    for _ in range(3):
        responder(s)
    assert s.estado_publico()['finalizada']


def test_validacion_no_reproduce_entrada_no_autorizada():
    f,r,_=preparar()
    s=SesionAclaracion(f,r,habilitar=True,diagnosticar=diagnostico)
    with pytest.raises(ValueError) as exc:
        s.continuar({'texto_libre':'ENTRADA_SINTETICA_RESERVADA'})
    assert 'ENTRADA_SINTETICA_RESERVADA' not in str(exc.value)


def test_contexto_se_revalida_con_las_carreras_de_la_busqueda_actual():
    f,r,llamadas=preparar()
    def contexto(p,c):
        if not p.preferencia:
            return {'ambiguedades':diagnostico(p,c)['ambiguedades'][:1]}
        return {'ambiguedades':[{'campo':'intereses','motivo':'informacion_insuficiente',
                                'valores_autorizados':['inventada','otra inventada']}]}
    s=SesionAclaracion(f,r,habilitar=True,diagnosticar=contexto)
    responder(s)
    assert len(llamadas)==1 and s.perfil.preferencia=='programa técnico'
    assert s.estado_publico()['motivo_fin']=='no_disponible'
    assert s.resultado_publico()['verificado']


def test_ejemplo_publico_reproduce_el_ciclo_ejecutado(monkeypatch):
    import json
    from pathlib import Path
    from types import SimpleNamespace
    import app.aclaraciones as modulo
    from app.demo_aclaraciones import crear_demo,diagnostico_demo
    monkeypatch.setattr(modulo,'uuid4',lambda:SimpleNamespace(hex='demo'))
    flujo=crear_demo()
    s=SesionAclaracion(flujo,flujo.orientar({}),habilitar=True,diagnosticar=diagnostico_demo,max_preguntas=3)
    archivo=Path(__file__).resolve().parents[2]/'docs/ejemplo-ciclo-aclaraciones.json'
    ejemplo=json.loads(archivo.read_text(encoding='utf-8'))
    assert ejemplo['pasos'][0]['estado']==s.estado_publico()
    for paso in ejemplo['pasos'][1:]:
        assert s.continuar(paso['respuesta'])==paso['estado']
    assert s.estado_publico()['finalizada'] and s.estado_publico()['preguntas_realizadas']==3
    assert s.resultado_publico()==ejemplo['resultado_final']
