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
    crear_cliente_para_agente,
    inspeccionar_ollama_local,
    validar_autorizacion_hibrido_demo_abierto,
    validar_autorizacion_hibrido_jurado,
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
    autorizar_verificador_llm: bool = True,
    global_timeout_seconds: float = 30.0,
    max_llamadas: int | None = None,
):
    """Construye flujo con proveedor externo exclusivamente sobre fixtures sintéticas sin Manantial."""
    if isinstance(catalogo_sintetico, CatalogoCSV):
        raise ValueError("Proveedores externos bloqueados para catálogos CSV de Manantial")
    vocab = _enriquecer_vocabulario(vocabulario, opciones)
    if llm_cliente is not None:
        ent_chat = Entrevistador(llm_cliente, vocab.intereses, vocabulario=vocab)
        ent_analista = ent_chat
        cli_exp = llm_cliente
        cli_ver = llm_cliente
    elif proveedor is not None or modelo is not None:
        cliente = crear_cliente_externo_configurado(
            proveedor=proveedor,
            modelo=modelo,
            env=env,
            solo_sintetico=True,
            fabrica=fabrica,
        )
        ent_chat = Entrevistador(cliente, vocab.intereses, vocabulario=vocab)
        ent_analista = ent_chat
        cli_exp = cliente
        cli_ver = cliente
    else:
        ent_chat = Entrevistador(crear_cliente_para_agente("entrevistador", env, fabrica=fabrica), vocab.intereses, vocabulario=vocab)
        ent_analista = Entrevistador(crear_cliente_para_agente("analista", env, fabrica=fabrica), vocab.intereses, vocabulario=vocab)
        cli_exp = crear_cliente_para_agente("explicador", env, fabrica=fabrica)
        cli_ver = crear_cliente_para_agente("verificador", env, fabrica=fabrica)

    return Orquestador(
        Analista(vocab, ent_analista, opciones=opciones, regiones=MAPA_REGIONES),
        Buscador(catalogo_sintetico),
        Explicador(cli_exp, autorizar_envio=bool(autorizar_redaccion)),
        Verificador(cli_ver, autorizar_envio=bool(autorizar_redaccion and autorizar_verificador_llm)),
        repositorio=catalogo_sintetico,
        entrevistador=ent_chat,
        segundos=global_timeout_seconds,
        max_llamadas=max_llamadas,
    )


def _crear_orientacion_hibrida(
    ruta=RUTA_CARRERAS,
    *,
    validador,
    opciones=None,
    env=None,
    llm_cliente=None,
    fabrica=LLMClient,
    global_timeout_seconds: float | None = None,
    max_llamadas: int | None = None,
):
    """Construye flujo híbrido: entrevista externa mínima; catálogo, ranking y explicación 100% locales."""
    efectivos = validador(os.environ if env is None else env)
    catalogo = cargar_catalogo(ruta)
    vocabulario = _enriquecer_vocabulario(vocabulario_manantial(catalogo), opciones)

    if llm_cliente is not None:
        ent_chat = Entrevistador(llm_cliente, vocabulario.intereses, vocabulario=vocabulario)
        ent_analista = ent_chat
    else:
        ent_chat = Entrevistador(
            crear_cliente_para_agente("entrevistador", efectivos, fabrica=fabrica),
            vocabulario.intereses,
            vocabulario=vocabulario,
        )
        ent_analista = Entrevistador(
            crear_cliente_para_agente("analista", efectivos, fabrica=fabrica),
            vocabulario.intereses,
            vocabulario=vocabulario,
        )

    timeout = (
        float(efectivos.get("LLM_GLOBAL_TIMEOUT_SECONDS", "25"))
        if global_timeout_seconds is None
        else global_timeout_seconds
    )
    limite = (
        int(efectivos.get("LLM_GLOBAL_MAX_CALLS", "6"))
        if max_llamadas is None
        else max_llamadas
    )
    return Orquestador(
        Analista(vocabulario, ent_analista, opciones=opciones, regiones=MAPA_REGIONES),
        Buscador(catalogo),
        Explicador(),
        Verificador(),
        repositorio=catalogo,
        entrevistador=ent_chat,
        segundos=timeout,
        max_llamadas=limite,
    )


def crear_orientacion_hibrida_jurado(
    ruta=RUTA_CARRERAS,
    *,
    opciones=None,
    env=None,
    llm_cliente=None,
    fabrica=LLMClient,
    global_timeout_seconds: float | None = None,
    max_llamadas: int | None = None,
):
    """Construye flujo híbrido protegido con token para entrevista externa mínima del jurado."""
    return _crear_orientacion_hibrida(
        ruta,
        validador=validar_autorizacion_hibrido_jurado,
        opciones=opciones,
        env=env,
        llm_cliente=llm_cliente,
        fabrica=fabrica,
        global_timeout_seconds=global_timeout_seconds,
        max_llamadas=max_llamadas,
    )


def crear_orientacion_hibrida_demo_abierto(
    ruta=RUTA_CARRERAS,
    *,
    opciones=None,
    env=None,
    llm_cliente=None,
    fabrica=LLMClient,
    global_timeout_seconds: float | None = None,
    max_llamadas: int | None = None,
):
    """Construye flujo híbrido de demostración abierta sin contraseña autorizado expresamente."""
    return _crear_orientacion_hibrida(
        ruta,
        validador=validar_autorizacion_hibrido_demo_abierto,
        opciones=opciones,
        env=env,
        llm_cliente=llm_cliente,
        fabrica=fabrica,
        global_timeout_seconds=global_timeout_seconds,
        max_llamadas=max_llamadas,
    )
