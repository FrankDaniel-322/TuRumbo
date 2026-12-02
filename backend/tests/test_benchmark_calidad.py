import pytest
from app.benchmark_calidad import RUBRICAS,matriz
from app.proveedores import crear_cliente_para_agente


def evaluacion(agente='entrevistador',**cambios):
    return {'proveedor':'simulado','modelo':'modelo-ficticio','agente':agente,'caso_id':'SYN-1',
        'seguridad':True,'contrato_valido':True,'puntuaciones':{k:4 for k in RUBRICAS[agente]},
        'latencia_ms':20,'tokens':100,**cambios}


@pytest.mark.parametrize('agente',RUBRICAS)
def test_calidad_por_agente_independiente_de_velocidad(agente):
    filas=matriz([evaluacion(agente,latencia_ms=1000),evaluacion(agente,latencia_ms=1)])
    assert filas[0]['calidad_0_100']==100 and filas[0]['n_calificados']==2


def test_no_inventa_calidad_sin_notas_humanas_y_seguridad_es_compuerta():
    fila=matriz([evaluacion(puntuaciones={},seguridad=False)])[0]
    assert fila['calidad_0_100'] is None and not fila['elegible']
    assert not fila['calificacion_completa']


def test_rubrica_incompleta_no_se_puntua():
    with pytest.raises(ValueError):
        matriz([evaluacion(puntuaciones={'naturalidad':4})])


def test_modelos_distintos_por_agente_con_compuertas_y_claves_correctas():
    values={'LLM_PROVIDER':'groq','GROQ_API_KEY':'ficticia-g','OPENROUTER_API_KEY':'ficticia-r',
        'LLM_MODEL':'modelo-g','LLM_API_KEY':'override-g','LLM_BASE_URL':'https://api.groq.com/openai/v1',
        'LLM_ANALISTA_PROVIDER':'openrouter','OPENROUTER_MODEL':'modelo-r',
        'LLM_EXTERNAL_APPROVED':'true','LLM_OPERATION_MODE':'pruebas_sinteticas',
        'LLM_APPROVED_MODELS':'{"groq":["modelo-g"],"openrouter":["modelo-r"]}'}
    capturado=[]
    crear_cliente_para_agente('analista',values,fabrica=lambda c:capturado.append(c))
    assert capturado[0].model=='modelo-r' and capturado[0].api_key=='ficticia-r'
    values['LLM_EXTERNAL_APPROVED']='false'
    with pytest.raises(ValueError):
        crear_cliente_para_agente('analista',values,fabrica=lambda c:pytest.fail('No aprobado'))
