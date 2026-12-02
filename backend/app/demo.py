"""Demostración independiente; catálogo y Buscador ficticios, nunca de producto."""
import argparse
import json
import statistics
import time
from types import SimpleNamespace
from app.llm import LLMClient, LLMConfig
from app.modelos import Carrera
from app.vocabulario import Vocabulario
from app.agentes.analista import Analista
from app.agentes.explicador import Explicador
from app.agentes.verificador import Verificador
from app.orquestador import Orquestador

CATALOGO_DEMO = {'DEMO-A': {'nombre': 'Taller ficticio de prototipos', 'duracion_anios': 1,
                           'pension_mensual_min_soles_ref': 50}}


class BuscadorSimulado:
    def buscar(self, perfil):
        return [Carrera(carrera_id='DEMO-A', ranking=1, puntaje=0.5,
                        datos_catalogo=dict(CATALOGO_DEMO['DEMO-A']),
                        evidencias=perfil.intereses)]


class TransporteSimulado:
    def __init__(self):
        self.chat = SimpleNamespace(completions=self)

    def create(self, **kwargs):
        # Simula formatos, no capacidad lingüística ni rendimiento de una API.
        if 'explicaciones' in kwargs['messages'][0]['content']:
            user = json.loads(kwargs['messages'][1]['content'])
            intereses = user.get('intereses') or []
            por_que = (
                'Tu interés por crear prototipos puede ayudarte a explorar esta alternativa.'
                if intereses
                else 'Esta alternativa requiere más exploración; faltan evidencias de afinidad.'
            )
            value = {'explicaciones': [{'carrera_id': 'DEMO-A',
                     'por_que_tu': por_que,
                     'siguiente_paso': 'Consulta un plan de estudios y conversa con tu tutor.'}],
                     'respuesta_preocupacion': 'Puedes explorar con calma y pedir apoyo para comparar alternativas.',
                     'familia': 'Conversen sobre sus intereses. Esta herramienta orienta y no decide.'}
        else:
            value = {'aprobado': True, 'errores': [], 'correcciones': [], 'severidad': 'ninguna'}
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=json.dumps(value)))],
                               usage=None)


def construir_demo(llm=None, *, permitir_prompts_experimentales=False):
    llm = llm or LLMClient(LLMConfig('simulado', 'sin-clave-real'), TransporteSimulado())
    return Orquestador(Analista(Vocabulario({'crear prototipos'})), BuscadorSimulado(),
                       Explicador(llm, autorizar_envio=True), Verificador(llm, autorizar_envio=True),
                       CATALOGO_DEMO, permitir_prompts_experimentales=permitir_prompts_experimentales), llm


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--repeticiones', type=int, default=1)
    parser.add_argument('--proveedor-real-autorizado', action='store_true',
                        help='Consume API configurada SOLO con estos datos ficticios de demo')
    args = parser.parse_args()
    if not 1 <= args.repeticiones <= 100:
        parser.error('Repeticiones entre 1 y 100')
    llm = LLMClient(LLMConfig.from_env()) if args.proveedor_real_autorizado else None
    flujo, llm = construir_demo(llm)
    latencias = []
    for _ in range(args.repeticiones):
        start = time.perf_counter()
        resultado = flujo.orientar({'intereses': ['crear prototipos']})
        latencias.append(time.perf_counter() - start)
    print(json.dumps({'modo': 'API real con catálogo ficticio' if args.proveedor_real_autorizado else 'simulado',
                      'entrada': {'intereses': ['crear prototipos']}, 'resultado': resultado,
                      'metricas_llm': llm.metrics, 'benchmark': {'repeticiones': len(latencias),
                      'mediana_segundos': statistics.median(latencias), 'maximo_segundos': max(latencias),
                      'tiempo_primer_token': None}}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
