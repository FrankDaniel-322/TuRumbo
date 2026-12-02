"""Selección cerrada de proveedores y modos de operación; deshabilitada para estudiantes sin aprobación."""

from __future__ import annotations

import json
import os
import re
from dataclasses import replace
from typing import Mapping
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import urlopen

from app.llm import LLMClient, LLMConfig, LLMUnavailableError, credencial_proveedor

OLLAMA_BASE_LOCAL = "http://127.0.0.1:11434/v1"
OLLAMA_TAGS_LOCAL = "http://127.0.0.1:11434/api/tags"
MODELO_OLLAMA_SUGERIDO = "qwen3:4b-instruct-2507-q4_K_M"
_HOSTS_LOOPBACK = {"127.0.0.1", "localhost", "::1"}

BASES = {
    "groq": "https://api.groq.com/openai/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "openai": "https://api.openai.com/v1",
    "bedrock": "https://bedrock-runtime.us-east-1.amazonaws.com/openai/v1",
}

MODOS_OPERACION = (
    "simulacion",
    "pruebas_sinteticas",
    "demo_controlada",
    "produccion_estudiantes",
)

REGION_AWS_RE = re.compile(r"^[a-z]{2}(?:-[a-z]+)+-\d$")
SUPERFICIES_BEDROCK = {
    "runtime": "https://bedrock-runtime.{region}.amazonaws.com/openai/v1",
    "mantle": "https://bedrock-mantle.{region}.api.aws/v1",
}


def resolver_base_proveedor(
    proveedor: str,
    values: Mapping[str, str],
    prefijo: str,
) -> str:
    """Devuelve la URL base aprobada para el proveedor y valida regiones de Bedrock."""
    if proveedor not in BASES:
        raise ValueError("Proveedor no aprobado")
    if proveedor == "bedrock":
        region = (
            values.get(prefijo + "BEDROCK_REGION")
            or values.get("AWS_REGION")
            or "us-east-1"
        ).strip()
        if not REGION_AWS_RE.fullmatch(region):
            raise ValueError("Región AWS inválida para Bedrock")
        superficie = values.get(prefijo + "BEDROCK_SURFACE", "runtime").strip().lower()
        if superficie not in SUPERFICIES_BEDROCK:
            raise ValueError("Superficie de endpoint Bedrock no permitida")
        esperada = SUPERFICIES_BEDROCK[superficie].format(region=region)
    else:
        esperada = BASES[proveedor]

    base = (values.get(prefijo + "BASE_URL") or esperada).rstrip("/")
    if base != esperada:
        raise ValueError("URL de proveedor no aprobada")
    return base


def identificar_proveedor(cliente) -> tuple[str, str]:
    """Identifica (proveedor, modelo) de un cliente LLM o simulador sin exponer claves."""
    if cliente is None:
        return "determinista", "determinista"
    ultimo = getattr(cliente, "ultimo_uso", None)
    if isinstance(ultimo, dict) and ultimo.get("proveedor") and ultimo.get("modelo"):
        return str(ultimo["proveedor"]), str(ultimo["modelo"])
    nodo = getattr(cliente, "principal", cliente)
    cfg = getattr(nodo, "config", None)
    if cfg is None:
        return "determinista", "determinista"
    modelo = str(getattr(cfg, "model", "") or "desconocido")
    base = str(getattr(cfg, "base_url", "") or "").lower()
    if "127.0.0.1:11434" in base or "localhost:11434" in base:
        return "ollama_local", modelo
    if "api.groq.com" in base:
        return "groq", modelo
    if "openrouter.ai" in base:
        return "openrouter", modelo
    if "api.openai.com" in base:
        return "openai", modelo
    if "amazonaws.com" in base or "api.aws" in base:
        return "bedrock", modelo
    if not base:
        return "simulado", modelo
    return "externo", modelo


class ClienteConAlternativa:
    def __init__(self, principal, alternativa=None):
        self.principal, self.alternativa = principal, alternativa
        self.ultimo_uso: dict[str, object] = {}

    @property
    def metrics(self):
        return {
            clave: self.principal.metrics[clave]
            + (self.alternativa.metrics[clave] if self.alternativa else 0)
            for clave in self.principal.metrics
        }

    def _kwargs_alternativa(self, kwargs: dict) -> dict:
        limpios = dict(kwargs)
        prov_alt, _ = identificar_proveedor(self.alternativa)
        if prov_alt not in ("groq", "ollama_local"):
            limpios.pop("response_schema", None)
        return limpios

    def _registrar_uso(self, cliente, *, es_alternativa: bool, motivo: str | None = None) -> None:
        prov, mod = identificar_proveedor(cliente)
        self.ultimo_uso = {
            "proveedor": prov,
            "modelo": mod,
            "es_alternativa": es_alternativa,
            "motivo_fallback": motivo,
        }

    def chat_json(self, *args, **kwargs):
        try:
            res = self.principal.chat_json(*args, **kwargs)
            self._registrar_uso(self.principal, es_alternativa=False)
            return res
        except LLMUnavailableError as exc:
            if self.alternativa is None or exc.permanente:
                raise
            res = self.alternativa.chat_json(*args, **self._kwargs_alternativa(kwargs))
            self._registrar_uso(self.alternativa, es_alternativa=True, motivo="principal_no_disponible")
            return res

    async def achat_json(self, *args, **kwargs):
        try:
            res = await self.principal.achat_json(*args, **kwargs)
            self._registrar_uso(self.principal, es_alternativa=False)
            return res
        except LLMUnavailableError as exc:
            if self.alternativa is None or exc.permanente:
                raise
            res = await self.alternativa.achat_json(*args, **self._kwargs_alternativa(kwargs))
            self._registrar_uso(self.alternativa, es_alternativa=True, motivo="principal_no_disponible")
            return res

    def close(self):
        self.principal.close()
        if self.alternativa:
            self.alternativa.close()

    async def aclose(self):
        await self.principal.aclose()
        if self.alternativa:
            await self.alternativa.aclose()


def _validar_modo_operacion(values: Mapping[str, str], proveedor: str) -> str:
    aprobado_externo = values.get("LLM_EXTERNAL_APPROVED", "").strip().lower() == "true"
    modo_por_defecto = "pruebas_sinteticas" if aprobado_externo else "simulacion"
    modo = values.get("LLM_OPERATION_MODE", modo_por_defecto).strip().lower()
    if modo not in MODOS_OPERACION:
        raise ValueError("Modo de operación LLM no permitido")
    if modo == "simulacion" or not aprobado_externo:
        raise ValueError("No hay aprobación para un proveedor externo")
    if modo == "produccion_estudiantes":
        if values.get("LLM_STUDENT_PRODUCTION_APPROVED", "").strip().lower() != "true":
            raise ValueError("Proveedores externos deshabilitados para estudiantes reales hasta confirmar elegibilidad")
        elegibles = json.loads(values.get("LLM_STUDENT_ELIGIBLE_PROVIDERS", "[]"))
        if not isinstance(elegibles, list) or proveedor not in elegibles:
            raise ValueError("Proveedor no confirmado como elegible para estudiantes reales")
    return modo


def crear_cliente_aprobado(env=None, *, fabrica=LLMClient):
    """El flag registra aprobación operativa; no reemplaza la revisión contractual."""
    values = os.environ if env is None else env
    if values.get("LLM_EXTERNAL_APPROVED", "").strip().lower() != "true":
        raise ValueError("No hay aprobación para un proveedor externo")
    permitidos = json.loads(values.get("LLM_APPROVED_MODELS", "{}"))
    if not isinstance(permitidos, dict):
        raise ValueError("La lista aprobada debe ser un mapa proveedor a lista de modelos")
    capacidades = json.loads(values.get("LLM_MODEL_CAPABILITIES", "{}"))
    if not isinstance(capacidades, dict):
        raise ValueError("LLM_MODEL_CAPABILITIES debe ser un objeto JSON")

    config = LLMConfig.from_env(values)

    def construir(prefijo: str) -> LLMConfig:
        proveedor = values.get(prefijo + "PROVIDER", "").strip().lower()
        _validar_modo_operacion(values, proveedor)
        modelo = values.get(prefijo + "MODEL") or values.get(proveedor.upper() + '_MODEL', '')
        clave = credencial_proveedor(values, proveedor, prefijo)
        aprobados = permitidos.get(proveedor, [])
        if proveedor not in BASES or not isinstance(aprobados, list) or modelo not in aprobados or not clave:
            raise ValueError("Proveedor o modelo no aprobado, o credencial ausente")
        base = resolver_base_proveedor(proveedor, values, prefijo)
        cap_modelo = capacidades.get(modelo, {})
        supports_json = config.supports_json_mode
        reasoning_effort = config.reasoning_effort
        if isinstance(cap_modelo, dict):
            if "supports_json_mode" in cap_modelo:
                supports_json = bool(cap_modelo["supports_json_mode"])
            if "reasoning_effort" in cap_modelo:
                effort = cap_modelo["reasoning_effort"]
                reasoning_effort = str(effort).strip() if effort else None
        return replace(
            config,
            model=modelo,
            api_key=clave,
            base_url=base,
            supports_json_mode=supports_json,
            reasoning_effort=reasoning_effort,
        )

    # Validar ambos destinos antes de construir cualquier transporte.
    principal = construir("LLM_")
    alternativa = construir("LLM_FALLBACK_") if values.get("LLM_FALLBACK_PROVIDER") else None
    return ClienteConAlternativa(fabrica(principal), fabrica(alternativa) if alternativa else None)


def crear_cliente_para_agente(agente, env=None, *, fabrica=LLMClient):
    """Selección independiente; conserva aprobaciones globales y no lee archivos."""
    if agente not in ('entrevistador','analista','explicador','verificador','aclaraciones'):
        raise ValueError('Agente no permitido')
    origen=os.environ if env is None else env
    values=dict(origen)
    prefijo='LLM_'+agente.upper()+'_'
    proveedor=origen.get(prefijo+'PROVIDER')
    if proveedor and proveedor!=origen.get('LLM_PROVIDER'):
        for campo in ('API_KEY','BASE_URL','MODEL'):
            values.pop('LLM_'+campo,None)
    for campo in ('PROVIDER','MODEL','BASE_URL','API_KEY','SUPPORTS_JSON_MODE','MAX_OUTPUT_TOKENS','TIMEOUT_SECONDS'):
        if (origen.get(prefijo + campo) or '').strip():
            values['LLM_'+campo]=origen[prefijo+campo]
    # Conserva respaldo global solo si el agente mantiene el proveedor principal y no define otro explícito.
    cambio_proveedor = bool(proveedor and proveedor != origen.get('LLM_PROVIDER'))
    fallback_agente = bool((origen.get(prefijo + 'FALLBACK_PROVIDER') or '').strip())
    for campo in ('PROVIDER','MODEL','BASE_URL','API_KEY'):
        if cambio_proveedor or fallback_agente:
            values.pop('LLM_FALLBACK_'+campo,None)
        if (origen.get(prefijo + 'FALLBACK_' + campo) or '').strip():
            values['LLM_FALLBACK_'+campo]=origen[prefijo+'FALLBACK_'+campo]
    return crear_cliente_aprobado(values,fabrica=fabrica)


def _validar_loopback_ollama(url: str) -> str:
    limpia = (url or "").strip().rstrip("/")
    parsed = urlparse(limpia)
    if parsed.scheme != "http" or parsed.hostname not in _HOSTS_LOOPBACK:
        raise ValueError("Ollama local solo permite URLs HTTP en loopback (localhost/127.0.0.1)")
    return limpia


def inspeccionar_ollama_local(
    base_url: str = OLLAMA_BASE_LOCAL,
    *,
    timeout_seconds: float = 2.0,
) -> dict:
    """Consulta modelos ya instalados en Ollama local sin descargar nada ni usar red externa."""
    base_limpia = _validar_loopback_ollama(base_url)
    raiz = base_limpia[:-3] if base_limpia.endswith("/v1") else base_limpia
    try:
        with urlopen(f"{raiz}/api/tags", timeout=timeout_seconds) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        modelos = [
            m.get("name", "")
            for m in payload.get("models", [])
            if isinstance(m, dict) and m.get("name")
        ]
        return {
            "disponible": True,
            "base_url": base_limpia,
            "modelos": modelos,
            "modelo_sugerido": MODELO_OLLAMA_SUGERIDO if MODELO_OLLAMA_SUGERIDO in modelos else (modelos[0] if modelos else None),
            "detalle": "Servicio local Ollama accesible",
        }
    except (OSError, URLError, HTTPError, ValueError, json.JSONDecodeError):
        return {
            "disponible": False,
            "base_url": base_limpia,
            "modelos": [],
            "modelo_sugerido": None,
            "detalle": "Servicio Ollama local inactivo o inaccesible en loopback",
        }


def crear_cliente_ollama_local(
    modelo: str = MODELO_OLLAMA_SUGERIDO,
    base_url: str = OLLAMA_BASE_LOCAL,
    *,
    timeout_seconds: float = 90.0,
    max_tokens: int = 1200,
    supports_json_mode: bool = True,
    fabrica=LLMClient,
):
    """Construye un cliente OpenAI-compatible exclusivamente contra Ollama en loopback."""
    base_limpia = _validar_loopback_ollama(base_url)
    if not (modelo or "").strip():
        raise ValueError("Indica un modelo local ya presente en Ollama")
    config = LLMConfig(
        model=modelo.strip(),
        api_key="ollama-local",
        base_url=base_limpia,
        timeout_seconds=timeout_seconds,
        attempts=2,
        max_tokens=max_tokens,
        supports_json_mode=supports_json_mode,
    )
    return fabrica(config)


MODOS_IA_HTTP = ("determinista", "ollama_local", "externo_sintetico")
PROVEEDORES_EXTERNOS_CONFIGURABLES = ("groq", "openrouter", "openai")
MODELOS_GROQ_DEMO = (
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
    "qwen/qwen3.8-27b",
)
MODELOS_OPENROUTER_GRATUITOS_DEMO = (
    "baidu/ernie-5.5-flash-preview:free",
    "recursive/flint-v1.0:free",
    "nvidia/nemotron-3.5-super-vl:free",
    "openrouter/free",
)


def estado_proveedores_env(values: Mapping[str, str]) -> dict:
    """Resumen no secreto de disponibilidad de credenciales y modos configurables."""
    credenciales = {
        prov: bool((values.get(f"{prov.upper()}_API_KEY") or "").strip())
        for prov in PROVEEDORES_EXTERNOS_CONFIGURABLES
    }
    return {
        "credenciales_presentes": {
            **credenciales,
            "langsmith": bool((values.get("LANGSMITH_API_KEY") or "").strip()),
        },
        "aprobacion_externa": values.get("LLM_EXTERNAL_APPROVED", "false").strip().lower() == "true",
        "tracing_deshabilitado": all(
            values.get(k, "false").strip().lower() == "false"
            for k in ("LANGSMITH_TRACING", "LANGCHAIN_TRACING_V2")
        ),
        "estudiantes_deshabilitados": values.get("LLM_STUDENT_PRODUCTION_APPROVED", "false").strip().lower() == "false",
    }


def crear_cliente_externo_configurado(
    proveedor: str | None = None,
    *,
    env: Mapping[str, str] | None = None,
    modelo: str | None = None,
    solo_sintetico: bool = True,
    fabrica=LLMClient,
):
    """Construye un cliente externo aprobado (Groq/OpenRouter/OpenAI) reutilizando crear_cliente_aprobado."""
    values = dict(os.environ if env is None else env)
    destino = (proveedor or values.get("LLM_PROVIDER") or "").strip().lower()
    if destino not in PROVEEDORES_EXTERNOS_CONFIGURABLES:
        raise ValueError("Proveedor externo configurable debe ser groq, openrouter u openai")
    if solo_sintetico and values.get("LLM_OPERATION_MODE", "").strip().lower() == "produccion_estudiantes":
        raise ValueError("Los proveedores externos están bloqueados fuera de pruebas sintéticas")
    values["LLM_PROVIDER"] = destino
    if modelo:
        values["LLM_MODEL"] = modelo.strip()
        values[f"{destino.upper()}_MODEL"] = modelo.strip()
    if values.get("LLM_EXTERNAL_APPROVED", "").strip().lower() != "true":
        raise ValueError("No hay aprobación para un proveedor externo")
    return crear_cliente_aprobado(values, fabrica=fabrica)


def combinar_entorno_externo_seguro(
    ruta_env,
    *,
    overrides: Mapping[str, str] | None = None,
) -> dict[str, str]:
    """Combina backend/.env en memoria sin imprimir valores ni heredar tracing o modo estudiantes."""
    import io
    from pathlib import Path
    from dotenv import dotenv_values

    valores: dict[str, str] = {}
    ruta = Path(ruta_env)
    if ruta.exists():
        crudo = dotenv_values(stream=io.StringIO(ruta.read_text(encoding="utf-8-sig")), interpolate=False)
        valores.update({k: v for k, v in crudo.items() if v is not None})
    for k, v in (overrides if overrides is not None else os.environ).items():
        if v is not None:
            valores[k] = v
    valores["LANGSMITH_TRACING"] = "false"
    valores["LANGCHAIN_TRACING_V2"] = "false"
    if (valores.get("LLM_OPERATION_MODE") or "").strip().lower() == "produccion_estudiantes":
        raise ValueError("Proveedores externos prohibidos para estudiantes reales")
    if (valores.get("LLM_STUDENT_PRODUCTION_APPROVED") or "").strip().lower() == "true":
        raise ValueError("Producción externa con estudiantes no autorizada")
    valores.setdefault("LLM_OPERATION_MODE", "pruebas_sinteticas")
    valores["LLM_STUDENT_PRODUCTION_APPROVED"] = "false"
    valores["LLM_STUDENT_ELIGIBLE_PROVIDERS"] = "[]"
    return valores


def configurar_groq_openrouter_sintetico(
    values: Mapping[str, str],
    *,
    autorizar: bool = False,
    modelo_groq_rapido: str = "openai/gpt-oss-120b",
    modelo_groq_ligero: str = "openai/gpt-oss-20b",
    modelo_groq_redaccion: str = "openai/gpt-oss-120b",
    modelo_openrouter_respaldo: str = "baidu/ernie-5.5-flash-preview:free",
    incluir_openrouter: bool = True,
) -> dict[str, str]:
    """Completa configuración sintética Groq + respaldo OpenRouter gratuito sin modificar .env ni habilitar estudiantes."""
    if not autorizar:
        raise ValueError("La configuración externa sintética requiere autorización explícita")
    res = dict(values)
    if (res.get("LLM_OPERATION_MODE") or "").strip().lower() == "produccion_estudiantes":
        raise ValueError("Proveedores externos prohibidos para estudiantes reales")
    if (res.get("LLM_STUDENT_PRODUCTION_APPROVED") or "").strip().lower() == "true":
        raise ValueError("Producción externa con estudiantes no autorizada")

    res["LANGSMITH_TRACING"] = "false"
    res["LANGCHAIN_TRACING_V2"] = "false"
    res["LLM_STUDENT_PRODUCTION_APPROVED"] = "false"
    res["LLM_STUDENT_ELIGIBLE_PROVIDERS"] = "[]"
    res["LLM_OPERATION_MODE"] = "pruebas_sinteticas"
    res["LLM_EXTERNAL_APPROVED"] = "true"

    if not (res.get("LLM_PROVIDER") or "").strip():
        res["LLM_PROVIDER"] = "groq"
    if not (res.get("GROQ_MODEL") or "").strip():
        res["GROQ_MODEL"] = modelo_groq_rapido
    if not (res.get("LLM_MODEL") or "").strip():
        res["LLM_MODEL"] = res["GROQ_MODEL"] if res["LLM_PROVIDER"].strip().lower() == "groq" else modelo_groq_rapido

    defaults_agente = {
        "LLM_ENTREVISTADOR_MODEL": modelo_groq_rapido,
        "LLM_ANALISTA_MODEL": modelo_groq_ligero,
        "LLM_EXPLICADOR_MODEL": modelo_groq_redaccion,
        "LLM_VERIFICADOR_MODEL": modelo_groq_ligero,
    }
    for clave, valor in defaults_agente.items():
        if not (res.get(clave) or "").strip():
            res[clave] = valor

    permitidos_actual = json.loads(res.get("LLM_APPROVED_MODELS") or "{}")
    if not isinstance(permitidos_actual, dict):
        permitidos_actual = {}
    for prov, base_modelos in (
        ("groq", list(MODELOS_GROQ_DEMO)),
        ("openrouter", list(MODELOS_OPENROUTER_GRATUITOS_DEMO)),
    ):
        lista = [m for m in (permitidos_actual.get(prov) or []) if isinstance(m, str) and m.strip()]
        for m in base_modelos:
            if m not in lista:
                lista.append(m)
        permitidos_actual[prov] = lista
    res["LLM_APPROVED_MODELS"] = json.dumps(permitidos_actual, ensure_ascii=False)

    caps_actual = json.loads(res.get("LLM_MODEL_CAPABILITIES") or "{}")
    if not isinstance(caps_actual, dict):
        caps_actual = {}
    caps_actual.setdefault("nvidia/nemotron-3.5-super-vl:free", {"supports_json_mode": False})
    caps_actual.setdefault("openai/gpt-oss-120b", {"reasoning_effort": "low"})
    caps_actual.setdefault("openai/gpt-oss-20b", {"reasoning_effort": "low"})
    res["LLM_MODEL_CAPABILITIES"] = json.dumps(caps_actual, ensure_ascii=False)

    if incluir_openrouter and (res.get("OPENROUTER_API_KEY") or "").strip() and not (res.get("LLM_FALLBACK_PROVIDER") or "").strip():
        res["LLM_FALLBACK_PROVIDER"] = "openrouter"
        if not (res.get("OPENROUTER_MODEL") or "").strip():
            res["OPENROUTER_MODEL"] = modelo_openrouter_respaldo
        if not (res.get("LLM_FALLBACK_MODEL") or "").strip():
            res["LLM_FALLBACK_MODEL"] = res["OPENROUTER_MODEL"]

    if (res.get("LLM_FALLBACK_PROVIDER") or "").strip() and res.get("LLM_MAX_ATTEMPTS", "").strip() in ("", "2"):
        res["LLM_MAX_ATTEMPTS"] = "1"
    if not (res.get("LLM_MAX_OUTPUT_TOKENS") or "").strip() or int(res.get("LLM_MAX_OUTPUT_TOKENS", "600")) < 1500:
        res["LLM_MAX_OUTPUT_TOKENS"] = "1500"
    if not (res.get("LLM_GLOBAL_MAX_CALLS") or "").strip() or int(res.get("LLM_GLOBAL_MAX_CALLS", "6")) < 8:
        res["LLM_GLOBAL_MAX_CALLS"] = "8"
    return res
