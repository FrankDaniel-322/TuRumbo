"""Grafos exportables SOLO con clientes/catálogo ficticios, sin claves ni CSV."""
import json
from types import SimpleNamespace
from app.demo import construir_demo, TransporteSimulado
from app.llm import LLMClient, LLMConfig
from app.agentes.entrevistador import Entrevistador


class TransporteEscenario(TransporteSimulado):
    def __init__(self, modo):
        super().__init__()
        self.modo = modo

    def create(self, **kwargs):
        system = kwargs['messages'][0]['content']
        user = json.loads(kwargs['messages'][1]['content'])
        if 'pregunta_id' in user:
            value = {'frase': 'Crear prototipos te da opciones para explorar.',
                     'etiquetas': ['crear prototipos'], 'alerta_bienestar': False}
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(value)))])
        r = super().create(**kwargs)
        if 'explicaciones' in system and (self.modo == 'respaldo' or
                (self.modo == 'correccion' and not user.get('correcciones'))):
            value = json.loads(r.choices[0].message.content)
            value['explicaciones'][0]['por_que_tu'] = 'Ganarás 9999 soles.'
            r.choices[0].message.content = json.dumps(value)
        return r


def crear_demo(modo='aprobacion'):
    if modo not in ('aprobacion', 'correccion', 'respaldo'):
        raise ValueError('Escenario simulado desconocido')
    llm = LLMClient(LLMConfig('simulado', 'sin-clave-real'), TransporteEscenario(modo))
    flujo, _ = construir_demo(llm, permitir_prompts_experimentales=True)
    flujo.entrevistador = Entrevistador(llm, {'crear prototipos'})
    flujo.analista.entrevistador = flujo.entrevistador
    return flujo


# Solo referencias a dependencias ficticias; producción construye su propia fachada.
aprobacion = crear_demo().grafo
correccion = crear_demo('correccion').grafo
respaldo = crear_demo('respaldo').grafo
