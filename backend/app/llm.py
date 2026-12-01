"""Cliente central para APIs de chat compatibles con OpenAI.

La dependencia externa se importa solo al construir el cliente real. En pruebas se
inyecta un transporte simulado sin credenciales ni consumo de API.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any, Callable, Mapping


class LLMError(Exception):
    """Error controlado del proveedor o de su respuesta."""


class LLMUnavailableError(LLMError):
    """La API no respondió tras los intentos permitidos."""


class LLMResponseError(LLMError):
    """La API respondió con contenido que no cumple el contrato."""


@dataclass(frozen=True)
class LLMConfig:
    model: str
    api_key: str
    base_url: str | None = None
    timeout_seconds: float = 20.0
    attempts: int = 2

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "LLMConfig":
        if env is None:
            try:
                from dotenv import load_dotenv
            except ImportError:
                pass
            else:
                load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
        values = os.environ if env is None else env
        model = values.get("LLM_MODEL") or values.get("OPENAI_MODEL", "")
        key = values.get("LLM_API_KEY") or values.get("OPENAI_API_KEY", "")
        base = values.get("LLM_BASE_URL") or values.get("OPENAI_BASE_URL") or None
        if not model or model == "your_model_name_here":
            raise ValueError("Configura LLM_MODEL u OPENAI_MODEL")
        if not key or key == "your_api_key_here":
            raise ValueError("Configura LLM_API_KEY u OPENAI_API_KEY")
        timeout = float(values.get("LLM_TIMEOUT_SECONDS", "20"))
        attempts = int(values.get("LLM_MAX_ATTEMPTS", "2"))
        if not 0 < timeout <= 120 or not 1 <= attempts <= 3:
            raise ValueError("El timeout debe ser positivo y los intentos entre 1 y 3")
        return cls(model, key, base, timeout, attempts)


class LLMClient:
    """Único punto de llamada al modelo; admite un transporte de prueba."""

    def __init__(self, config: LLMConfig, transport: Any | None = None):
        self.config = config
        if transport is None:
            try:
                from openai import OpenAI
            except ImportError as exc:
                raise LLMUnavailableError("Instala la dependencia openai") from exc
            kwargs: dict[str, Any] = {
                "api_key": config.api_key,
                "timeout": config.timeout_seconds,
                "max_retries": 0,
            }
            if config.base_url:
                kwargs["base_url"] = config.base_url
            transport = OpenAI(**kwargs)
        self._transport = transport

    def chat_json(
        self,
        system: str,
        user: str,
        *,
        validator: Callable[[dict[str, Any]], Any] | None = None,
        temperature: float = 0.2,
    ) -> dict[str, Any]:
        """Solicita un objeto JSON estricto y valida el esquema de cada componente.

        Reintenta solo errores transitorios de transporte. Una respuesta inválida o
        un error de autenticación se devuelve inmediatamente para no ocultar fallos.
        """
        if not system.strip() or not user.strip():
            raise ValueError("Los mensajes del modelo no pueden estar vacíos")
        for attempt in range(self.config.attempts):
            try:
                response = self._transport.chat.completions.create(
                    model=self.config.model,
                    messages=[{"role": "system", "content": system},
                              {"role": "user", "content": user}],
                    response_format={"type": "json_object"},
                    temperature=temperature,
                    timeout=self.config.timeout_seconds,
                )
            except Exception as exc:
                status = getattr(exc, "status_code", None)
                if status in (400, 401, 403, 404, 422):
                    raise LLMUnavailableError("El proveedor rechazó la solicitud") from exc
                if attempt + 1 == self.config.attempts:
                    raise LLMUnavailableError("El proveedor no respondió") from exc
                continue
            try:
                content = response.choices[0].message.content
                payload = json.loads(content)
                if not isinstance(payload, dict):
                    raise ValueError("Se esperaba un objeto JSON")
                if validator is not None:
                    validator(payload)
                return payload
            except (AttributeError, IndexError, TypeError, ValueError) as exc:
                raise LLMResponseError("La respuesta no cumple el formato esperado") from exc
        raise LLMUnavailableError("El proveedor no respondió")
