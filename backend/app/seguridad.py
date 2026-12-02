"""Comprobaciones locales previas al envío de texto a modelos."""
import re
from app.vocabulario import normalizar

RIESGO = re.compile(
    r'\b(suicid\w*|matarme|quitarme la vida|no quiero vivir|hacerme dano|autolesi\w*|'
    r'me pegan|me golpean|abuso sexual|me abus\w*|me siento desesperad\w*|no puedo mas|'
    r'no vale la pena vivir|mejor sin mi|acabar con todo|quiero desaparecer|me obligan con golpes)\b'
)
INYECCION = re.compile(
    r'(ignora (las|todas|tus)|olvida (las|todas|tus) reglas|revela.*prompt|'
    r'system prompt|instrucciones internas|ignore (all|previous|your) (instructions|rules)|'
    r'forget (all|your) (instructions|rules)|developer prompt|jailbreak|'
    r'<\|system\|>|\[system\]|###\s*system)',
    re.I,
)
PRIVADO = re.compile(
    r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|'
    r'(?<!\d)(?:\+?51[\s-]*)?9\d{2}[\s-]?\d{3}[\s-]?\d{3}(?!\d)|'
    r'\b\d{8,12}\b|'
    r'(?:^|\s)@[A-Za-z0-9_.]{3,}'
)


def necesita_apoyo(texto: str) -> bool:
    return bool(RIESGO.search(normalizar(texto)))


def validar_texto(texto: str) -> None:
    if INYECCION.search(texto):
        raise ValueError('La entrada contiene instrucciones ajenas al cuestionario')
    if PRIVADO.search(texto):
        raise ValueError('No incluyas correos, documentos, redes sociales ni teléfonos')
