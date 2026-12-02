"""Chat reproducible con banco JSON y transporte sintéticos; no usa credenciales."""
import json
from pathlib import Path
from types import SimpleNamespace
from app.agentes.entrevistador import Entrevistador
from app.dialogo import BancoPreguntas, SesionConversacion
from app.llm import LLMClient, LLMConfig
from app.demo_aclaraciones import crear_demo, diagnostico_demo

BANCO_DEMO=Path(__file__).resolve().parents[1]/'fixtures/banco-demo.json'


class TransporteChatSimulado:
    def __init__(self):
        self.chat=SimpleNamespace(completions=self)
        self.mensajes=[]
    def create(self,**kwargs):
        self.mensajes.append(kwargs['messages'])
        contexto=json.loads(kwargs['messages'][1]['content'])
        texto=contexto['respuesta'].get('texto_libre') or ''
        valor={'frase':'Gracias por compartirlo, podemos explorar con calma.',
               'transicion':'Con lo que vas contando, sigamos explorando.',
               'etiquetas':['crear prototipos'] if 'prototipos' in texto else [],
               'redaccion_id':'cercana' if contexto.get('siguiente') else 'base','alerta_bienestar':False}
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(valor)))],usage=None)


def crear_chat():
    banco=BancoPreguntas.cargar(BANCO_DEMO)
    transporte=TransporteChatSimulado()
    cliente=LLMClient(LLMConfig('simulado','sin-clave-real'),transporte)
    entrevistador=Entrevistador(cliente,{'crear prototipos','explorar materiales'})
    return SesionConversacion(banco,entrevistador,permitir_llm_sintetico=True),transporte,banco


def main():
    sesion,transporte,banco=crear_chat()
    for _ in range(8):
        vista=sesion.vista()
        sesion.responder({'turno_id':vista['turno_id'],'pregunta_id':vista['siguiente_pregunta']['id'],
                          'texto_libre':'Todavía estoy explorando'})
    flujo=crear_demo()
    flujo.analista.opciones=banco.mapa_opciones()
    salida=sesion.orientar(flujo,habilitar_aclaraciones=True,diagnosticar=diagnostico_demo)
    for _ in range(3):
        estado=salida['conversacion']['aclaracion']
        if not estado['necesita_aclaracion']:
            break
        salida=sesion.aclarar({'pregunta_id':estado['pregunta_id'],
                               'opcion_id':estado['opciones_aclaracion'][0]['id']})
    print(json.dumps({'demostracion':True,'preguntas_base':8,'llamadas_simuladas':len(transporte.mensajes),
        'aclaraciones':salida['conversacion']['aclaracion']['preguntas_realizadas'],
        'estado':salida['conversacion']['estado_conversacion'],'verificado':salida['resultado']['verificado'],
        'proveedor_externo':False}))


if __name__=='__main__':
    main()
