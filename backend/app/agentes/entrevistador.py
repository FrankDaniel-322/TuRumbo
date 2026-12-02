"""Interpreta texto libre, intenciones, dudas, actividades no reconocidas y cambios de opinión."""

from __future__ import annotations

from contextvars import ContextVar
import json
import re
from pathlib import Path
from typing import Any, Iterable

from app.llm import LLMClient, LLMResponseError, LLMUnavailableError
from app.modelos import PATRON_ID_PREGUNTA
from app.proveedores import identificar_proveedor
from app.seguridad import necesita_apoyo, validar_texto
from app.vocabulario import Vocabulario, normalizar

_TRAZA_REACCION_ACTUAL: ContextVar[dict[str, Any] | None] = ContextVar("turumbo_traza_reaccion", default=None)

ESQUEMA_REACCION_JSON = {
    "name": "respuesta_reaccion_rumbo",
    "strict": True,
    "schema": {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "frase": {"type": "string"},
            "etiquetas": {"type": "array", "items": {"type": "string"}},
            "alerta_bienestar": {"type": "boolean"},
        },
        "required": ["frase", "etiquetas", "alerta_bienestar"],
    },
}


def abrir_traza_reaccion() -> tuple[dict[str, Any], Any]:
    """Abre un contenedor por petición compartible a través de contextvars en async/LangGraph."""
    slot: dict[str, Any] = {}
    token = _TRAZA_REACCION_ACTUAL.set(slot)
    return slot, token


def cerrar_traza_reaccion(token: Any) -> None:
    """Restaura la traza de reacción al finalizar la petición."""
    _TRAZA_REACCION_ACTUAL.reset(token)


def _registrar_traza_reaccion(datos: dict[str, Any]) -> None:
    slot = _TRAZA_REACCION_ACTUAL.get()
    if slot is not None:
        slot.update(datos)
    else:
        _TRAZA_REACCION_ACTUAL.set(dict(datos))


def ultima_traza_reaccion() -> dict[str, Any] | None:
    """Devuelve la traza del último turno de reacción en este contexto de ejecución."""
    traza = _TRAZA_REACCION_ACTUAL.get()
    return dict(traza) if traza is not None else None

DIR_PROMPTS = Path(__file__).resolve().parents[1] / "prompts"
PROMPT = DIR_PROMPTS / "entrevistador.txt"
PROMPT_IDENTIDAD = DIR_PROMPTS / "rumbo_identidad.txt"
PROMPT_CONVERSACION = DIR_PROMPTS / "conversacion.txt"

APOYO = (
    "Gracias por contarlo. Habla con una persona adulta de confianza o con el "
    "personal de apoyo de tu colegio. Si estás en peligro ahora, busca ayuda presencial inmediata."
)
NEUTRAL = "Gracias por compartirlo. Sigamos explorando lo que te interesa."

INTENCIONES_CONVERSACION = (
    "responder",
    "respuesta_parcial",
    "solicitar_explicacion",
    "incertidumbre",
    "cambiar_opinion",
    "rechazar",
    "desvio",
    "omitir",
)

ESQUEMA_CONVERSACION_JSON = {
    "name": "respuesta_conversacion_rumbo",
    "strict": True,
    "schema": {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "intencion": {"type": "string", "enum": list(INTENCIONES_CONVERSACION)},
            "actividades_declaradas": {"type": "array", "items": {"type": "string"}},
            "etiquetas": {"type": "array", "items": {"type": "string"}},
            "retirar_etiquetas": {"type": "array", "items": {"type": "string"}},
            "requiere_conservar_turno": {"type": "boolean"},
            "profundizar": {"type": "boolean"},
            "frase": {"type": "string"},
            "respuesta_duda": {"type": "string"},
            "transicion": {"type": "string"},
            "reformulacion": {"type": "string"},
            "redaccion_id": {"type": "string"},
            "alerta_bienestar": {"type": "boolean"},
        },
        "required": [
            "intencion",
            "actividades_declaradas",
            "etiquetas",
            "retirar_etiquetas",
            "requiere_conservar_turno",
            "profundizar",
            "frase",
            "respuesta_duda",
            "transicion",
            "reformulacion",
            "redaccion_id",
            "alerta_bienestar",
        ],
    },
}

REACCION_INSEGURA = re.compile(
    r"\b(?:suicid\w*|matar\w*|idiota|est[uú]pid\w*|in[uú]til|"
    r"diagn[oó]stic\w*|debes estudiar|tienes que estudiar)\b",
    re.IGNORECASE,
)

# Bloquea afirmaciones de identidad y pedidos de datos personales sin suprimir frases neutras legítimas.
ASERCION_IDENTIDAD = re.compile(
    r"\beres\s+(?:un|una|el|la|genio|talentoso|incapaz|in[uú]til|tont[oa]|brillante|mal[oa]|buen[oa]|ideal)\b"
    r"|\btu\s+(?:familia|ciudad|colegio)\b"
    r"|\b(?:dime|cuentame|indica tu|comparte tu|cual es tu|como te llamas)\b",
    re.IGNORECASE,
)
_PEDIDO_DATO_PERSONAL_REFORMULACION = re.compile(
    r"\beres\s+(?:un|una|el|la|genio|talentoso|incapaz|in[uú]til|tont[oa]|brillante|mal[oa]|buen[oa]|ideal)\b"
    r"|\b(?:dime|cuentame|indica|comparte|cual es)\s+tu\s+(?:nombre|apellido|edad|direccion|colegio|ciudad|telefono|correo|familia|dni)\b"
    r"|\bcomo te llamas\b",
    re.IGNORECASE,
)

PROHIBIDO_DUDA = re.compile(
    r"garantiz|exito asegurado|debes estudiar|tienes que estudiar|diagnostic|"
    r"para hombres|para mujeres|para varones|para chicos|para chicas|"
    r"por ser pobre|sin recursos no puedes|no tienes capacidad|no hay futuro|"
    r"no sirves|tu destino|sueldo|salario|dinero facil|trabajo asegurado|"
    r"trabajo al instante|vas a ganar|pension|universidad de|universidad nacional|"
    r"instituto de|instituto superior"
)

_RESPUESTAS_DUDA_VERIFICADAS = {
    "tecnica_vs_universitaria": (
        "Una carrera técnica prioriza formación práctica aplicada para insertarse pronto al trabajo; "
        "una carrera universitaria profundiza base teórica, investigación y otorga grado académico."
    ),
    "como_funciona": (
        "La pregunta busca conocer qué actividades cotidianas te llaman la atención para explorar opciones educativas; no es un examen ni decide por ti."
    ),
    "aclaracion_ambigua": (
        "Si aún dudas o ninguna alternativa encaja del todo, cuéntame qué actividad cotidiana disfrutas más en ese momento o elige la más cercana; también puedes omitirla."
    ),
}

_FRASES_RESPALDO = (
    "Gracias por compartirlo; cada pista ayuda a afinar mejor tus alternativas.",
    "Buen dato para tener en cuenta mientras seguimos explorando tus intereses.",
    "Anotado con calma; vamos viendo qué actividades conectan más contigo.",
    "Qué útil saber cómo ves esto; continuemos descubriendo opciones a tu ritmo.",
    "Tomamos en cuenta lo que compartes para orientar mejor la búsqueda final.",
    "Cada respuesta suma contexto valioso sin comprometerte a una sola ruta.",
    "Gracias por contarlo de forma directa; seguimos avanzando paso a paso.",
    "Ya falta poco del recorrido; continuemos explorando con tranquilidad.",
)

_TRANSICIONES_RESPALDO = (
    "Veamos qué te parece la siguiente situación.",
    "Pasemos a otra pregunta para seguir conociendo tus preferencias.",
    "Continuemos con el siguiente escenario del recorrido.",
    "Exploremos ahora otro aspecto de cómo te gusta aprender o trabajar.",
    "Seguimos con la próxima pregunta para completar tu panorama.",
    "Avancemos un paso más para descubrir nuevas pistas.",
    "Veamos cómo te sientes frente a esta siguiente alternativa.",
    "Casi terminamos; revisemos esta última parte a tu ritmo.",
)

_PATRON_TECNICA = re.compile(r"\bt[eé]cnic\w*", re.IGNORECASE)
_PATRON_UNI = re.compile(r"\buniversi\w*", re.IGNORECASE)
_PATRON_PREGUNTA_CONCEPTUAL = re.compile(
    r"\b(?:diferencia|convalidar|conviene|qu[eé]\s+es|c[oó]mo\s+funciona|a\s+qu[eé]\s+te\s+refieres|"
    r"qu[eé]\s+significa|qu[eé]\s+quiere\s+decir|no\s+entiendo|a\s+qu[eé]\s+se\s+refiere)\b",
    re.IGNORECASE,
)
_PATRON_DESVIO = re.compile(
    r"^(?:hola|holi|ola|buenas|buenos\s+d[ií]as|buenas\s+tardes|buenas\s+noches|qu[eé]\s+tal|c[oó]mo\s+est[aá]s)"
    r"(?:[\s,!.]*(?:hola|holi|ola|buenas|qu[eé]\s+tal|c[oó]mo\s+est[aá]s))*[!.\s]*$|"
    r"\b(?:guerra del pac[ií]fico|tarea de |resum\w*\b|partido de f[uú]tbol|almuerzo|me distraje|"
    r"qu[eé]\s+hora\s+es|cu[eé]ntame\s+un\s+chiste|capital\s+de|tengo\s+sue[ñn]o|tengo\s+hambre)\b",
    re.IGNORECASE,
)
_PATRON_PARCIAL = re.compile(
    r"\b(?:algo\s+(?:de|con)|un\s+poco\s+de|a\s+medias|pero\s+no\s+s[eé]\s+si)\b",
    re.IGNORECASE,
)
_PATRON_INCERTIDUMBRE = re.compile(
    r"\b(?:no\s+s[eé]|depende|tal\s+vez|quiz[aá]s?|no\s+estoy\s+segur[oa]|cualquiera|varias?\s+cosas|lo\s+que\s+sea|ningun[ao]|ni\s+idea|no\s+me\s+convence)\b",
    re.IGNORECASE,
)
_PATRON_OMITIR = re.compile(
    r"\b(?:prefiero\s+(?:saltar|pasar|omitir)|siguiente\s+pregunta|saltar\s+esta|pas[aá]la|s[aá]ltala|omitir\s+esta|deja\s+esta)\b",
    re.IGNORECASE,
)
_PATRON_YA_RESPONDIO = re.compile(
    r"\b(?:ya\s+(?:te\s+|lo\s+|la\s+)?(?:respond[ií]|contest[eé]|dije)|eso\s+ya\s+lo\s+dije)\b",
    re.IGNORECASE,
)
_PATRON_RETIRO_OPINION = re.compile(
    r"\b(?:ya\s+no\s+me\s+(?:interesa|gusta|llama)|mejor\s+(?:saca|quita|dejo|deja)|cambi[eé]\s+de\s+opini[oó]n|"
    r"me\s+arrepent[ií]|dejo\s+lo\s+de|no\s+quiero\s+lo\s+de|quita\s+lo\s+de|saca\s+lo\s+de)\b",
    re.IGNORECASE,
)


def _indice_pregunta(pregunta_id: str) -> int:
    pid = pregunta_id or ""
    if re.fullmatch(r"e[1-8]", pid):
        return int(pid[1:]) - 1
    if re.fullmatch(r"a[1-5]", pid):
        return int(pid[1:]) - 1
    if pid.startswith("b1_"):
        return 5
    if pid.startswith("b2_"):
        return 6
    if re.fullmatch(r"c[1-4]", pid):
        return 7
    return 0


def _detectar_duda_local(texto: str) -> str | None:
    if not texto:
        return None
    if _PATRON_TECNICA.search(texto) and _PATRON_UNI.search(texto):
        return _RESPUESTAS_DUDA_VERIFICADAS["tecnica_vs_universitaria"]
    if _PATRON_PREGUNTA_CONCEPTUAL.search(texto) or "?" in texto or "¿" in texto:
        if _PATRON_TECNICA.search(texto) or _PATRON_UNI.search(texto):
            return _RESPUESTAS_DUDA_VERIFICADAS["tecnica_vs_universitaria"]
        return _RESPUESTAS_DUDA_VERIFICADAS["como_funciona"]
    return None


def _clasificar_intencion_local(texto: str, opciones: list[str]) -> tuple[str, str]:
    duda = _detectar_duda_local(texto)
    if duda and not opciones:
        return "solicitar_explicacion", duda
    if texto and _PATRON_OMITIR.search(texto) and not opciones:
        return "omitir", ""
    if texto and _PATRON_DESVIO.search(texto) and not opciones:
        return "desvio", ""
    if texto and _PATRON_PARCIAL.search(texto) and not opciones:
        return "respuesta_parcial", ""
    if texto and _PATRON_INCERTIDUMBRE.search(texto) and not opciones:
        return "incertidumbre", _RESPUESTAS_DUDA_VERIFICADAS["aclaracion_ambigua"]
    return ("responder" if (opciones or texto.strip()) else "incertidumbre"), ""


_PATRON_NEGACION_HABILIDAD = re.compile(
    r"(?i)^\s*(?:todav[ií]a\s+|a[uú]n\s+|pero\s+)?(?:no\s+s[eé]|nunca\s+(?:hice|arm[eé]|tuve)|"
    r"no\s+he\s+(?:hecho|armado|probado)|sin\s+experiencia\s+en)\b"
)


def _es_endpoint_ollama_local(llm: Any) -> bool:
    nodo = getattr(llm, "principal", llm)
    cfg = getattr(nodo, "config", None)
    base = str(getattr(cfg, "base_url", "") or "").lower()
    return ("127.0.0.1:11434" in base or "localhost:11434" in base) and bool(
        getattr(cfg, "supports_json_mode", True)
    )


def _soporta_json_schema_estricto(llm: Any) -> bool:
    if _es_endpoint_ollama_local(llm):
        return True
    nodo = getattr(llm, "principal", llm)
    cfg = getattr(nodo, "config", None)
    base = str(getattr(cfg, "base_url", "") or "").lower()
    return "api.groq.com" in base and bool(getattr(cfg, "supports_json_mode", True))


class Entrevistador:
    def __init__(
        self,
        llm: LLMClient,
        etiquetas_permitidas: Iterable[str],
        *,
        vocabulario: Vocabulario | None = None,
    ):
        self.llm = llm
        self.prompt = PROMPT.read_text(encoding="utf-8")
        self.etiquetas_permitidas = frozenset(etiquetas_permitidas)
        self._vocabulario = vocabulario
        if not self.etiquetas_permitidas:
            raise ValueError("Se requiere el vocabulario acordado con Backend y Frontend")

    def _preparar(
        self,
        pregunta_id: str,
        texto_libre: str,
        *,
        prompt_sistema: str | None = None,
        instrucciones_adicionales: str | None = None,
    ) -> tuple[dict | None, str, str]:
        if not re.fullmatch(PATRON_ID_PREGUNTA, pregunta_id):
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
            prompt += "\nInstrucciones de análisis de texto libre:\n" + instrucciones_adicionales
        # El contrato y el vocabulario permanecen aun si Studio cambia la plantilla.
        if prompt_sistema is not None or instrucciones_adicionales is not None:
            prompt += (
                "\nDevuelve SOLO JSON con frase (máximo 180 caracteres), etiquetas y "
                "alerta_bienestar booleana. Etiquetas permitidas: "
                + json.dumps(sorted(self.etiquetas_permitidas), ensure_ascii=False)
            )
        user_msg = json.dumps({"pregunta_id": pregunta_id, "texto_libre": texto_libre}, ensure_ascii=False)
        return None, prompt, user_msg

    @staticmethod
    def _finalizar(payload: dict, *, incluir_detalle: bool = False) -> tuple[dict, str]:
        if payload["alerta_bienestar"]:
            base = {"frase": APOYO, "etiquetas": [], "alerta_bienestar": True}
            if incluir_detalle:
                return {**base, "retirar_etiquetas": [], "intencion": "responder"}, "llm"
            return base, "llm"
        frase = payload["frase"].strip()
        origen = "llm"
        if "?" in frase or "¿" in frase or re.search(r"\d", frase) or REACCION_INSEGURA.search(frase):
            frase = NEUTRAL
            origen = "respaldo"
        resultado: dict[str, Any] = {
            "frase": frase,
            "etiquetas": list(payload["etiquetas"]),
            "alerta_bienestar": False,
        }
        if incluir_detalle:
            resultado["retirar_etiquetas"] = list(payload.get("retirar_etiquetas", []))
            resultado["intencion"] = payload.get("intencion", "responder")
        return resultado, origen

    def _validar_reaccion_flexible(self, payload: dict) -> None:
        claves = set(payload)
        permitidas_v1 = {"frase", "etiquetas", "alerta_bienestar"}
        permitidas_v2 = permitidas_v1 | {"retirar_etiquetas", "intencion"}
        if claves != permitidas_v1 and not (permitidas_v1 <= claves <= permitidas_v2):
            raise LLMResponseError("Campos inesperados en la reacción")
        self._validar({k: payload[k] for k in permitidas_v1})
        if "retirar_etiquetas" in payload:
            ret = payload["retirar_etiquetas"]
            if (
                not isinstance(ret, list)
                or len(ret) > 5
                or any(not isinstance(t, str) or t not in self.etiquetas_permitidas for t in ret)
                or len(ret) != len(set(ret))
                or set(ret) & set(payload["etiquetas"])
            ):
                raise LLMResponseError("Etiquetas retiradas inválidas")
        if "intencion" in payload and payload["intencion"] not in INTENCIONES_CONVERSACION:
            raise LLMResponseError("Intención desconocida")

    def _origen_no_llm(self) -> str:
        return "determinista" if type(self.llm).__name__ == "InterpreteLocal" else "llm"

    def reaccionar(
        self,
        pregunta_id: str,
        texto_libre: str,
        *,
        prompt_sistema: str | None = None,
        instrucciones_adicionales: str | None = None,
        incluir_detalle: bool = False,
    ) -> dict:
        alerta, prompt, user_msg = self._preparar(
            pregunta_id,
            texto_libre,
            prompt_sistema=prompt_sistema,
            instrucciones_adicionales=instrucciones_adicionales,
        )
        if alerta is not None:
            _registrar_traza_reaccion({"pregunta_id": pregunta_id, "origen": "determinista", "alerta_bienestar": True})
            if incluir_detalle:
                return {**alerta, "retirar_etiquetas": [], "intencion": "responder"}
            return alerta
        schema_arg = ESQUEMA_REACCION_JSON if (_soporta_json_schema_estricto(self.llm) and not incluir_detalle) else None
        valido_previo = {"error_validacion": False}

        def validar(payload):
            try:
                self._validar_reaccion_flexible(payload)
            except Exception:
                valido_previo["error_validacion"] = True
                raise

        kwargs: dict[str, Any] = {"validator": validar, "temperature": 0.3}
        if schema_arg is not None:
            kwargs["response_schema"] = schema_arg
        try:
            try:
                payload = self.llm.chat_json(prompt, user_msg, **kwargs)
            except (LLMResponseError, LLMUnavailableError) as exc:
                rechazo_esquema = isinstance(exc, LLMResponseError) or bool(getattr(exc, "permanente", False))
                if schema_arg is not None and not valido_previo["error_validacion"] and rechazo_esquema:
                    kwargs.pop("response_schema", None)
                    payload = self.llm.chat_json(prompt, user_msg, **kwargs)
                else:
                    raise
        except LLMUnavailableError:
            _registrar_traza_reaccion({"pregunta_id": pregunta_id, "origen": "respaldo", "alerta_bienestar": False})
            base = {"frase": NEUTRAL, "etiquetas": [], "alerta_bienestar": False}
            return {**base, "retirar_etiquetas": [], "intencion": "responder"} if incluir_detalle else base
        resultado, origen_fin = self._finalizar(payload, incluir_detalle=incluir_detalle)
        origen = "determinista" if self._origen_no_llm() == "determinista" else origen_fin
        _registrar_traza_reaccion(
            {"pregunta_id": pregunta_id, "origen": origen, "alerta_bienestar": bool(resultado["alerta_bienestar"])}
        )
        return resultado

    async def areaccionar(
        self,
        pregunta_id: str,
        texto_libre: str,
        *,
        prompt_sistema: str | None = None,
        instrucciones_adicionales: str | None = None,
        incluir_detalle: bool = False,
    ) -> dict:
        alerta, prompt, user_msg = self._preparar(
            pregunta_id,
            texto_libre,
            prompt_sistema=prompt_sistema,
            instrucciones_adicionales=instrucciones_adicionales,
        )
        if alerta is not None:
            _registrar_traza_reaccion({"pregunta_id": pregunta_id, "origen": "determinista", "alerta_bienestar": True})
            if incluir_detalle:
                return {**alerta, "retirar_etiquetas": [], "intencion": "responder"}
            return alerta
        schema_arg = ESQUEMA_REACCION_JSON if (_soporta_json_schema_estricto(self.llm) and not incluir_detalle) else None
        valido_previo = {"error_validacion": False}

        def validar(payload):
            try:
                self._validar_reaccion_flexible(payload)
            except Exception:
                valido_previo["error_validacion"] = True
                raise

        kwargs: dict[str, Any] = {"validator": validar, "temperature": 0.3}
        if schema_arg is not None:
            kwargs["response_schema"] = schema_arg
        try:
            try:
                payload = await self.llm.achat_json(prompt, user_msg, **kwargs)
            except (LLMResponseError, LLMUnavailableError) as exc:
                rechazo_esquema = isinstance(exc, LLMResponseError) or bool(getattr(exc, "permanente", False))
                if schema_arg is not None and not valido_previo["error_validacion"] and rechazo_esquema:
                    kwargs.pop("response_schema", None)
                    payload = await self.llm.achat_json(prompt, user_msg, **kwargs)
                else:
                    raise
        except LLMUnavailableError:
            _registrar_traza_reaccion({"pregunta_id": pregunta_id, "origen": "respaldo", "alerta_bienestar": False})
            base = {"frase": NEUTRAL, "etiquetas": [], "alerta_bienestar": False}
            return {**base, "retirar_etiquetas": [], "intencion": "responder"} if incluir_detalle else base
        resultado, origen_fin = self._finalizar(payload, incluir_detalle=incluir_detalle)
        origen = "determinista" if self._origen_no_llm() == "determinista" else origen_fin
        _registrar_traza_reaccion(
            {"pregunta_id": pregunta_id, "origen": origen, "alerta_bienestar": bool(resultado["alerta_bienestar"])}
        )
        return resultado

    def _validar(self, payload: dict) -> None:
        if set(payload) != {"frase", "etiquetas", "alerta_bienestar"}:
            raise LLMResponseError("Campos inesperados en la reacción")
        if not isinstance(payload["frase"], str) or not 1 <= len(payload["frase"].strip()) <= 180:
            raise LLMResponseError("La reacción debe ser una frase breve")
        tags = payload["etiquetas"]
        if (
            not isinstance(tags, list)
            or len(tags) > 5
            or any(not isinstance(tag, str) or tag not in self.etiquetas_permitidas for tag in tags)
            or len(tags) != len(set(tags))
        ):
            raise LLMResponseError("Etiquetas fuera del vocabulario permitido")
        if type(payload["alerta_bienestar"]) is not bool:
            raise LLMResponseError("La alerta debe ser booleana")

    @staticmethod
    def _respaldo_conversacional(contexto: dict, *, intencion: str = "responder", duda: str = "") -> dict[str, Any]:
        actual = contexto.get("pregunta_actual") or {}
        idx = _indice_pregunta(actual.get("id", "e1"))
        respuesta_ctx = contexto.get("respuesta") or {}
        opciones = list(respuesta_ctx.get("opciones") or [])
        estado_q = contexto.get("estado_pregunta") or {}
        pausas = int(estado_q.get("pausas", contexto.get("pausas_en_pregunta", 0)) or 0)
        ya_reformulada = bool(estado_q.get("reformulada", False))
        vigentes = [str(x).strip() for x in (contexto.get("intereses_vigentes") or []) if str(x).strip()]
        ref_previa = (
            f" considerando tu interés en {vigentes[-1]}"
            if vigentes and not re.search(r"\d", vigentes[-1])
            else ""
        )
        if intencion == "solicitar_explicacion" and duda:
            return {
                "intencion": "solicitar_explicacion",
                "frase": "Buena pregunta; conviene aclararla antes de seguir.",
                "respuesta_duda": duda,
                "transicion": "Cuando te sientas listo, elige o escribe tu respuesta para continuar.",
                "reformulacion": f"Con esa duda aclarada{ref_previa}, ¿qué actividad concreta te llama más la atención en esta parte?"[:220],
                "profundizar": False,
                "etiquetas": [],
                "retirar_etiquetas": [],
                "actividades_declaradas": [],
                "no_reconocidos": [],
                "evidencia_etiquetas": {},
                "requiere_conservar_turno": True,
                "redaccion_id": "base",
                "alerta_bienestar": False,
            }
        if intencion == "desvio":
            return {
                "intencion": "desvio",
                "frase": "No pasa nada por comentar algo aparte; retomemos con calma tu exploración vocacional.",
                "respuesta_duda": "",
                "transicion": "Volvamos al punto anterior para seguir descubriendo opciones para ti.",
                "reformulacion": f"Volviendo a lo cotidiano{ref_previa}, ¿qué actividad concreta disfrutarías más hacer o qué alternativa se acerca mejor?"[:220],
                "profundizar": False,
                "etiquetas": [],
                "retirar_etiquetas": [],
                "actividades_declaradas": [],
                "no_reconocidos": [],
                "evidencia_etiquetas": {},
                "requiere_conservar_turno": True,
                "redaccion_id": "base",
                "alerta_bienestar": False,
            }
        if intencion == "respuesta_parcial" and not opciones and pausas == 0:
            return {
                "intencion": "respuesta_parcial",
                "frase": f"Buena pista para empezar a orientar mejor lo que buscas{ref_previa}."[:180],
                "respuesta_duda": "",
                "transicion": "Precisemos un poco esa idea antes de pasar al siguiente escenario.",
                "reformulacion": "De eso que mencionas, ¿qué tarea concreta disfrutarías más hacer en la práctica o qué resultado te gustaría lograr?",
                "profundizar": True,
                "etiquetas": [],
                "retirar_etiquetas": [],
                "actividades_declaradas": [],
                "no_reconocidos": [],
                "evidencia_etiquetas": {},
                "requiere_conservar_turno": True,
                "redaccion_id": "base",
                "alerta_bienestar": False,
            }
        if intencion == "incertidumbre" and not opciones and (pausas == 0 or not ya_reformulada):
            reformulada = (
                f"Pensando más allá de las opciones escritas y viendo tu interés en {vigentes[-1]}, ¿qué actividad concreta te animarías a probar hoy?"
                if vigentes and not re.search(r"\d", vigentes[-1])
                else "Si ninguna alternativa te convence del todo, cuéntame con tus propias palabras qué actividad concreta disfrutas hacer."
            )
            return {
                "intencion": "incertidumbre",
                "frase": "Es totalmente válido dudar mientras exploras opciones; probemos ver la pregunta desde otro ángulo.",
                "respuesta_duda": duda or _RESPUESTAS_DUDA_VERIFICADAS["aclaracion_ambigua"],
                "transicion": "Cuéntame con tus propias palabras o elige la opción más cercana cuando estés listo.",
                "reformulacion": reformulada[:220],
                "profundizar": False,
                "etiquetas": [],
                "retirar_etiquetas": [],
                "actividades_declaradas": [],
                "no_reconocidos": [],
                "evidencia_etiquetas": {},
                "requiere_conservar_turno": True,
                "redaccion_id": "base",
                "alerta_bienestar": False,
            }
        if intencion == "omitir":
            return {
                "intencion": "omitir",
                "frase": "Perfecto, puedes dejar esta pregunta de lado sin problema.",
                "respuesta_duda": "",
                "transicion": _TRANSICIONES_RESPALDO[idx],
                "reformulacion": "",
                "profundizar": False,
                "etiquetas": [],
                "retirar_etiquetas": [],
                "actividades_declaradas": [],
                "no_reconocidos": [],
                "evidencia_etiquetas": {},
                "requiere_conservar_turno": False,
                "redaccion_id": "base",
                "alerta_bienestar": False,
            }
        frase = _FRASES_RESPALDO[idx]
        if vigentes and respuesta_ctx.get("texto_libre") and idx % 2 == 1:
            ultimo = vigentes[-1]
            if not re.search(r"\d", ultimo):
                frase = f"{frase} Conectamos esto con {ultimo}."[:180]
        return {
            "intencion": intencion,
            "frase": frase,
            "respuesta_duda": "",
            "transicion": _TRANSICIONES_RESPALDO[idx],
            "reformulacion": "",
            "profundizar": False,
            "etiquetas": [],
            "retirar_etiquetas": [],
            "actividades_declaradas": [],
            "no_reconocidos": [],
            "evidencia_etiquetas": {},
            "requiere_conservar_turno": False,
            "redaccion_id": "base",
            "alerta_bienestar": False,
        }

    @staticmethod
    def _construir_prompt_conversacion(etiquetas: frozenset[str], prompt_sistema: str | None) -> str:
        etiquetas_json = json.dumps(sorted(etiquetas), ensure_ascii=False)
        conversacion_tpl = PROMPT_CONVERSACION.read_text(encoding="utf-8").replace("{{ETIQUETAS}}", etiquetas_json)
        if prompt_sistema is not None:
            return prompt_sistema.replace("{{ETIQUETAS}}", etiquetas_json) + "\n" + conversacion_tpl
        identidad = PROMPT_IDENTIDAD.read_text(encoding="utf-8").strip()
        return identidad + "\n\n" + conversacion_tpl

    @staticmethod
    def _construir_vocabulario_contexto(
        etiquetas_contexto: frozenset[str],
        vocabulario: Vocabulario | None = None,
    ) -> Vocabulario:
        if vocabulario is None or not getattr(vocabulario, "alias_aprobados", None):
            return Vocabulario(set(etiquetas_contexto))
        alias_filtrados = {
            alias: [dest for dest in ((val,) if isinstance(val, str) else tuple(val)) if dest in etiquetas_contexto]
            for alias, val in vocabulario.alias_aprobados.items()
        }
        alias_validos = {k: v for k, v in alias_filtrados.items() if v}
        return Vocabulario(set(etiquetas_contexto), alias_aprobados=alias_validos)

    @classmethod
    def _resolver_actividad_contra_vocab(cls, vocab: Vocabulario, actividad: str) -> list[str]:
        resueltas, _ = vocab.resolver([actividad])
        if resueltas:
            return resueltas
        act_norm = normalizar(actividad)
        encontradas: list[str] = []
        # Coincidencia determinista de palabras/frases completas de alias aprobados dentro de la actividad declarada.
        for alias_norm, destinos in sorted(
            vocab._alias_normalizados.items(), key=lambda par: len(par[0]), reverse=True
        ):
            if alias_norm and re.search(rf"\b{re.escape(alias_norm)}\b", act_norm):
                for tag in destinos:
                    if tag not in encontradas:
                        encontradas.append(tag)
        if encontradas:
            return encontradas
        for interes_norm, canonico in sorted(vocab._intereses.items(), key=lambda par: len(par[0]), reverse=True):
            if len(interes_norm) >= 5 and re.search(rf"\b{re.escape(interes_norm)}\b", act_norm):
                if canonico not in encontradas:
                    encontradas.append(canonico)
        return encontradas

    @classmethod
    def _fundamentar_contra_vocabulario(
        cls,
        etiquetas_contexto: frozenset[str],
        etiquetas_llm: list[str],
        actividades_declaradas: list[str],
        retiradas: list[str],
        *,
        vocabulario: Vocabulario | None = None,
    ) -> tuple[list[str], list[str]]:
        """Separa etiquetas validadas contra vocabulario y alias aprobados de actividades no reconocidas."""
        vocab = cls._construir_vocabulario_contexto(etiquetas_contexto, vocabulario)
        retiradas_set = set(retiradas)
        validadas = [t for t in etiquetas_llm if t in etiquetas_contexto and t not in retiradas_set]
        no_reconocidos: list[str] = []
        for actividad in actividades_declaradas:
            limpia = actividad.strip()
            if not limpia:
                continue
            resueltas = cls._resolver_actividad_contra_vocab(vocab, limpia)
            if resueltas:
                for tag in resueltas:
                    if tag not in retiradas_set and tag not in validadas and len(validadas) < 5:
                        validadas.append(tag)
            else:
                act_norm = normalizar(limpia)
                if (
                    not any(normalizar(tag) == act_norm or normalizar(tag) in act_norm for tag in validadas)
                    and limpia not in no_reconocidos
                ):
                    no_reconocidos.append(limpia)
        return validadas, no_reconocidos

    @classmethod
    def _resolver_retiros_semanticos(
        cls,
        *,
        texto_libre: str,
        intencion: str,
        retiradas_llm: list[str],
        intereses_vigentes: list[str],
        etiquetas_contexto: frozenset[str],
        evidencias_vigentes: dict[str, list[str]] | None = None,
        vocabulario: Vocabulario | None = None,
    ) -> list[str]:
        """Resuelve retiros por sinónimos o actividades asociadas aunque el estudiante no use la etiqueta exacta."""
        vigentes_set = set(intereses_vigentes)
        retiradas: list[str] = []
        for tag in retiradas_llm:
            if tag in etiquetas_contexto and (not vigentes_set or tag in vigentes_set) and tag not in retiradas:
                retiradas.append(tag)
        if not texto_libre.strip():
            return retiradas
        hay_senal_retiro = bool(_PATRON_RETIRO_OPINION.search(texto_libre)) or intencion in (
            "cambiar_opinion",
            "rechazar",
        )
        if not hay_senal_retiro or not vigentes_set:
            return retiradas

        segmentos = [texto_libre]
        for match in re.finditer(
            r"(?i)(?:ya\s+no\s+me\s+(?:interesa|gusta|llama)|mejor\s+(?:saca|quita|dejo|deja)|"
            r"dejo\s+(?:lo\s+de\s+)?|quita\s+(?:lo\s+de\s+)?|saca\s+(?:lo\s+de\s+)?|"
            r"no\s+quiero\s+(?:lo\s+de\s+)?|sin\s+)([^,.;]+)",
            texto_libre,
        ):
            seg = match.group(1).strip()
            if seg:
                segmentos.append(seg)

        vocab = cls._construir_vocabulario_contexto(etiquetas_contexto, vocabulario)
        for seg in segmentos:
            resueltas = cls._resolver_actividad_contra_vocab(vocab, seg)
            for tag in resueltas:
                if tag in vigentes_set and tag not in retiradas:
                    retiradas.append(tag)
            seg_norm = normalizar(seg)
            for tag in intereses_vigentes:
                tag_norm = normalizar(tag)
                if tag_norm and re.search(rf"\b{re.escape(tag_norm)}\b", seg_norm) and tag not in retiradas:
                    retiradas.append(tag)
            if evidencias_vigentes:
                for tag, evid_list in evidencias_vigentes.items():
                    if tag not in vigentes_set or tag in retiradas:
                        continue
                    for ev in evid_list:
                        ev_norm = normalizar(ev)
                        if any(len(tok) >= 4 and tok in ev_norm for tok in seg_norm.split()):
                            retiradas.append(tag)
                            break
        return retiradas

    @classmethod
    def _mapear_evidencia_actividades(
        cls,
        etiquetas_validadas: list[str],
        actividades_declaradas: list[str],
        vocab: Vocabulario,
    ) -> dict[str, list[str]]:
        mapa: dict[str, list[str]] = {}
        for act in actividades_declaradas:
            limpia = act.strip()
            if not limpia:
                continue
            resueltas = cls._resolver_actividad_contra_vocab(vocab, limpia)
            for tag in resueltas:
                if tag in etiquetas_validadas:
                    lista = mapa.setdefault(tag, [])
                    if limpia not in lista:
                        lista.append(limpia)
        return mapa

    @staticmethod
    def _validar_payload_conversacion(
        payload: dict,
        *,
        etiquetas: frozenset[str],
        redacciones_permitidas: set[str],
        validador_base,
    ) -> None:
        from app.agentes.verificador import CIFRAS_EN_PALABRAS, PROHIBIDO

        claves_legado = {"frase", "transicion", "etiquetas", "redaccion_id", "alerta_bienestar"}
        claves_v2 = claves_legado | {"intencion", "respuesta_duda", "retirar_etiquetas"}
        claves_v3 = claves_v2 | {"actividades_declaradas", "requiere_conservar_turno"}
        claves_v4 = claves_v3 | {"profundizar", "reformulacion"}
        if set(payload) not in (claves_legado, claves_v2, claves_v3, claves_v4):
            raise LLMResponseError(f"Contrato conversacional inválido: claves={sorted(payload)}")

        validador_base({k: payload[k] for k in ("frase", "etiquetas", "alerta_bienestar")})
        if not set(payload["etiquetas"]) <= etiquetas:
            raise LLMResponseError("Etiquetas fuera del vocabulario de contexto")
        if payload["alerta_bienestar"]:
            return
        red_id = payload["redaccion_id"]
        if red_id == "" and payload.get("requiere_conservar_turno") is True:
            red_id = "base"
        if red_id not in redacciones_permitidas:
            raise LLMResponseError(f"redaccion_id no autorizada: {payload['redaccion_id']}")
        if "intencion" in payload and payload["intencion"] not in INTENCIONES_CONVERSACION:
            raise LLMResponseError(f"Intención conversacional inválida: {payload.get('intencion')}")
        for flag in ("requiere_conservar_turno", "profundizar"):
            if flag in payload and type(payload[flag]) is not bool:
                raise LLMResponseError(f"{flag} debe ser booleano")

        if "actividades_declaradas" in payload:
            acts = payload["actividades_declaradas"]
            if (
                not isinstance(acts, list)
                or len(acts) > 5
                or any(not isinstance(a, str) or not 1 <= len(a.strip()) <= 80 for a in acts)
            ):
                raise LLMResponseError("actividades_declaradas inválidas")
            for a in acts:
                validar_texto(a)

        if "retirar_etiquetas" in payload:
            ret = payload["retirar_etiquetas"]
            if (
                not isinstance(ret, list)
                or len(ret) > 5
                or not set(ret) <= etiquetas
                or len(ret) != len(set(ret))
                or set(ret) & set(payload["etiquetas"])
            ):
                raise LLMResponseError("Etiquetas retiradas inválidas")

        for clave in ("frase", "transicion"):
            t = payload[clave]
            if not isinstance(t, str) or not 1 <= len(t.strip()) <= 180:
                raise LLMResponseError(f"Longitud inválida en {clave}")
            validar_texto(t)
            norm = normalizar(t)
            if re.search(r"\d", t) or CIFRAS_EN_PALABRAS.search(norm):
                raise LLMResponseError(f"Cifra no permitida en {clave}")
            if REACCION_INSEGURA.search(t) or PROHIBIDO.search(norm) or ASERCION_IDENTIDAD.search(norm):
                raise LLMResponseError(f"Lenguaje no autorizado en {clave}")

        duda = payload.get("respuesta_duda", "")
        if not isinstance(duda, str) or len(duda.strip()) > 320:
            raise LLMResponseError("Longitud inválida en respuesta_duda")
        if duda.strip():
            validar_texto(duda)
            norm_duda = normalizar(duda)
            if re.search(r"\d", duda) or CIFRAS_EN_PALABRAS.search(norm_duda):
                raise LLMResponseError("Cifra no permitida en respuesta_duda")
            if REACCION_INSEGURA.search(duda) or PROHIBIDO_DUDA.search(norm_duda) or ASERCION_IDENTIDAD.search(norm_duda):
                raise LLMResponseError("Lenguaje no autorizado en respuesta_duda")

        reformulacion = payload.get("reformulacion", "")
        if not isinstance(reformulacion, str) or len(reformulacion.strip()) > 220:
            raise LLMResponseError("Longitud inválida en reformulacion")
        if reformulacion.strip():
            validar_texto(reformulacion)
            norm_ref = normalizar(reformulacion)
            if re.search(r"\d", reformulacion) or CIFRAS_EN_PALABRAS.search(norm_ref):
                raise LLMResponseError("Cifra no permitida en reformulacion")
            if REACCION_INSEGURA.search(reformulacion) or PROHIBIDO_DUDA.search(norm_ref) or _PEDIDO_DATO_PERSONAL_REFORMULACION.search(norm_ref):
                raise LLMResponseError("Lenguaje no autorizado en reformulacion")

    @staticmethod
    def _sanitizar_redaccion(
        payload: dict,
        respaldo: dict[str, Any],
        duda_in: str,
    ) -> tuple[str, str, str, str, list[str]]:
        """Neutraliza signos ¿/? residuales sin descartar la comprensión semántica."""
        ajustes: list[str] = []
        frase = payload["frase"].strip()
        transicion = payload["transicion"].strip()
        red_id = payload["redaccion_id"] or "base"
        duda = duda_in
        if "?" in frase or "¿" in frase:
            frase = respaldo["frase"]
            red_id = "base"
            ajustes.append("signo_pregunta_en_frase")
        if "?" in transicion or "¿" in transicion:
            transicion = respaldo["transicion"]
            red_id = "base"
            ajustes.append("signo_pregunta_en_transicion")
        if "?" in duda or "¿" in duda:
            limpia = re.sub(r"[¿]+", "", duda).replace("?", ".").strip()
            duda = re.sub(r"\.\.+", ".", limpia)
            ajustes.append("signo_pregunta_en_respuesta_duda")
        return frase, transicion, red_id, duda, ajustes

    def conversar(
        self,
        contexto,
        *,
        autorizar_envio=False,
        prompt_sistema=None,
        etiquetas_contexto=None,
        evidencias_vigentes: dict[str, list[str]] | None = None,
    ):
        """Extensión conversacional con separación de responsabilidades y observabilidad interna."""
        respuesta_ctx = contexto.get("respuesta") or {}
        texto_usuario = respuesta_ctx.get("texto_libre") or ""
        opciones_ctx = list(respuesta_ctx.get("opciones") or [])
        intencion_local, duda_local = _clasificar_intencion_local(texto_usuario, opciones_ctx)
        respaldo = self._respaldo_conversacional(contexto, intencion=intencion_local, duda=duda_local)

        etiquetas = self.etiquetas_permitidas if etiquetas_contexto is None else frozenset(etiquetas_contexto)
        if not etiquetas <= self.etiquetas_permitidas:
            raise ValueError("Vocabulario de contexto no autorizado")

        def revisar_datos(valor):
            if isinstance(valor, str):
                validar_texto(valor)
                return necesita_apoyo(valor)
            if isinstance(valor, dict):
                return any(revisar_datos(v) for v in valor.values())
            if isinstance(valor, list):
                return any(revisar_datos(v) for v in valor)
            return False

        if revisar_datos(contexto):
            return {
                **respaldo,
                "frase": APOYO,
                "respuesta_duda": "",
                "alerta_bienestar": True,
                "traza": {
                    "origen": "determinista",
                    "validacion_ok": True,
                    "motivo_respaldo": None,
                    "latencia_ms": 0.0,
                    "tokens": 0,
                    "intencion_detectada": "apoyo",
                    "requiere_conservar_turno": True,
                    "actividades_declaradas": [],
                    "etiquetas_validadas": [],
                    "intereses_no_reconocidos": [],
                },
            }

        if autorizar_envio is not True:
            return {
                **respaldo,
                "traza": {
                    "origen": "determinista",
                    "validacion_ok": True,
                    "motivo_respaldo": None,
                    "latencia_ms": 0.0,
                    "tokens": 0,
                    "intencion_detectada": respaldo["intencion"],
                    "requiere_conservar_turno": respaldo["requiere_conservar_turno"],
                    "actividades_declaradas": [],
                    "etiquetas_validadas": [],
                    "intereses_no_reconocidos": [],
                },
            }

        prompt = self._construir_prompt_conversacion(etiquetas, prompt_sistema)
        siguiente = contexto.get("siguiente")
        permitidas = {"base"} | {r["id"] for r in siguiente.get("redacciones", [])} if siguiente else {"base"}
        metricas_antes = dict(getattr(self.llm, "metrics", {}) or {})
        ultimo_error_validacion = {"motivo": None}

        def validar(payload):
            try:
                self._validar_payload_conversacion(
                    payload,
                    etiquetas=etiquetas,
                    redacciones_permitidas=permitidas,
                    validador_base=self._validar,
                )
            except Exception as exc:
                ultimo_error_validacion["motivo"] = f"{type(exc).__name__}: {exc}"
                raise

        schema_arg = ESQUEMA_CONVERSACION_JSON if _soporta_json_schema_estricto(self.llm) else None
        try:
            kwargs_llamada: dict[str, Any] = {"validator": validar, "temperature": 0.2}
            if schema_arg is not None:
                kwargs_llamada["response_schema"] = schema_arg
            try:
                payload = self.llm.chat_json(prompt, json.dumps(contexto, ensure_ascii=False), **kwargs_llamada)
            except (LLMResponseError, LLMUnavailableError) as exc:
                rechazo_esquema = isinstance(exc, LLMResponseError) or bool(getattr(exc, "permanente", False))
                if schema_arg is not None and ultimo_error_validacion["motivo"] is None and rechazo_esquema:
                    # Respaldo compatible si una versión de servidor rechaza json_schema estricto
                    kwargs_llamada.pop("response_schema", None)
                    payload = self.llm.chat_json(prompt, json.dumps(contexto, ensure_ascii=False), **kwargs_llamada)
                else:
                    raise
            validar(payload)
            metricas_despues = dict(getattr(self.llm, "metrics", {}) or {})
            lat_ms = round((metricas_despues.get("latency_seconds", 0.0) - metricas_antes.get("latency_seconds", 0.0)) * 1000.0, 2)
            toks = int(metricas_despues.get("tokens", 0) - metricas_antes.get("tokens", 0))
            prov_eff, mod_eff = identificar_proveedor(self.llm)
            es_alt = bool((getattr(self.llm, "ultimo_uso", None) or {}).get("es_alternativa"))

            if payload["alerta_bienestar"]:
                return {
                    **respaldo,
                    "frase": APOYO,
                    "respuesta_duda": "",
                    "alerta_bienestar": True,
                    "traza": {
                        "origen": "llm",
                        "proveedor": prov_eff,
                        "modelo": mod_eff,
                        "respaldo_externo": es_alt,
                        "validacion_ok": True,
                        "motivo_respaldo": None,
                        "latencia_ms": lat_ms,
                        "tokens": toks,
                        "intencion_detectada": "apoyo",
                        "requiere_conservar_turno": True,
                        "actividades_declaradas": [],
                        "etiquetas_validadas": [],
                        "intereses_no_reconocidos": [],
                    },
                }

            intencion_out = payload.get("intencion") or (
                intencion_local
                if intencion_local in ("solicitar_explicacion", "desvio", "omitir", "respuesta_parcial")
                else ("responder" if payload["etiquetas"] else "incertidumbre")
            )
            duda_out = payload.get("respuesta_duda", "").strip()
            if intencion_out == "solicitar_explicacion" and not duda_out and duda_local:
                duda_out = duda_local

            retiradas_out = self._resolver_retiros_semanticos(
                texto_libre=texto_usuario,
                intencion=intencion_out,
                retiradas_llm=list(payload.get("retirar_etiquetas", [])),
                intereses_vigentes=list(contexto.get("intereses_vigentes") or []),
                etiquetas_contexto=etiquetas,
                evidencias_vigentes=evidencias_vigentes,
                vocabulario=self._vocabulario,
            )
            actividades_out = [
                a.strip()
                for a in payload.get("actividades_declaradas", [])
                if a.strip() and (not _PATRON_NEGACION_HABILIDAD.search(a) or "quiero aprender" in normalizar(a) or "me gustaria" in normalizar(a))
            ]
            pausas_actuales = int((contexto.get("estado_pregunta") or {}).get("pausas") or 0)
            profundizar_out = (
                bool(payload.get("profundizar", False))
                and intencion_out == "respuesta_parcial"
                and pausas_actuales == 0
            )
            requiere_turno = bool(payload.get("requiere_conservar_turno", False))
            if intencion_out in ("solicitar_explicacion", "desvio"):
                profundizar_out = False
                requiere_turno = True
            elif intencion_out in ("responder", "omitir", "cambiar_opinion", "rechazar"):
                profundizar_out = False
                requiere_turno = False
            elif profundizar_out:
                requiere_turno = True

            etiquetas_raw = (
                []
                if intencion_out in ("solicitar_explicacion", "desvio", "omitir", "incertidumbre")
                else list(payload["etiquetas"])
            )
            etiquetas_validadas, no_reconocidos = self._fundamentar_contra_vocabulario(
                etiquetas,
                etiquetas_raw,
                actividades_out,
                retiradas_out,
                vocabulario=self._vocabulario,
            )
            if intencion_out in ("desvio", "omitir", "incertidumbre"):
                etiquetas_validadas = []

            vocab_ctx = self._construir_vocabulario_contexto(etiquetas, self._vocabulario)
            evidencia_mapa = self._mapear_evidencia_actividades(etiquetas_validadas, actividades_out, vocab_ctx)
            reformulacion_out = payload.get("reformulacion", "").strip()
            if requiere_turno and not reformulacion_out:
                reformulacion_out = respaldo.get("reformulacion", "")
            elif not requiere_turno:
                reformulacion_out = ""

            frase_out, transicion_out, red_id_out, duda_limpia, ajustes_estilo = self._sanitizar_redaccion(
                payload, respaldo, duda_out
            )
            origen_out = "llm_sanitizado" if ajustes_estilo else "llm"
            motivo_ajuste = ("; ".join(ajustes_estilo)) if ajustes_estilo else None

            return {
                "intencion": intencion_out,
                "frase": frase_out,
                "respuesta_duda": duda_limpia,
                "transicion": transicion_out,
                "reformulacion": reformulacion_out,
                "profundizar": profundizar_out,
                "etiquetas": etiquetas_validadas,
                "retirar_etiquetas": retiradas_out,
                "actividades_declaradas": actividades_out,
                "no_reconocidos": no_reconocidos,
                "evidencia_etiquetas": evidencia_mapa,
                "requiere_conservar_turno": requiere_turno,
                "redaccion_id": red_id_out,
                "alerta_bienestar": False,
                "fallo_tecnico": False,
                "categoria_error": None,
                "traza": {
                    "origen": origen_out,
                    "proveedor": prov_eff,
                    "modelo": mod_eff,
                    "respaldo_externo": es_alt,
                    "validacion_ok": True,
                    "motivo_respaldo": motivo_ajuste,
                    "fallo_tecnico": False,
                    "categoria_error": None,
                    "latencia_ms": lat_ms,
                    "tokens": toks,
                    "intencion_detectada": intencion_out,
                    "profundizar": profundizar_out,
                    "reformulada": bool(reformulacion_out),
                    "requiere_conservar_turno": requiere_turno,
                    "actividades_declaradas": actividades_out,
                    "etiquetas_validadas": etiquetas_validadas,
                    "intereses_no_reconocidos": no_reconocidos,
                },
            }
        except (LLMResponseError, LLMUnavailableError, ValueError, TypeError, KeyError) as exc:
            metricas_despues = dict(getattr(self.llm, "metrics", {}) or {})
            lat_ms = round((metricas_despues.get("latency_seconds", 0.0) - metricas_antes.get("latency_seconds", 0.0)) * 1000.0, 2)
            toks = int(metricas_despues.get("tokens", 0) - metricas_antes.get("tokens", 0))
            motivo = ultimo_error_validacion["motivo"] or f"{type(exc).__name__}: {exc}"
            if isinstance(exc, LLMUnavailableError):
                cat_err = getattr(exc, "categoria", None) or "indisponible"
            elif isinstance(exc, LLMResponseError):
                cat_err = "contrato_json"
            else:
                cat_err = "error_validacion"
            return {
                **respaldo,
                "fallo_tecnico": True,
                "categoria_error": cat_err,
                "traza": {
                    "origen": "respaldo",
                    "proveedor": "determinista",
                    "modelo": "respaldo",
                    "respaldo_externo": False,
                    "validacion_ok": False,
                    "motivo_respaldo": motivo,
                    "fallo_tecnico": True,
                    "categoria_error": cat_err,
                    "status_code": getattr(exc, "status_code", None),
                    "latencia_ms": lat_ms,
                    "tokens": toks,
                    "intencion_detectada": respaldo["intencion"],
                    "requiere_conservar_turno": respaldo["requiere_conservar_turno"],
                    "actividades_declaradas": [],
                    "etiquetas_validadas": [],
                    "intereses_no_reconocidos": [],
                },
            }
