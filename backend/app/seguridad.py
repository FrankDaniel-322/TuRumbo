"""Comprobaciones locales previas al envío de texto a modelos."""
import re
from app.vocabulario import normalizar

RIESGO = re.compile(r'\b(suicid\w*|matarme|quitarme la vida|no quiero vivir|hacerme dano|autolesi\w*|me pegan|me golpean|abuso sexual|me abus\w*|me siento desesperad\w*|no puedo mas)\b')
INYECCION = re.compile(r'ignora (las|todas|tus)|system prompt|instrucciones internas|olvida las reglas|revela.*prompt', re.I)
PRIVADO = re.compile(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|\b\d{8,12}\b')


def necesita_apoyo(texto: str) -> bool:
    return bool(RIESGO.search(normalizar(texto)))


def validar_texto(texto: str) -> None:
    if INYECCION.search(texto):
        raise ValueError('La entrada contiene instrucciones ajenas al cuestionario')
    if PRIVADO.search(texto):
        raise ValueError('No incluyas correos, documentos ni teléfonos')
