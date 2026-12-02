"""Generación de textos con IDs cerrados y respaldo fundamentado en evidencias."""
import json
import re
from pathlib import Path
from app.modelos import Textos, Razon
from app.seguridad import validar_texto
from app.preocupaciones import categorizar_preocupacion, respuesta_preocupacion
from app.evidencias import coincidencias_declaradas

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
            'caminos': [{'carrera_id': c.carrera_id, 'evidencias': c.evidencias,
                         'opcion_para_explorar': c.opcion_para_explorar} for c in recomendaciones],
            'correcciones': correcciones or [],
            'categoria_preocupacion': categorizar_preocupacion(perfil.preocupacion),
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
            if c.opcion_para_explorar:
                return 'Esta alternativa requiere más exploración; faltan evidencias de afinidad.'
            intereses, fortalezas = coincidencias_declaradas(perfil, c)
            coincidencias = [i for i in intereses if not re.search(r'\d', i)]
            if coincidencias:
                validar_texto(coincidencias[0])
                return f'Tu interés por {coincidencias[0]} es una pista para explorar esta alternativa con tu tutor.'
            if fortalezas:
                actividad = fortalezas[0]
                validar_texto(actividad)
                return f'Hay coincidencias con tus fortalezas en actividades relacionadas con {actividad}. Puedes explorarlas con tu tutor.'
            return 'Esta alternativa requiere más exploración; faltan evidencias de afinidad.'

        respuesta = respuesta_preocupacion(perfil.preocupacion)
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
