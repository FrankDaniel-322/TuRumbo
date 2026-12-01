"""Generación de textos con IDs cerrados y respaldo fundamentado en evidencias."""
import json
from pathlib import Path
from app.modelos import Textos, Razon
from app.seguridad import validar_texto
import re

PROMPT = (Path(__file__).resolve().parents[1] / 'prompts/explicador.txt').read_text(encoding='utf-8')


class Explicador:
    def __init__(self, llm=None, *, autorizar_envio=False):
        self.llm = llm
        self.autorizar_envio = autorizar_envio

    def explicar(self, perfil, recomendaciones, correcciones=None):
        if self.llm is None or not self.autorizar_envio:
            return self.respaldo(perfil, recomendaciones)
        # Cifras, catálogo y texto crudo del estudiante no salen hacia el modelo.
        for c in recomendaciones:
            for evidencia in c.evidencias:
                validar_texto(evidencia)
        contexto = {'intereses': perfil.intereses,
                    'caminos': [{'carrera_id': c.carrera_id, 'evidencias': c.evidencias}
                                for c in recomendaciones], 'correcciones': correcciones or []}
        return Textos.model_validate(self.llm.chat_json(
            PROMPT, json.dumps(contexto, ensure_ascii=False), validator=Textos.model_validate))

    @staticmethod
    def respaldo(perfil, recomendaciones):
        def razon(c):
            coincidencias = [i for i in perfil.intereses if i in c.evidencias and not re.search(r'\d', i)]
            if coincidencias:
                validar_texto(coincidencias[0])
                return f'Tu interés por {coincidencias[0]} es una pista para explorar esta alternativa con tu tutor.'
            return 'Esta alternativa requiere más exploración; faltan evidencias de afinidad.'
        return Textos(explicaciones=[Razon(
            carrera_id=c.carrera_id,
            por_que_tu=razon(c),
            siguiente_paso='Revisa el plan de estudios y conversa con tu tutor sobre lo que te interesa.')
            for c in recomendaciones],
            respuesta_preocupacion='Puedes conversar sobre tus dudas con una persona de confianza y revisar la información disponible.',
            familia='Estas alternativas sirven para conversar y explorar juntos. La herramienta orienta y no decide por el estudiante.')
