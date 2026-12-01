import json
import httpx
import pytest
from openai import OpenAI
from app.llm import LLMClient, LLMConfig, LLMUnavailableError, presupuesto_llm
from app.proveedores import crear_cliente_aprobado, ClienteConAlternativa, BASES
from test_llm import fake_client


@pytest.mark.parametrize('proveedor',['groq','openrouter'])
def test_protocolo_sdk_http_simulado(proveedor):
    def responder(request):
        assert str(request.url) == BASES[proveedor] + '/chat/completions'
        assert json.loads(request.content)['response_format'] == {'type':'json_object'}
        return httpx.Response(200,json={'id':'demo','object':'chat.completion','created':0,'model':'demo',
                'choices':[{'index':0,'message':{'role':'assistant','content':'{"ok":true}'},'finish_reason':'stop'}]})
    sdk = OpenAI(api_key='ficticia',base_url=BASES[proveedor],max_retries=0,
                 http_client=httpx.Client(transport=httpx.MockTransport(responder)))
    client = LLMClient(LLMConfig('demo','ficticia'),sdk)
    assert client.chat_json('JSON','datos ficticios')['ok']
    client.close()


def configuracion():
    return {'LLM_EXTERNAL_APPROVED':'true', 'LLM_PROVIDER':'groq','LLM_MODEL':'modelo-ficticio',
            'LLM_API_KEY':'clave-ficticia','LLM_APPROVED_MODELS':'{"groq":["modelo-ficticio"]}'}


def test_sin_aprobacion_no_construye_transporte():
    with pytest.raises(ValueError):
        crear_cliente_aprobado({},fabrica=lambda c: pytest.fail('No debe construir'))


@pytest.mark.parametrize('cambio',[{'LLM_MODEL':'no-aprobado'}, {'LLM_PROVIDER':'desconocido'},
    {'LLM_BASE_URL':'https://no-aprobado.invalid'}, {'LLM_FALLBACK_PROVIDER':'openrouter'}])
def test_destinos_desconocidos_rechazados(cambio):
    with pytest.raises(ValueError):
        crear_cliente_aprobado({**configuracion(),**cambio},fabrica=lambda c: pytest.fail('No debe construir'))


def test_configuracion_aprobada_y_clave_no_expuesta_en_repr():
    capturado=[]
    crear_cliente_aprobado(configuracion(), fabrica=lambda c: capturado.append(c))
    assert capturado[0].base_url == BASES['groq']
    assert 'clave-ficticia' not in repr(capturado[0])


def test_alternativa_respeta_presupuesto_global():
    principal, _ = fake_client([ConnectionError(),ConnectionError()])
    alternativa, llamadas = fake_client(['{"ok":true}'])
    with presupuesto_llm(max_llamadas=2), pytest.raises(LLMUnavailableError):
        ClienteConAlternativa(principal,alternativa).chat_json('JSON','prueba')
    assert not llamadas.calls


def test_no_cambia_proveedor_ante_error_permanente():
    class ErrorHTTP(Exception):
        status_code=401
    principal, _ = fake_client([ErrorHTTP()])
    alternativa, llamadas = fake_client(['{"ok":true}'])
    with pytest.raises(LLMUnavailableError):
        ClienteConAlternativa(principal,alternativa).chat_json('JSON','prueba')
    assert not llamadas.calls


def test_bedrock_endpoint_region_y_bearer_token():
    def responder(request):
        assert str(request.url) == 'https://bedrock-runtime.us-west-2.amazonaws.com/openai/v1/chat/completions'
        assert request.headers['authorization'] == 'Bearer bedrock-token-ficticio'
        assert 'response_format' not in json.loads(request.content)
        return httpx.Response(200, json={'id': 'b1', 'object': 'chat.completion', 'created': 0,
                                         'model': 'modelo-bedrock',
                                         'choices': [{'index': 0, 'message': {'role': 'assistant', 'content': '{"ok":true}'}, 'finish_reason': 'stop'}]})

    env = {
        'LLM_EXTERNAL_APPROVED': 'true',
        'LLM_OPERATION_MODE': 'pruebas_sinteticas',
        'LLM_PROVIDER': 'bedrock',
        'LLM_BEDROCK_REGION': 'us-west-2',
        'LLM_MODEL': 'modelo-bedrock',
        'AWS_BEARER_TOKEN_BEDROCK': 'bedrock-token-ficticio',
        'LLM_APPROVED_MODELS': '{"bedrock":["modelo-bedrock"]}',
        'LLM_SUPPORTS_JSON_MODE': 'false',
    }
    capturado = []
    crear_cliente_aprobado(env, fabrica=lambda c: capturado.append(c))
    assert capturado[0].base_url == 'https://bedrock-runtime.us-west-2.amazonaws.com/openai/v1'
    assert capturado[0].supports_json_mode is False

    http = httpx.Client(transport=httpx.MockTransport(responder))
    sdk = OpenAI(api_key=capturado[0].api_key, base_url=capturado[0].base_url, http_client=http, max_retries=0)
    client = LLMClient(capturado[0], sdk)
    assert client.chat_json('JSON', 'datos sintéticos') == {'ok': True}
    client.close()


@pytest.mark.parametrize('region', ['invalid_region', 'us-east-1/evil'])
def test_bedrock_rechaza_region_invalida(region):
    env = {
        'LLM_EXTERNAL_APPROVED': 'true',
        'LLM_PROVIDER': 'bedrock',
        'LLM_BEDROCK_REGION': region,
        'LLM_MODEL': 'modelo-bedrock',
        'AWS_BEARER_TOKEN_BEDROCK': 'token',
        'LLM_APPROVED_MODELS': '{"bedrock":["modelo-bedrock"]}',
    }
    with pytest.raises(ValueError):
        crear_cliente_aprobado(env, fabrica=lambda c: pytest.fail('No debe construir'))


def test_modos_operacion_protegen_produccion_estudiantes():
    with pytest.raises(ValueError):
        crear_cliente_aprobado({**configuracion(), 'LLM_OPERATION_MODE': 'simulacion'},
                               fabrica=lambda c: pytest.fail('No debe construir'))
    with pytest.raises(ValueError):
        crear_cliente_aprobado({**configuracion(), 'LLM_OPERATION_MODE': 'produccion_estudiantes'},
                               fabrica=lambda c: pytest.fail('No debe habilitar estudiantes sin elegibilidad'))
    env_ok = {
        **configuracion(),
        'LLM_PROVIDER': 'openai',
        'LLM_APPROVED_MODELS': '{"openai":["modelo-ficticio"]}',
        'LLM_OPERATION_MODE': 'produccion_estudiantes',
        'LLM_STUDENT_PRODUCTION_APPROVED': 'true',
        'LLM_STUDENT_ELIGIBLE_PROVIDERS': '["openai"]',
    }
    capturado = []
    crear_cliente_aprobado(env_ok, fabrica=lambda c: capturado.append(c))
    assert capturado[0].base_url == BASES['openai']
