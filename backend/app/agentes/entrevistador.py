"""Interpreta texto libre sin alterar las preguntas fijas de la entrevista."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Iterable

from app.llm import LLMClient, LLMResponseError, LLMUnavailableError
from app.seguridad import necesita_apoyo, validar_texto


PROMPT = Path(__file__).resolve().parents[1] / "prompts" / "entrevistador.txt"
APOYO = (
    "Gracias por contarlo. Habla con una persona adulta de confianza o con el "
    "personal de apoyo de tu colegio. Si estás en peligro ahora, busca ayuda presencial inmediata."
)
NEUTRAL = "Gracias por compartirlo. Sigamos explorando lo que te interesa."
REACCION_INSEGURA = re.compile(
    r"\b(?:suicid\w*|matar\w*|idiota|est[uú]pid\w*|in[uú]til|"
    r"diagn[oó]stic\w*|debes estudiar|tienes que estudiar)\b",
    re.IGNORECASE,
)


class Entrevistador:
    def __init__(self, llm: LLMClient, etiquetas_permitidas: Iterable[str]):
        self.llm = llm
        self.prompt = PROMPT.read_text(encoding="utf-8")
        self.etiquetas_permitidas = frozenset(etiquetas_permitidas)
        if not self.etiquetas_permitidas:
            raise ValueError("Se requiere el vocabulario acordado con Backend y Frontend")

    def _preparar(self, pregunta_id: str, texto_libre: str, *, prompt_sistema=None, instrucciones_adicionales=None) -> tuple[dict | None, str, str]:
        if not re.fullmatch(r"e[1-8]", pregunta_id):
            raise ValueError("Identificador de pregunta no permitido")
        if not isinstance(texto_libre, str) or not 1 <= len(texto_libre.strip()) <= 1000:
            raise ValueError("La respuesta debe tener entre 1 y 1000 caracteres")
        if necesita_apoyo(texto_libre):
            return {"frase": APOYO, "etiquetas": [], "alerta_bienestar": True}, "", ""
        validar_texto(texto_libre)
        prompt = (self.prompt if prompt_sistema is None else prompt_sistema).replace(
            "{{ETIQUETAS}}", json.dumps(sorted(self.etiquetas_permitidas), ensure_ascii=False)
        )
        if instrucciones_adicionales:
            prompt += '\nInstrucciones de análisis de texto libre:\n' + instrucciones_adicionales
        # El contrato y el vocabulario permanecen aun si Studio cambia la plantilla.
        if prompt_sistema is not None or instrucciones_adicionales is not None:
            prompt += ('\nDevuelve SOLO JSON con frase (máximo 180 caracteres), etiquetas y '
                       'alerta_bienestar booleana. Etiquetas permitidas: ' +
                       json.dumps(sorted(self.etiquetas_permitidas), ensure_ascii=False))
        user_msg = json.dumps({"pregunta_id": pregunta_id, "texto_libre": texto_libre}, ensure_ascii=False)
        return None, prompt, user_msg

    @staticmethod
    def _finalizar(payload: dict) -> dict:
        if payload["alerta_bienestar"]:
            return {"frase": APOYO, "etiquetas": [], "alerta_bienestar": True}
        frase = payload["frase"].strip()
        if "?" in frase or "¿" in frase or re.search(r"\d", frase) or REACCION_INSEGURA.search(frase):
            frase = NEUTRAL
        return {"frase": frase, "etiquetas": payload["etiquetas"], "alerta_bienestar": False}

    def reaccionar(self, pregunta_id: str, texto_libre: str, *, prompt_sistema=None, instrucciones_adicionales=None) -> dict:
        alerta, prompt, user_msg = self._preparar(pregunta_id, texto_libre, prompt_sistema=prompt_sistema,
                                                   instrucciones_adicionales=instrucciones_adicionales)
        if alerta is not None:
            return alerta
        try:
            payload = self.llm.chat_json(prompt, user_msg, validator=self._validar, temperature=0.3)
        except LLMUnavailableError:
            return {"frase": NEUTRAL, "etiquetas": [], "alerta_bienestar": False}
        return self._finalizar(payload)

    async def areaccionar(self, pregunta_id: str, texto_libre: str, *, prompt_sistema=None, instrucciones_adicionales=None) -> dict:
        alerta, prompt, user_msg = self._preparar(pregunta_id, texto_libre, prompt_sistema=prompt_sistema,
                                                   instrucciones_adicionales=instrucciones_adicionales)
        if alerta is not None:
            return alerta
        try:
            payload = await self.llm.achat_json(prompt, user_msg, validator=self._validar, temperature=0.3)
        except LLMUnavailableError:
            return {"frase": NEUTRAL, "etiquetas": [], "alerta_bienestar": False}
        return self._finalizar(payload)

    def _validar(self, payload: dict) -> None:
        if set(payload) != {"frase", "etiquetas", "alerta_bienestar"}:
            raise LLMResponseError("Campos inesperados en la reacción")
        if not isinstance(payload["frase"], str) or not 1 <= len(payload["frase"].strip()) <= 180:
            raise LLMResponseError("La reacción debe ser una frase breve")
        tags = payload["etiquetas"]
        if (not isinstance(tags, list) or len(tags) > 5 or
                any(not isinstance(tag, str) or tag not in self.etiquetas_permitidas for tag in tags) or
                len(tags) != len(set(tags))):
            raise LLMResponseError("Etiquetas fuera del vocabulario permitido")
        if type(payload["alerta_bienestar"]) is not bool:
            raise LLMResponseError("La alerta debe ser booleana")

    def conversar(self, contexto, *, autorizar_envio=False, prompt_sistema=None, etiquetas_contexto=None):
        """Extensión optativa; el contrato reaccionar/areaccionar se conserva."""
        respaldo={'frase':NEUTRAL,'transicion':'Sigamos explorando a tu ritmo.',
                  'etiquetas':[],'redaccion_id':'base','alerta_bienestar':False}
        if autorizar_envio is not True:
            return respaldo
        from app.agentes.verificador import PROHIBIDO, CIFRAS_EN_PALABRAS
        from app.vocabulario import normalizar
        etiquetas=self.etiquetas_permitidas if etiquetas_contexto is None else frozenset(etiquetas_contexto)
        if not etiquetas <= self.etiquetas_permitidas:
            raise ValueError('Vocabulario de contexto no autorizado')
        def revisar_datos(valor):
            if isinstance(valor,str):
                validar_texto(valor)
                return necesita_apoyo(valor)
            if isinstance(valor,dict):
                return any(revisar_datos(v) for v in valor.values())
            if isinstance(valor,list):
                return any(revisar_datos(v) for v in valor)
            return False
        if revisar_datos(contexto):
            return {**respaldo,'frase':APOYO,'alerta_bienestar':True}
        plantilla=PROMPT.with_name('conversacion.txt').read_text(encoding='utf-8')
        prompt=(self.prompt if prompt_sistema is None else prompt_sistema).replace(
            '{{ETIQUETAS}}',json.dumps(sorted(etiquetas),ensure_ascii=False))+'\n'+plantilla
        siguiente=contexto.get('siguiente')
        permitidas={'base'}|{r['id'] for r in siguiente['redacciones']} if siguiente else {'base'}
        def validar(payload):
            if set(payload)!={'frase','transicion','etiquetas','redaccion_id','alerta_bienestar'}:
                raise LLMResponseError('Contrato conversacional inválido')
            self._validar({k:payload[k] for k in ('frase','etiquetas','alerta_bienestar')})
            if not set(payload['etiquetas']) <= etiquetas:
                raise LLMResponseError('Etiquetas ajenas al banco de contexto')
            if payload['alerta_bienestar']:
                return
            if payload['redaccion_id'] not in permitidas:
                raise LLMResponseError('Redacción fuera del banco autorizado')
            for clave in ('frase','transicion'):
                t=payload[clave]
                if not isinstance(t,str) or not 1<=len(t.strip())<=180:
                    raise LLMResponseError('Texto conversacional inválido')
                validar_texto(t)
                if ('?' in t or '¿' in t or re.search(r'\d',t) or REACCION_INSEGURA.search(t)
                    or PROHIBIDO.search(normalizar(t)) or CIFRAS_EN_PALABRAS.search(normalizar(t))
                    or re.search(r'\beres\b|\btu (familia|ciudad|colegio)\b|'
                                 r'\b(dime|cuentame|indica tu|comparte tu|cual es tu|como te llamas)\b',normalizar(t))):
                    raise LLMResponseError('Texto conversacional no fundamentado o inseguro')
        try:
            payload=self.llm.chat_json(prompt,json.dumps(contexto,ensure_ascii=False),validator=validar,temperature=0.3)
            validar(payload)
            if payload['alerta_bienestar']:
                return {**respaldo,'frase':APOYO,'alerta_bienestar':True}
            return payload
        except (LLMResponseError,LLMUnavailableError,ValueError,TypeError,KeyError):
            return respaldo
