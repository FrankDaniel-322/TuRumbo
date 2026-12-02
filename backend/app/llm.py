"""Cliente central síncrono y asíncrono para APIs de chat compatibles con OpenAI.

La dependencia externa se importa solo al construir el cliente real. En pruebas se
inyecta un transporte simulado sin credenciales ni consumo de API.
"""

from __future__ import annotations

import asyncio
import inspect
import json
import os
import threading
import time
import weakref
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping


CREDENCIALES_PROVEEDOR = {
    'groq': 'GROQ_API_KEY', 'openrouter': 'OPENROUTER_API_KEY',
    'openai': 'OPENAI_API_KEY', 'bedrock': 'AWS_BEARER_TOKEN_BEDROCK',
}


def credencial_proveedor(values: Mapping[str, str], proveedor: str, prefijo='LLM_') -> str:
    """El override es explícito; jamás reutiliza la clave de otro proveedor."""
    return values.get(prefijo + 'API_KEY') or values.get(CREDENCIALES_PROVEEDOR.get(proveedor, ''), '')


class LLMError(Exception):
    """Error controlado del proveedor o de su respuesta."""


class LLMUnavailableError(LLMError):
    """La API no respondió tras los intentos permitidos."""

    def __init__(
        self,
        mensaje,
        *,
        permanente=False,
        categoria: str = "indisponible",
        status_code: int | None = None,
    ):
        super().__init__(mensaje)
        self.permanente = permanente
        self.categoria = categoria
        self.status_code = status_code


class LLMResponseError(LLMError):
    """La API respondió con contenido que no cumple el contrato."""


def _parse_bool(value: str | None, *, default: bool) -> bool:
    if value is None or not value.strip():
        return default
    normalizado = value.strip().lower()
    if normalizado in ("1", "true", "si", "sí", "yes"):
        return True
    if normalizado in ("0", "false", "no"):
        return False
    raise ValueError("Valor booleano inválido en configuración LLM")


@dataclass(frozen=True)
class LLMConfig:
    model: str
    api_key: str = field(repr=False)
    base_url: str | None = None
    timeout_seconds: float = 20.0
    attempts: int = 2
    max_tokens: int = 600
    supports_json_mode: bool = True
    reasoning_effort: str | None = None

    def __post_init__(self):
        if not 0 < self.timeout_seconds <= 120 or not 1 <= self.attempts <= 3 or not 1 <= self.max_tokens <= 4096:
            raise ValueError("Configuración LLM fuera de límites")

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
        proveedor = values.get('LLM_PROVIDER', 'openai').strip().lower()
        model = values.get('LLM_MODEL') or values.get(proveedor.upper() + '_MODEL', '')
        key = credencial_proveedor(values, proveedor)
        base = values.get('LLM_BASE_URL') or (values.get('OPENAI_BASE_URL') if proveedor == 'openai' else {
            'groq':'https://api.groq.com/openai/v1',
            'openrouter':'https://openrouter.ai/api/v1',
        }.get(proveedor))
        if not model or model == "your_model_name_here":
            raise ValueError("Configura el modelo del proveedor seleccionado")
        if not key or key == "your_api_key_here":
            raise ValueError("Configura la credencial del proveedor seleccionado")
        timeout = float(values.get("LLM_TIMEOUT_SECONDS", "20"))
        attempts = int(values.get("LLM_MAX_ATTEMPTS", "2"))
        if not 0 < timeout <= 120 or not 1 <= attempts <= 3:
            raise ValueError("El timeout debe ser positivo y los intentos entre 1 y 3")
        supports_json = _parse_bool(values.get("LLM_SUPPORTS_JSON_MODE"), default=True)
        return cls(
            model,
            key,
            base,
            timeout,
            attempts,
            int(values.get("LLM_MAX_OUTPUT_TOKENS", "600")),
            supports_json,
        )


class LLMClient:
    """Único punto de llamada al modelo; admite transporte síncrono y asíncrono."""

    def __init__(self, config: LLMConfig, transport: Any | None = None, async_transport: Any | None = None):
        self.config = config
        self._concurrencia = threading.BoundedSemaphore(16)
        self._async_semaforos: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore] = (
            weakref.WeakKeyDictionary()
        )
        self._metric_lock = threading.Lock()
        self.metrics = {"calls": 0, "retries": 0, "errors": 0, "tokens": 0, "latency_seconds": 0.0}
        self._custom_sync_transport = transport is not None
        if transport is None:
            self._transport = self._crear_sdk(asincrono=False)
        else:
            self._transport = transport
        self._async_transport = async_transport

    def _crear_sdk(self, *, asincrono: bool) -> Any:
        try:
            from openai import AsyncOpenAI, OpenAI
        except ImportError as exc:
            raise LLMUnavailableError("Instala la dependencia openai") from exc
        kwargs: dict[str, Any] = {
            "api_key": self.config.api_key,
            "timeout": self.config.timeout_seconds,
            "max_retries": 0,
        }
        if self.config.base_url:
            kwargs["base_url"] = self.config.base_url
        return AsyncOpenAI(**kwargs) if asincrono else OpenAI(**kwargs)

    def _obtener_transporte_async(self) -> Any:
        if self._async_transport is not None:
            return self._async_transport
        if not self._custom_sync_transport:
            self._async_transport = self._crear_sdk(asincrono=True)
            return self._async_transport
        return self._transport

    def _semaforo_async(self) -> asyncio.Semaphore:
        loop = asyncio.get_running_loop()
        semaforo = self._async_semaforos.get(loop)
        if semaforo is None:
            semaforo = asyncio.Semaphore(16)
            self._async_semaforos[loop] = semaforo
        return semaforo

    def _sumar(self, clave: str, cantidad: float = 1) -> None:
        with self._metric_lock:
            self.metrics[clave] += cantidad

    def close(self) -> None:
        cerrar = getattr(self._transport, "close", None)
        if cerrar:
            cerrar()

    async def aclose(self) -> None:
        self.close()
        if self._async_transport is not None and self._async_transport is not self._transport:
            cerrar = getattr(self._async_transport, "close", None)
            if cerrar:
                res = cerrar()
                if inspect.isawaitable(res):
                    await res

    def _construir_kwargs(
        self,
        system: str,
        user: str,
        temperature: float,
        timeout: float,
        response_schema: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if not system.strip() or not user.strip():
            raise ValueError("Los mensajes del modelo no pueden estar vacíos")
        kwargs: dict[str, Any] = {
            "model": self.config.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": temperature,
            "timeout": timeout,
            "max_tokens": self.config.max_tokens,
        }
        if self.config.supports_json_mode:
            if response_schema is not None:
                kwargs["response_format"] = {"type": "json_schema", "json_schema": response_schema}
            else:
                kwargs["response_format"] = {"type": "json_object"}
        if self.config.reasoning_effort is not None:
            kwargs["reasoning_effort"] = self.config.reasoning_effort
        return kwargs

    def _clasificar_excepcion(self, exc: Exception, attempt: int, budget: PresupuestoLLM | None) -> float:
        self._sumar("errors")
        status = getattr(exc, "status_code", None)
        if status in (401, 403):
            raise LLMUnavailableError(
                "Credencial o permiso rechazado por el proveedor",
                permanente=True,
                categoria="autenticacion",
                status_code=status,
            ) from exc
        if status is not None and 400 <= status < 500 and status not in (408, 429):
            raise LLMUnavailableError(
                "El proveedor rechazó la solicitud",
                permanente=True,
                categoria="validacion_proveedor",
                status_code=status,
            ) from exc
        es_cuota = status == 429 or type(exc).__name__ == "RateLimitError"
        transitorio = (
            status in (408, 429)
            or (status is not None and status >= 500)
            or isinstance(exc, (ConnectionError, TimeoutError))
            or type(exc).__name__ in ("APIConnectionError", "APITimeoutError", "RateLimitError")
        )
        if not transitorio or attempt + 1 == self.config.attempts:
            categoria = "cuota_429" if es_cuota else "indisponible"
            mensaje = (
                "Cuota o límite de solicitudes (429) alcanzado en el proveedor"
                if es_cuota
                else "El proveedor no respondió"
            )
            raise LLMUnavailableError(mensaje, categoria=categoria, status_code=status) from exc
        pausa = min(0.05 * (2**attempt), 0.5)
        if status == 429:
            headers = getattr(getattr(exc, "response", None), "headers", None) or {}
            retry_after = headers.get("retry-after") or headers.get("Retry-After")
            if retry_after is not None:
                try:
                    valor = float(retry_after)
                    if valor > 0:
                        pausa = min(max(pausa, valor), 2.0)
                except ValueError:
                    pass
        if budget:
            pausa = min(pausa, max(0.0, budget.segundos - (time.perf_counter() - budget.inicio)))
        return pausa

    def _procesar_respuesta(
        self,
        response: Any,
        validator: Callable[[dict[str, Any]], Any] | None,
    ) -> dict[str, Any]:
        usage = getattr(response, "usage", None)
        self._sumar("tokens", getattr(usage, "total_tokens", 0) or 0)
        try:
            content = response.choices[0].message.content
            payload = json.loads(
                content,
                parse_constant=lambda value: (_ for _ in ()).throw(ValueError(f"Constante JSON inválida: {value}")),
            )
            if not isinstance(payload, dict):
                raise ValueError("Se esperaba un objeto JSON")
            if validator is not None:
                validator(payload)
            return payload
        except (AttributeError, IndexError, TypeError, ValueError, LLMResponseError) as exc:
            self._sumar("errors")
            raise LLMResponseError("La respuesta no cumple el formato esperado") from exc

    def chat_json(
        self,
        system: str,
        user: str,
        *,
        validator: Callable[[dict[str, Any]], Any] | None = None,
        temperature: float = 0.2,
        response_schema: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Solicita un objeto JSON estricto de forma síncrona y valida su esquema."""
        self._construir_kwargs(system, user, temperature, self.config.timeout_seconds, response_schema)
        for attempt in range(self.config.attempts):
            budget = ACTIVE_BUDGET.get()
            timeout = budget.reserve(self.config.timeout_seconds) if budget else self.config.timeout_seconds
            started = time.perf_counter()
            self._sumar("calls")
            self._sumar("retries", int(attempt > 0))
            if not self._concurrencia.acquire(timeout=timeout):
                raise LLMUnavailableError("Concurrencia del proveedor agotada")
            try:
                espera = time.perf_counter() - started
                llamada_timeout = max(0.001, timeout - espera) if espera > 0.001 else timeout
                kwargs = self._construir_kwargs(system, user, temperature, llamada_timeout, response_schema)
                response = self._transport.chat.completions.create(**kwargs)
            except Exception as exc:
                pausa = self._clasificar_excepcion(exc, attempt, budget)
                if budget and budget.cancelacion:
                    budget.cancelacion.wait(pausa)
                else:
                    time.sleep(pausa)
                continue
            finally:
                self._concurrencia.release()
                self._sumar("latency_seconds", time.perf_counter() - started)
            return self._procesar_respuesta(response, validator)
        raise LLMUnavailableError("El proveedor no respondió")

    async def achat_json(
        self,
        system: str,
        user: str,
        *,
        validator: Callable[[dict[str, Any]], Any] | None = None,
        temperature: float = 0.2,
        response_schema: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Solicita un objeto JSON estricto de forma asíncrona sin bloquear el event loop."""
        self._construir_kwargs(system, user, temperature, self.config.timeout_seconds, response_schema)
        transporte = self._obtener_transporte_async()
        semaforo = self._semaforo_async()
        for attempt in range(self.config.attempts):
            budget = ACTIVE_BUDGET.get()
            timeout = budget.reserve(self.config.timeout_seconds) if budget else self.config.timeout_seconds
            started = time.perf_counter()
            self._sumar("calls")
            self._sumar("retries", int(attempt > 0))
            try:
                await asyncio.wait_for(semaforo.acquire(), timeout=timeout)
            except TimeoutError as exc:
                raise LLMUnavailableError("Concurrencia del proveedor agotada") from exc
            try:
                espera = time.perf_counter() - started
                llamada_timeout = max(0.001, timeout - espera) if espera > 0.001 else timeout
                kwargs = self._construir_kwargs(system, user, temperature, llamada_timeout, response_schema)
                create_fn = transporte.chat.completions.create
                if inspect.iscoroutinefunction(create_fn):
                    response = await asyncio.wait_for(create_fn(**kwargs), timeout=llamada_timeout + 0.05)
                else:
                    res = await asyncio.wait_for(
                        asyncio.to_thread(create_fn, **kwargs), timeout=llamada_timeout + 0.05
                    )
                    response = await res if inspect.isawaitable(res) else res
            except Exception as exc:
                pausa = self._clasificar_excepcion(exc, attempt, budget)
                if budget and budget.cancelacion and budget.cancelacion.is_set():
                    raise LLMUnavailableError("Solicitud cancelada") from exc
                await asyncio.sleep(pausa)
                continue
            finally:
                semaforo.release()
                self._sumar("latency_seconds", time.perf_counter() - started)
            return self._procesar_respuesta(response, validator)
        raise LLMUnavailableError("El proveedor no respondió")


@dataclass
class PresupuestoLLM:
    segundos: float = 30
    max_llamadas: int = 6
    llamadas: int = 0
    inicio: float = field(default_factory=time.perf_counter)

    cancelacion: threading.Event | None = None

    def reserve(self, timeout):
        if self.cancelacion is not None and self.cancelacion.is_set():
            raise LLMUnavailableError("Solicitud cancelada")
        restante = self.segundos - (time.perf_counter() - self.inicio)
        if restante <= 0 or self.llamadas >= self.max_llamadas:
            raise LLMUnavailableError("Presupuesto global agotado")
        self.llamadas += 1
        return min(timeout, restante)


ACTIVE_BUDGET = ContextVar("presupuesto_llm", default=None)


@contextmanager
def presupuesto_llm(segundos=30, max_llamadas=6, *, presupuesto=None):
    budget = presupuesto if presupuesto is not None else PresupuestoLLM(segundos, max_llamadas)
    token = ACTIVE_BUDGET.set(budget)
    try:
        yield budget
    finally:
        ACTIVE_BUDGET.reset(token)
