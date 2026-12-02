"""Composición explícita de inferencia determinista, Ollama local o externa sintética."""

from __future__ import annotations

import logging
import os

from app.agentes.analista import Analista
from app.agentes.buscador import Buscador
from app.agentes.entrevistador import Entrevistador, NEUTRAL
from app.agentes.explicador import Explicador
from app.agentes.verificador import Verificador
from app.catalogo_manantial import MAPA_REGIONES, RUTA_CARRERAS, cargar_catalogo, vocabulario_manantial
from app.conocimiento import CatalogoCSV
from app.llm import LLMClient
from app.orquestador import Orquestador
from app.proveedores import (
    MODELO_OLLAMA_SUGERIDO,
    OLLAMA_BASE_LOCAL,
    crear_cliente_externo_configurado,
    crear_cliente_ollama_local,
    inspeccionar_ollama_local,
)
from app.vocabulario import Vocabulario

log = logging.getLogger("turumbo.integracion")


class InterpreteLocal:
    """Sin inferencias sobre texto libre: permite apoyo y devuelve reacción neutral."""

    def chat_json(self, *args, validator=None, **kwargs):
        respuesta = {"frase": NEUTRAL, "etiquetas": [], "alerta_bienestar": False}
        if validator:
            validator(respuesta)
        return respuesta

    async def achat_json(self, *args, **kwargs):
        return self.chat_json(*args, **kwargs)


def _enriquecer_vocabulario(vocabulario: Vocabulario, opciones: dict | None) -> Vocabulario:
    if not opciones:
        return vocabulario
    etiquetas_banco = {etiqueta for lista in opciones.values() for etiqueta in lista if etiqueta}
    if not (etiquetas_banco - vocabulario.intereses):
        return vocabulario
    return Vocabulario(
        vocabulario.intereses | etiquetas_banco,
        vocabulario.fortalezas,
        vocabulario.alias_aprobados,
    )


def crear_orientacion_local(
    ruta=RUTA_CARRERAS,
    *,
    opciones=None,
    modo_ia: str = "determinista",
    modelo_local: str | None = None,
    ollama_base_url: str = OLLAMA_BASE_LOCAL,
    autorizar_redaccion_ollama: bool = True,
    llm_cliente=None,
    global_timeout_seconds: float | None = None,
):
    """Construye el Orquestador sobre el catálogo real diferenciando modo determinista y Ollama local."""
    if modo_ia == "externo_sintetico":
        raise ValueError("Proveedores externos prohibidos con el catálogo o perfiles de Manantial")
    if modo_ia not in ("determinista", "ollama_local"):
        raise ValueError("Modo de IA local no permitido; usa determinista u ollama_local")

    catalogo = cargar_catalogo(ruta)
    vocabulario = _enriquecer_vocabulario(vocabulario_manantial(catalogo), opciones)

    if modo_ia == "determinista":
        entrevistador = Entrevistador(InterpreteLocal(), vocabulario.intereses)
        return Orquestador(
            Analista(vocabulario, entrevistador, opciones=opciones, regiones=MAPA_REGIONES),
            Buscador(catalogo),
            Explicador(),
            Verificador(),
            repositorio=catalogo,
            entrevistador=entrevistador,
            segundos=global_timeout_seconds,
        )

    cliente = llm_cliente
    if cliente is None:
        info = inspeccionar_ollama_local(ollama_base_url)
        modelo = (modelo_local or info.get("modelo_sugerido") or MODELO_OLLAMA_SUGERIDO).strip()
        if not info.get("disponible"):
            log.warning("Ollama local no responde al iniciar (%s); las llamadas activarán respaldo hasta que esté activo", ollama_base_url)
        cliente = crear_cliente_ollama_local(modelo=modelo, base_url=ollama_base_url)

    verificador_llm = os.getenv("TURUMBO_OLLAMA_VERIFICADOR_LLM", "false").strip().lower() == "true"
    entrevistador = Entrevistador(cliente, vocabulario.intereses)
    explicador = Explicador(cliente, autorizar_envio=bool(autorizar_redaccion_ollama))
    verificador = Verificador(cliente, autorizar_envio=bool(autorizar_redaccion_ollama and verificador_llm))
    return Orquestador(
        Analista(vocabulario, entrevistador, opciones=opciones, regiones=MAPA_REGIONES),
        Buscador(catalogo),
        explicador,
        verificador,
        repositorio=catalogo,
        entrevistador=entrevistador,
        segundos=120.0 if global_timeout_seconds is None else global_timeout_seconds,
    )


def crear_orientacion_externa_sintetica(
    catalogo_sintetico,
    *,
    vocabulario: Vocabulario,
    opciones=None,
    llm_cliente=None,
    proveedor: str | None = None,
    modelo: str | None = None,
    env=None,
    fabrica=LLMClient,
    autorizar_redaccion: bool = True,
    global_timeout_seconds: float = 30.0,
):
    """Construye flujo con proveedor externo exclusivamente sobre fixtures sintéticas sin Manantial."""
    if isinstance(catalogo_sintetico, CatalogoCSV):
        raise ValueError("Proveedores externos bloqueados para catálogos CSV de Manantial")
    vocab = _enriquecer_vocabulario(vocabulario, opciones)
    cliente = llm_cliente or crear_cliente_externo_configurado(
        proveedor=proveedor,
        modelo=modelo,
        env=env,
        solo_sintetico=True,
        fabrica=fabrica,
    )
    entrevistador = Entrevistador(cliente, vocab.intereses)
    return Orquestador(
        Analista(vocab, entrevistador, opciones=opciones, regiones=MAPA_REGIONES),
        Buscador(catalogo_sintetico),
        Explicador(cliente, autorizar_envio=bool(autorizar_redaccion)),
        Verificador(cliente, autorizar_envio=bool(autorizar_redaccion)),
        repositorio=catalogo_sintetico,
        entrevistador=entrevistador,
        segundos=global_timeout_seconds,
    )
