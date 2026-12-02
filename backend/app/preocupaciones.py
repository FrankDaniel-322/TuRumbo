"""Clasificación local cerrada: nunca devuelve fragmentos del texto recibido."""
import re
from typing import Literal
from app.vocabulario import normalizar

CategoriaPreocupacion = Literal['no_indicada', 'costo', 'familia', 'duracion', 'ciudad',
                               'rendimiento', 'empleabilidad', 'indecision', 'otra']
PATRONES = (
    ('costo', r'\b(car[oa]s?|costos?|pagar|presupuesto|dinero|econom\w*)\b'),
    ('familia', r'\b(familia\w*|padres?|madres?)\b|\ben casa\b'),
    ('duracion', r'\b(larg[oa]s?|duracion|dure|durar|tiempo)\b'),
    ('ciudad', r'\b(ciudad|mudarse|mudanza|lejos|cerca|region|sedes?)\b'),
    ('rendimiento', r'\b(notas?|rendimiento|calificaciones?|aprobar|academico)\b'),
    ('empleabilidad', r'\b(trabajo|empleo|laboral|empleabilidad)\b'),
    ('indecision', r'\b(indecision|decidir|decidieron|elegir|confusion)\b|\bno se\b|\bno saber\b'),
)


def categorizar_preocupacion(texto: str | None) -> CategoriaPreocupacion:
    valor = normalizar(texto or '')
    if not valor:
        return 'no_indicada'
    for categoria, patron in PATRONES:
        if re.search(patron, valor):
            return categoria
    return 'otra'


RESPUESTAS = {
    'costo': 'Revisa los costos referenciales de cada alternativa y consulta las condiciones de las instituciones antes de decidir.',
    'familia': 'Comparte tus intereses y dudas con tu familia o una persona adulta de confianza, sin sentir que debas decidir de inmediato.',
    'duracion': 'Compara la duración informada de las alternativas y conversa sobre el ritmo de estudio que prefieres.',
    'ciudad': 'La información disponible no confirma sedes en tu ciudad. Consulta directamente la oferta local antes de decidir.',
    'rendimiento': 'Puedes revisar los cursos relacionados y conversar con tu tutor sobre qué aprendizajes reforzar.',
    'empleabilidad': 'Explora las actividades laborales descritas y busca información verificable, sin asumir un empleo asegurado.',
    'indecision': 'Está bien seguir explorando. Puedes conversar con tu tutor y conocer mejor las alternativas antes de elegir.',
}


def respuesta_preocupacion(texto: str | None) -> str:
    return RESPUESTAS.get(categorizar_preocupacion(texto),
        'Puedes conversar sobre tus dudas con una persona de confianza y revisar la información disponible.')
