"""Generación de textos con IDs cerrados y respaldo fundamentado en evidencias."""
import json
import re
from pathlib import Path
from app.modelos import Textos, Razon
from app.seguridad import validar_texto
from app.vocabulario import normalizar

PROMPT = (Path(__file__).resolve().parents[1] / 'prompts/explicador.txt').read_text(encoding='utf-8')


class Explicador:
    def __init__(self, llm=None, *, autorizar_envio=False):
        self.llm = llm
        self.autorizar_envio = autorizar_envio

    @staticmethod
    def _preparar_contexto(perfil, recomendaciones, correcciones) -> str:
        # Cifras, catálogo y texto crudo del estudiante no salen hacia el modelo.
        for c in recomendaciones:
            for evidencia in c.evidencias:
                validar_texto(evidencia)
        contexto = {
            'intereses': perfil.intereses,
            'caminos': [{'carrera_id': c.carrera_id, 'evidencias': c.evidencias} for c in recomendaciones],
            'correcciones': correcciones or [],
            'preocupacion': perfil.preocupacion,
        }
        return json.dumps(contexto, ensure_ascii=False)

    def explicar(self, perfil, recomendaciones, correcciones=None, *, prompt_sistema=None):
        if self.llm is None or not self.autorizar_envio:
            return self.respaldo(perfil, recomendaciones)
        payload = self._preparar_contexto(perfil, recomendaciones, correcciones)
        return Textos.model_validate(
            self.llm.chat_json(PROMPT if prompt_sistema is None else prompt_sistema, payload, validator=Textos.model_validate)
        )

    async def aexplicar(self, perfil, recomendaciones, correcciones=None, *, prompt_sistema=None):
        if self.llm is None or not self.autorizar_envio:
            return self.respaldo(perfil, recomendaciones)
        payload = self._preparar_contexto(perfil, recomendaciones, correcciones)
        return Textos.model_validate(
            await self.llm.achat_json(PROMPT if prompt_sistema is None else prompt_sistema, payload, validator=Textos.model_validate)
        )

    @staticmethod
    def respaldo(perfil, recomendaciones):
        def razon(c):
            intereses_backend = {x.strip() for e in c.evidencias if e.startswith('Intereses en común: ')
                                 for x in e.removeprefix('Intereses en común: ').split(';')}
            coincidencias = [i for i in perfil.intereses if (i in c.evidencias or i in intereses_backend)
                            and not re.search(r'\d', i) and not c.opcion_para_explorar]
            if coincidencias:
                validar_texto(coincidencias[0])
                return f'Tu interés por {coincidencias[0]} es una pista para explorar esta alternativa con tu tutor.'
            return 'Esta alternativa requiere más exploración; faltan evidencias de afinidad.'

        preocupacion = normalizar(perfil.preocupacion or '')
        respuesta = 'Puedes conversar sobre tus dudas con una persona de confianza y revisar la información disponible.'
        if any(x in preocupacion for x in ('caro', 'cara', 'costo', 'pagar', 'presupuesto')):
            respuesta = 'Revisa los costos referenciales de cada alternativa y consulta las condiciones de las instituciones antes de decidir.'
        elif any(x in preocupacion for x in ('familia', 'en casa')):
            respuesta = 'Comparte tus intereses y dudas con tu familia o una persona adulta de confianza, sin sentir que debas decidir de inmediato.'
        return Textos(
            explicaciones=[
                Razon(
                    carrera_id=c.carrera_id,
                    por_que_tu=razon(c),
                    siguiente_paso='Revisa el plan de estudios y conversa con tu tutor sobre lo que te interesa.',
                )
                for c in recomendaciones
            ],
            respuesta_preocupacion=respuesta,
            familia='Estas alternativas sirven para conversar y explorar juntos. La herramienta orienta y no decide por el estudiante.',
        )
