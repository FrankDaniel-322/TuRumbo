import json
import httpx
from openai import OpenAI
from app.llm import LLMClient, LLMConfig


def test_sdk_real_con_transporte_http_simulado():
    def responder(request):
        body = json.loads(request.content)
        assert body['max_tokens'] == 600
        assert body['response_format'] == {'type': 'json_object'}
        return httpx.Response(200, json={'id':'fake','object':'chat.completion','created':0,
            'model':'fake','choices':[{'index':0,'message':{'role':'assistant','content':'{"ok":true}'},
            'finish_reason':'stop'}], 'usage':{'prompt_tokens':4,'completion_tokens':2,'total_tokens':6}})
    http = httpx.Client(transport=httpx.MockTransport(responder))
    sdk = OpenAI(api_key='ficticia', base_url='https://ejemplo.invalid/v1', http_client=http, max_retries=0)
    client = LLMClient(LLMConfig('fake','ficticia'), sdk)
    assert client.chat_json('Devuelve JSON', 'prueba') == {'ok':True}
    assert client.metrics['tokens'] == 6
    sdk.close()
