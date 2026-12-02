"""Interpreta texto libre, intenciones, dudas y cambios de opinión sin alterar el banco."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Iterable

from app.llm import LLMClient, LLMResponseError, LLMUnavailableError
from app.seguridad import necesita_apoyo, validar_texto


PROMPT = Path(__file__).resolve().parents[1] / "prompts" / "entrevistador.txt"
APOYO = (
    "Gracias por contarlo. Habla con una persona adulta de confianza o con el "
    "personal de apoyo de tu colegio. Si estás en peligro ahora, busca ayuda presencial inmediata."
)
NEUTRAL = "Gracias por compartirlo. Sigamos explorando lo que te interesa."

INTENCIONES_CONVERSACION = (
    "responder",
    "solicitar_explicacion",
    "incertidumbre",
    "cambiar_opinion",
    "rechazar",
    "desvio",
    "omitir",
)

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
        "Exploramos tus gustos con estas preguntas para sugerir caminos educativos referenciales que luego conversas con calma; no es un examen ni decide por ti."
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
_PATRON_DIFERENCIA = re.compile(r"\b(?:diferencia|convalidar|conviene|qu[eé]\s+es|c[oó]mo\s+funciona)\b", re.IGNORECASE)
_PATRON_DESVIO = re.compile(
    r"\b(?:guerra del pac[ií]fico|tarea de |resum\w*\b|partido de f[uú]tbol|almuerzo|me distraje)\b",
    re.IGNORECASE,
)
_PATRON_OMITIR = re.compile(r"\b(?:prefiero\s+(?:saltar|pasar|omitir)|siguiente\s+pregunta|saltar\s+esta)\b", re.IGNORECASE)


def _indice_pregunta(pregunta_id: str) -> int:
    if re.fullmatch(r"e[1-8]", pregunta_id or ""):
        return int(pregunta_id[1:]) - 1
    return 0


def _detectar_duda_local(texto: str) -> str | None:
    if not texto:
        return None
    if _PATRON_TECNICA.search(texto) and _PATRON_UNI.search(texto):
        return _RESPUESTAS_DUDA_VERIFICADAS["tecnica_vs_universitaria"]
    if _PATRON_DIFERENCIA.search(texto) and ("?" in texto or "¿" in texto):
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
    return ("responder" if (opciones or texto.strip()) else "incertidumbre"), ""


class Entrevistador:
    def __init__(self, llm: LLMClient, etiquetas_permitidas: Iterable[str]):
        self.llm = llm
        self.prompt = PROMPT.read_text(encoding="utf-8")
        self.etiquetas_permitidas = frozenset(etiquetas_permitidas)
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
    def _finalizar(payload: dict, *, incluir_detalle: bool = False) -> dict:
        if payload["alerta_bienestar"]:
            base = {"frase": APOYO, "etiquetas": [], "alerta_bienestar": True}
            if incluir_detalle:
                return {**base, "retirar_etiquetas": [], "intencion": "responder"}
            return base
        frase = payload["frase"].strip()
        if "?" in frase or "¿" in frase or re.search(r"\d", frase) or REACCION_INSEGURA.search(frase):
            frase = NEUTRAL
        resultado: dict[str, Any] = {
            "frase": frase,
            "etiquetas": list(payload["etiquetas"]),
            "alerta_bienestar": False,
        }
        if incluir_detalle:
            resultado["retirar_etiquetas"] = list(payload.get("retirar_etiquetas", []))
            resultado["intencion"] = payload.get("intencion", "responder")
        return resultado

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
            if incluir_detalle:
                return {**alerta, "retirar_etiquetas": [], "intencion": "responder"}
            return alerta
        try:
            payload = self.llm.chat_json(
                prompt,
                user_msg,
                validator=self._validar_reaccion_flexible,
                temperature=0.3,
            )
        except LLMUnavailableError:
            base = {"frase": NEUTRAL, "etiquetas": [], "alerta_bienestar": False}
            return {**base, "retirar_etiquetas": [], "intencion": "responder"} if incluir_detalle else base
        return self._finalizar(payload, incluir_detalle=incluir_detalle)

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
            if incluir_detalle:
                return {**alerta, "retirar_etiquetas": [], "intencion": "responder"}
            return alerta
        try:
            payload = await self.llm.achat_json(
                prompt,
                user_msg,
                validator=self._validar_reaccion_flexible,
                temperature=0.3,
            )
        except LLMUnavailableError:
            base = {"frase": NEUTRAL, "etiquetas": [], "alerta_bienestar": False}
            return {**base, "retirar_etiquetas": [], "intencion": "responder"} if incluir_detalle else base
        return self._finalizar(payload, incluir_detalle=incluir_detalle)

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
        if intencion == "solicitar_explicacion" and duda:
            return {
                "intencion": "solicitar_explicacion",
                "frase": "Buena pregunta; conviene aclararla antes de seguir.",
                "respuesta_duda": duda,
                "transicion": "Cuando te sientas listo, elige o escribe tu respuesta para continuar.",
                "etiquetas": [],
                "retirar_etiquetas": [],
                "redaccion_id": "base",
                "alerta_bienestar": False,
            }
        if intencion == "desvio":
            return {
                "intencion": "desvio",
                "frase": "No pasa nada por distraerse un momento; aquí seguimos acompañando tu exploración vocacional.",
                "respuesta_duda": "",
                "transicion": "Retomemos esta misma pregunta cuando gustes para seguir avanzando.",
                "etiquetas": [],
                "retirar_etiquetas": [],
                "redaccion_id": "base",
                "alerta_bienestar": False,
            }
        if intencion == "omitir":
            return {
                "intencion": "omitir",
                "frase": "Perfecto, puedes dejar esta pregunta de lado sin problema.",
                "respuesta_duda": "",
                "transicion": _TRANSICIONES_RESPALDO[idx],
                "etiquetas": [],
                "retirar_etiquetas": [],
                "redaccion_id": "base",
                "alerta_bienestar": False,
            }
        return {
            "intencion": intencion,
            "frase": _FRASES_RESPALDO[idx],
            "respuesta_duda": "",
            "transicion": _TRANSICIONES_RESPALDO[idx],
            "etiquetas": [],
            "retirar_etiquetas": [],
            "redaccion_id": "base",
            "alerta_bienestar": False,
        }

    def conversar(self, contexto, *, autorizar_envio=False, prompt_sistema=None, etiquetas_contexto=None):
        """Extensión conversacional adaptativa con soporte de intenciones, dudas y retractaciones."""
        respuesta_ctx = contexto.get("respuesta") or {}
        texto_usuario = respuesta_ctx.get("texto_libre") or ""
        opciones_ctx = list(respuesta_ctx.get("opciones") or [])
        intencion_local, duda_local = _clasificar_intencion_local(texto_usuario, opciones_ctx)
        respaldo = self._respaldo_conversacional(contexto, intencion=intencion_local, duda=duda_local)

        from app.agentes.verificador import CIFRAS_EN_PALABRAS, PROHIBIDO
        from app.vocabulario import normalizar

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
            return {**respaldo, "frase": APOYO, "respuesta_duda": "", "alerta_bienestar": True}

        if autorizar_envio is not True:
            return respaldo

        plantilla = PROMPT.with_name("conversacion.txt").read_text(encoding="utf-8")
        prompt = (self.prompt if prompt_sistema is None else prompt_sistema).replace(
            "{{ETIQUETAS}}", json.dumps(sorted(etiquetas), ensure_ascii=False)
        ) + "\n" + plantilla
        siguiente = contexto.get("siguiente")
        permitidas = {"base"} | {r["id"] for r in siguiente["redacciones"]} if siguiente else {"base"}
        claves_legado = {"frase", "transicion", "etiquetas", "redaccion_id", "alerta_bienestar"}
        claves_v2 = claves_legado | {"intencion", "respuesta_duda", "retirar_etiquetas"}

        def validar(payload):
            if set(payload) not in (claves_legado, claves_v2):
                raise LLMResponseError("Contrato conversacional inválido")
            self._validar({k: payload[k] for k in ("frase", "etiquetas", "alerta_bienestar")})
            if not set(payload["etiquetas"]) <= etiquetas:
                raise LLMResponseError("Etiquetas ajenas al banco de contexto")
            if payload["alerta_bienestar"]:
                return
            if payload["redaccion_id"] not in permitidas:
                raise LLMResponseError("Redacción fuera del banco autorizado")
            if "intencion" in payload and payload["intencion"] not in INTENCIONES_CONVERSACION:
                raise LLMResponseError("Intención conversacional inválida")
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
                    raise LLMResponseError("Texto conversacional inválido")
                validar_texto(t)
                norm = normalizar(t)
                if (
                    "?" in t
                    or "¿" in t
                    or re.search(r"\d", t)
                    or REACCION_INSEGURA.search(t)
                    or PROHIBIDO.search(norm)
                    or CIFRAS_EN_PALABRAS.search(norm)
                    or ASERCION_IDENTIDAD.search(norm)
                ):
                    raise LLMResponseError("Texto conversacional no fundamentado o inseguro")
            duda = payload.get("respuesta_duda", "")
            if not isinstance(duda, str) or len(duda.strip()) > 320:
                raise LLMResponseError("Respuesta de duda inválida")
            if duda.strip():
                validar_texto(duda)
                norm_duda = normalizar(duda)
                if (
                    "?" in duda
                    or "¿" in duda
                    or re.search(r"\d", duda)
                    or REACCION_INSEGURA.search(duda)
                    or PROHIBIDO_DUDA.search(norm_duda)
                    or CIFRAS_EN_PALABRAS.search(norm_duda)
                    or ASERCION_IDENTIDAD.search(norm_duda)
                ):
                    raise LLMResponseError("Respuesta de duda con cifras inventadas o lenguaje inseguro")

        try:
            payload = self.llm.chat_json(
                prompt,
                json.dumps(contexto, ensure_ascii=False),
                validator=validar,
                temperature=0.3,
            )
            validar(payload)
            if payload["alerta_bienestar"]:
                return {**respaldo, "frase": APOYO, "respuesta_duda": "", "alerta_bienestar": True}
            intencion_out = payload.get("intencion") or (
                intencion_local if intencion_local in ("solicitar_explicacion", "desvio", "omitir") else ("responder" if payload["etiquetas"] else "incertidumbre")
            )
            duda_out = payload.get("respuesta_duda", "").strip()
            if intencion_out == "solicitar_explicacion" and not duda_out and duda_local:
                duda_out = duda_local
            etiquetas_out = [] if intencion_out in ("solicitar_explicacion", "desvio", "omitir", "incertidumbre") else list(payload["etiquetas"])
            return {
                "intencion": intencion_out,
                "frase": payload["frase"].strip(),
                "respuesta_duda": duda_out,
                "transicion": payload["transicion"].strip(),
                "etiquetas": etiquetas_out,
                "retirar_etiquetas": list(payload.get("retirar_etiquetas", [])),
                "redaccion_id": payload["redaccion_id"],
                "alerta_bienestar": False,
            }
        except (LLMResponseError, LLMUnavailableError, ValueError, TypeError, KeyError):
            return respaldo
