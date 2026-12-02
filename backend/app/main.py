"""API HTTP de TuRumbo (integración Backend e IA).

Expone el flujo de TuRumbo siguiendo docs/contrato-api-integracion.md, docs/api-rol-a.md,
docs/chat-vocacional.md y docs/propuesta-aclaracion-opcional.md:

- POST /api/orientar                                    Solicitud -> OrientacionPublica | ApoyoPublico (o con aclaración si ?ofrecer_aclaracion=true)
- POST /api/orientaciones/{continuacion_id}/aclaraciones RespuestaAclaracion -> aclaración opcional v1
- POST /api/reaccion                                    ReaccionSolicitud -> ReaccionPublica | ApoyoPublico
- POST /api/conversaciones                              inicia SesionConversacion sobre el banco configurado (11 preguntas adaptativas por defecto)
- GET  /api/conversaciones/{conversacion_id}            vista actual de la conversación
- POST /api/conversaciones/{conversacion_id}/respuestas  RespuestaChat -> siguiente pregunta/reacción/apoyo
- POST /api/conversaciones/{conversacion_id}/orientar   orienta tras completar el cuestionario (+ aclaración opcional)
- POST /api/conversaciones/{conversacion_id}/aclaraciones RespuestaAclaracion -> aclara resultados del chat
- GET  /api/demo/{id}                                   P01..P10 de los perfiles ficticios de Manantial
- GET  /api/salud                                       estado del servicio (sin datos)

Reglas del contrato que aplica esta capa:
- Nunca se devuelve el estado interno del grafo: solo las proyecciones de contrato_publico y vistas públicas.
- Diferencia explícitamente inferencia determinista, Ollama local en loopback y proveedores externos sintéticos.
- 422 ENTRADA_INVALIDA: esquema inválido, datos personales, opciones desconocidas o instrucciones maliciosas.
- 409 CONFLICTO_ESTADO: turno repetido/desactualizado o acción incompatible con el estado de sesión.
- 410 SESION_CADUCADA: sesión inexistente o expirada en memoria.
- 503 ORIENTACION_NO_DISPONIBLE: timeout, catálogo ausente/inconsistente o sin respuesta verificada.
- Nunca se devuelve str(exc) ni la entrada enviada; los CSV no se exponen como archivos estáticos.

Ejecutar (desde la raíz del repo, con los CSV autorizados en data/):
    uvicorn app.main:app --app-dir backend --reload
Modo Ollama local explícito:
    $env:TURUMBO_MODO_IA='ollama_local'
    uvicorn app.main:app --app-dir backend --port 8000
Swagger: http://localhost:8000/docs
"""
from __future__ import annotations

import asyncio
from collections import OrderedDict
from contextlib import asynccontextmanager
import csv
import hmac
import inspect
import logging
import os
from pathlib import Path
import secrets
from threading import Lock
import time
from typing import Annotated, Any, Mapping, Union

from fastapi import Body, FastAPI, Path as Ruta, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.aclaraciones import RespuestaAclaracion, SesionAclaracion, diagnostico_desde_buscador
from app.agentes.analista import adaptar_perfil_csv
from app.agentes.entrevistador import (
    _es_endpoint_ollama_local,
    abrir_traza_reaccion,
    cerrar_traza_reaccion,
)
from app.catalogo_manantial import RUTA_PERFILES
from app.conocimiento import CatalogoCSV
from app.contrato_publico import (
    ApoyoPublico,
    ErrorPublico,
    OrientacionPublica,
    ReaccionPublica,
    ReaccionSolicitud,
    error_publico,
    orientacion_publica,
    reaccion_publica,
)
from app.dialogo import BancoPreguntas, RespuestaChat, SesionConversacion
from app.modelos import Modelo, Solicitud
from app.proveedores import (
    HIBRIDO_CAMPOS_PERMITIDOS,
    MODOS_HIBRIDOS,
    MODOS_IA_HTTP,
    OLLAMA_BASE_LOCAL,
    combinar_entorno_externo_seguro,
)
from app.seguridad import necesita_apoyo, validar_texto
from app.workflows.nodos import ErrorOrientacion, textos_entrada

log = logging.getLogger("turumbo.api")

ORIGENES_POR_DEFECTO = "http://localhost:5173,http://127.0.0.1:5173"  # Vite
RUTA_BANCO_DEMO = Path(__file__).resolve().parents[1] / "fixtures" / "banco-demo.json"
RUTA_BANCO_POR_DEFECTO = Path(__file__).resolve().parents[1] / "fixtures" / "banco-turumbo.json"

ENTRADA_INVALIDA = "ENTRADA_INVALIDA"
NO_DISPONIBLE = "ORIENTACION_NO_DISPONIBLE"
CONFLICTO_ESTADO = "CONFLICTO_ESTADO"
SESION_CADUCADA = "SESION_CADUCADA"

RESPUESTAS_ERROR = {
    422: {"model": ErrorPublico, "description": "Entrada inválida (esquema, datos personales u opciones desconocidas)."},
    503: {"model": ErrorPublico, "description": "No se pudo preparar una respuesta verificada."},
}

RESPUESTAS_SESION = {
    **RESPUESTAS_ERROR,
    409: {"description": "Turno repetido/desactualizado o estado incompatible con la acción."},
    410: {"description": "Sesión inexistente o caducada."},
}

EJEMPLOS_ORIENTAR = {
    "entrevista_turumbo": {
        "summary": "Entrevista definitiva (bloques A/B/C)",
        "value": {
            "escenarios": [
                {"id": "a1", "opciones": ["A"]},
                {"id": "a2", "opciones": ["A"]},
                {"id": "a3", "opciones": ["A"]},
                {"id": "a4", "opciones": ["D"]},
                {"id": "a5", "opciones": ["C"]},
                {"id": "b1_arte_diseno", "opciones": ["B"]},
                {"id": "b2_arte_diseno", "opciones": ["B"]},
            ],
            "notas": {"Matemática": "A", "Arte y Cultura": "AD"},
            "presupuesto_rango": "0-500",
            "preferencia": "programa técnico",
            "preocupacion": "Que sea muy caro",
        },
    },
    "directo": {
        "summary": "Intereses y notas directos",
        "value": {
            "intereses": ["programar"],
            "fortalezas": ["lógica"],
            "notas": {"Matemática": "AD", "Comunicación": "A"},
            "presupuesto_mensual_soles": 600,
            "preferencia": "universidad",
        },
    },
    "vacio": {"summary": "Sin datos (resultado exploratorio)", "value": {}},
}

EJEMPLO_REACCION = {
    "bloque_a": {
        "summary": "Respuesta con texto libre en Bloque A",
        "value": {"pregunta_id": "a1", "texto_libre": "Salgo a jugar fútbol con mis amigos"},
    },
    "legado": {
        "summary": "Compatibilidad con IDs e1-e8",
        "value": {"pregunta_id": "e3", "texto_libre": "Me gusta arreglar cosas en casa"},
    },
}


class ErrorSesionPublico(Modelo):
    estado: str = "error"
    codigo: str
    mensaje: str


class _AlmacenSesiones:
    """Almacén efímero acotado en memoria del proceso con TTL y exclusión de acceso."""

    def __init__(self, *, max_sesiones: int = 256, ttl_segundos: float = 1800.0):
        self._max = max_sesiones
        self._ttl = ttl_segundos
        self._lock = Lock()
        self._items: OrderedDict[str, tuple[float, Any]] = OrderedDict()

    def _limpiar(self, ahora: float) -> None:
        expiradas = [k for k, (ts, _) in self._items.items() if ahora - ts > self._ttl]
        for k in expiradas:
            self._items.pop(k, None)
        while len(self._items) >= self._max:
            self._items.popitem(last=False)

    def crear(self, sesion: Any) -> str:
        ahora = time.monotonic()
        with self._lock:
            self._limpiar(ahora)
            identificador = secrets.token_urlsafe(18)
            self._items[identificador] = (ahora, sesion)
            return identificador

    def obtener(self, identificador: str) -> Any | None:
        ahora = time.monotonic()
        with self._lock:
            entrada = self._items.get(identificador)
            if entrada is None:
                return None
            ts, sesion = entrada
            if ahora - ts > self._ttl:
                self._items.pop(identificador, None)
                return None
            self._items[identificador] = (ahora, sesion)
            self._items.move_to_end(identificador)
            return sesion


def _error(status: int, codigo: str) -> JSONResponse:
    if codigo in (ENTRADA_INVALIDA, NO_DISPONIBLE):
        return JSONResponse(status_code=status, content=error_publico(codigo))
    mensaje = (
        "La sesión ya no está disponible o caducó. Inicia un nuevo recorrido."
        if codigo == SESION_CADUCADA
        else "Esta acción no corresponde al turno o estado actual de la sesión."
    )
    return JSONResponse(status_code=status, content=ErrorSesionPublico(codigo=codigo, mensaje=mensaje).model_dump())


def _origenes() -> list[str]:
    valor = os.getenv("TURUMBO_CORS_ORIGENES", ORIGENES_POR_DEFECTO)
    return [o.strip() for o in valor.split(",") if o.strip()]


def _cargar_perfiles(ruta) -> dict[str, dict]:
    if not ruta.exists():
        return {}
    with ruta.open(encoding="utf-8-sig", newline="") as archivo:
        return {fila["id"]: fila for fila in csv.DictReader(archivo)}


def _cargar_banco(ruta: Path | None = None) -> BancoPreguntas | None:
    destino = ruta or Path(os.getenv("TURUMBO_BANCO_PREGUNTAS") or str(RUTA_BANCO_POR_DEFECTO))
    if not destino.exists():
        log.warning("Banco de preguntas no encontrado en ruta configurada")
        return None
    try:
        return BancoPreguntas.cargar(destino)
    except Exception:
        log.exception("No se pudo validar el banco de preguntas configurado")
        return None


def _modo_ia_configurado(modo_ia: str | None = None) -> str:
    elegido = (modo_ia if modo_ia is not None else os.getenv("TURUMBO_MODO_IA", "determinista")).strip().lower()
    if elegido not in MODOS_IA_HTTP:
        raise ValueError(
            "TURUMBO_MODO_IA debe ser determinista, ollama_local, externo_sintetico, hibrido_jurado o hibrido_demo_abierto"
        )
    return elegido


def _ip_cliente(request: Request) -> str:
    cf_ip = (request.headers.get("cf-connecting-ip") or "").strip()
    if cf_ip:
        return cf_ip
    xff = (request.headers.get("x-forwarded-for") or "").strip()
    if xff:
        primera = xff.split(",")[0].strip()
        if primera:
            return primera
    return request.client.host if request.client and request.client.host else "desconocido"


class _ControlAccesoHibrido:
    """Control de acceso y cuota en memoria para modos híbridos (con token o demo abierta autorizada)."""

    def __init__(self, env: Mapping[str, str] | None = None, *, requiere_token: bool = True):
        datos = os.environ if env is None else env
        self._lock = Lock()
        self.requiere_token = requiere_token
        self.token_esperado = (datos.get("TURUMBO_JURADO_ACCESS_TOKEN") or "").strip()
        aprobado_modo = (
            len(self.token_esperado) >= 16
            if requiere_token
            else (datos.get("TURUMBO_DEMO_SIN_TOKEN_AUTORIZADA") or "").strip().lower() == "true"
        )
        self.habilitado = (
            (datos.get("LLM_EXTERNAL_APPROVED") or "").strip().lower() == "true"
            and (datos.get("TURUMBO_HIBRIDO_CAMPOS_AUTORIZADOS") or "").strip().lower() == HIBRIDO_CAMPOS_PERMITIDOS
            and (datos.get("LLM_STUDENT_PRODUCTION_APPROVED") or "").strip().lower() == "false"
            and (datos.get("LANGSMITH_TRACING") or "").strip().lower() == "false"
            and aprobado_modo
        )
        try:
            self.max_por_ip_minuto = max(1, int(datos.get("TURUMBO_JURADO_RPM", "20")))
        except ValueError:
            self.max_por_ip_minuto = 20
        try:
            self.max_llamadas_globales = max(0, int(datos.get("TURUMBO_JURADO_MAX_GLOBAL_CALLS", "120")))
        except ValueError:
            self.max_llamadas_globales = 120
        try:
            self.max_llamadas_sesion = max(0, int(datos.get("TURUMBO_JURADO_MAX_SESSION_CALLS", "10")))
        except ValueError:
            self.max_llamadas_sesion = 10
        self.llamadas_globales = 0
        self._ventanas_ip: dict[str, list[float]] = {}

    def autorizar_llamada_externa(self, request: Request) -> bool:
        if not self.habilitado:
            return False
        if self.requiere_token:
            token = (request.headers.get("X-TuRumbo-Jurado-Token") or "").strip()
            if not token or not hmac.compare_digest(token.encode("utf-8"), self.token_esperado.encode("utf-8")):
                return False
        ip = _ip_cliente(request)
        ahora = time.monotonic()
        with self._lock:
            if self.llamadas_globales >= self.max_llamadas_globales:
                return False
            recientes = [t for t in self._ventanas_ip.get(ip, ()) if ahora - t < 60.0]
            if len(recientes) >= self.max_por_ip_minuto:
                self._ventanas_ip[ip] = recientes
                return False
            recientes.append(ahora)
            self._ventanas_ip[ip] = recientes
            self.llamadas_globales += 1
            return True


def _construir_flujo_respaldo(flujo_actual):
    """Construye flujo determinista local reutilizando catálogo y vocabulario ya cargados."""
    if flujo_actual is None:
        return None
    analista = getattr(flujo_actual, "analista", None)
    buscador = getattr(flujo_actual, "buscador", None)
    if analista is None or buscador is None:
        return flujo_actual
    from app.agentes.analista import Analista
    from app.agentes.entrevistador import Entrevistador
    from app.agentes.explicador import Explicador
    from app.agentes.verificador import Verificador
    from app.integracion import InterpreteLocal
    from app.orquestador import Orquestador

    vocab = analista.vocabulario
    entrevistador_local = Entrevistador(InterpreteLocal(), vocab.intereses, vocabulario=vocab)
    return Orquestador(
        Analista(vocab, entrevistador_local, opciones=analista.opciones, regiones=analista.regiones),
        buscador,
        Explicador(),
        Verificador(),
        repositorio=getattr(buscador, "repositorio", None),
        entrevistador=entrevistador_local,
    )


def _tipo_catalogo_desde(flujo_actual, banco_actual: BancoPreguntas | None) -> str:
    repo = getattr(getattr(flujo_actual, "buscador", None), "repositorio", None) or getattr(
        flujo_actual, "repositorio", None
    )
    if isinstance(repo, CatalogoCSV):
        return "manantial"
    if banco_actual is not None and banco_actual.demostracion:
        return "sintetico"
    if repo is not None:
        return "sintetico"
    return "desconocido"


def _crear_flujo_externo_sintetico(banco: BancoPreguntas | None):
    """Construye flujo con proveedor externo exclusivamente sobre fixtures sintéticas (sin Manantial)."""
    from app.chat_interactivo import crear_catalogo_laboratorio
    from app.integracion import crear_orientacion_externa_sintetica
    from app.vocabulario import Vocabulario

    if banco is None or not banco.demostracion:
        log.error("Modo externo_sintetico bloqueado: requiere un banco marcado como demostración")
        return None
    ruta_env = Path(__file__).resolve().parents[1] / ".env"
    try:
        valores = combinar_entorno_externo_seguro(ruta_env)
        catalogo = crear_catalogo_laboratorio()
        etiquetas = {
            e.strip()
            for d in catalogo.snapshot().values()
            for e in str(d.get("intereses_afines", "")).split(";")
            if e.strip()
        }
        vocab = Vocabulario(etiquetas)
        return crear_orientacion_externa_sintetica(
            catalogo,
            vocabulario=vocab,
            opciones=banco.mapa_opciones(),
            env=valores,
            autorizar_redaccion=valores.get("TURUMBO_EXTERNO_REDACCION", "true").strip().lower() != "false",
            autorizar_verificador_llm=valores.get("TURUMBO_EXTERNO_VERIFICADOR_LLM", "true").strip().lower() != "false",
            global_timeout_seconds=float(valores.get("LLM_GLOBAL_TIMEOUT_SECONDS", "30")),
            max_llamadas=int(valores.get("LLM_GLOBAL_MAX_CALLS", "6")),
        )
    except Exception:
        log.exception("No se pudo inicializar el modo externo_sintetico con las variables configuradas")
        return None


def _crear_flujo_local(banco: BancoPreguntas | None = None, *, modo_ia: str | None = None):
    """Crea el flujo real diferenciando determinista, Ollama local loopback, externo sintético o híbrido."""
    from app.integracion import (
        crear_orientacion_hibrida_demo_abierto,
        crear_orientacion_hibrida_jurado,
        crear_orientacion_local,
    )

    modo = _modo_ia_configurado(modo_ia)
    if modo == "externo_sintetico":
        banco_ext = banco if banco is not None else _cargar_banco(
            Path(os.getenv("TURUMBO_BANCO_PREGUNTAS") or str(RUTA_BANCO_DEMO))
        )
        return _crear_flujo_externo_sintetico(banco_ext)
    if modo in MODOS_HIBRIDOS:
        os.environ["LANGSMITH_TRACING"] = "false"
        os.environ["LANGCHAIN_TRACING_V2"] = "false"
        banco_activo = banco if banco is not None else _cargar_banco()
        opciones = banco_activo.mapa_opciones() if banco_activo is not None else None
        fabrica_hibrida = (
            crear_orientacion_hibrida_demo_abierto
            if modo == "hibrido_demo_abierto"
            else crear_orientacion_hibrida_jurado
        )
        try:
            return fabrica_hibrida(opciones=opciones)
        except FileNotFoundError:
            log.warning("Catálogo no disponible: coloca los CSV autorizados en data/")
            return None
        except ValueError:
            log.exception("Configuración inválida de modo %s", modo)
            return None
    if modo == "ollama_local":
        os.environ["LANGSMITH_TRACING"] = "false"
        os.environ["LANGCHAIN_TRACING_V2"] = "false"

    banco_activo = banco if banco is not None else _cargar_banco()
    opciones = banco_activo.mapa_opciones() if banco_activo is not None else None
    try:
        return crear_orientacion_local(
            opciones=opciones,
            modo_ia=modo,
            modelo_local=os.getenv("TURUMBO_OLLAMA_MODELO") or None,
            ollama_base_url=os.getenv("TURUMBO_OLLAMA_BASE_URL") or OLLAMA_BASE_LOCAL,
            autorizar_redaccion_ollama=os.getenv("TURUMBO_OLLAMA_REDACCION", "true").strip().lower() != "false",
        )
    except FileNotFoundError:
        log.warning("Catálogo no disponible: coloca los CSV autorizados en data/")
        return None
    except ValueError:
        log.exception("Configuración inválida de IA local")
        return None


def _llamar_fabrica(fabrica, banco: BancoPreguntas | None, modo_ia: str):
    try:
        params = inspect.signature(fabrica).parameters
    except (TypeError, ValueError):
        params = {}
    kwargs = {}
    if "banco" in params:
        kwargs["banco"] = banco
    if "modo_ia" in params:
        kwargs["modo_ia"] = modo_ia
    return fabrica(**kwargs)


def _error_sesion(exc: ValueError) -> JSONResponse:
    texto = str(exc)
    if any(
        clave in texto
        for clave in (
            "cerrado",
            "desactualizado",
            "repetido",
            "ya se inició",
            "No hay una aclaración",
            "lista para orientar",
            "faltan respuestas",
            "finalizada",
        )
    ):
        return _error(409, CONFLICTO_ESTADO)
    return _error(422, ENTRADA_INVALIDA)


def _origen_desde_resultado_orientacion(resultado: dict, modo_activo: str) -> str:
    if modo_activo == "determinista":
        return "determinista"
    if resultado.get("estado") == "apoyo":
        return "determinista"
    if resultado.get("respaldo"):
        return "respaldo"
    if int(resultado.get("llamadas", 0) or 0) > 0:
        return "llm"
    return "determinista"


def _fijar_cabeceras_ia(response: Response, modo_activo: str, origen: str) -> None:
    response.headers["X-TuRumbo-IA-Modo"] = modo_activo
    response.headers["X-TuRumbo-IA-Origen"] = origen


def crear_app(
    flujo=None,
    *,
    perfiles: dict[str, dict] | None = None,
    fabrica=_crear_flujo_local,
    banco: BancoPreguntas | None = None,
    modo_ia: str | None = None,
    flujo_respaldo=None,
    config_hibrida: Mapping[str, str] | None = None,
) -> FastAPI:
    """`flujo` debe ofrecer aorientar(entrada) y areaccionar(pregunta_id, texto_libre).
    Si no se pasa, se crea una vez al arrancar con `fabrica`."""
    modo_activo = _modo_ia_configurado(modo_ia)

    @asynccontextmanager
    async def ciclo(app: FastAPI):
        if app.state.banco is None:
            ruta_banco = (
                Path(os.getenv("TURUMBO_BANCO_PREGUNTAS") or str(RUTA_BANCO_DEMO))
                if app.state.modo_ia == "externo_sintetico"
                else None
            )
            app.state.banco = _cargar_banco(ruta_banco)
        if app.state.flujo is None:
            app.state.flujo = _llamar_fabrica(fabrica, app.state.banco, app.state.modo_ia)
        if app.state.flujo_respaldo is None and app.state.flujo is not None and app.state.modo_ia in MODOS_HIBRIDOS:
            app.state.flujo_respaldo = _construir_flujo_respaldo(app.state.flujo)
        if app.state.perfiles is None:
            app.state.perfiles = {} if app.state.modo_ia == "externo_sintetico" else _cargar_perfiles(RUTA_PERFILES)
        yield

    app = FastAPI(
        title="TuRumbo API",
        version="1.1.0",
        description=(
            "Orientación vocacional para estudiantes de 4.º y 5.º de secundaria. "
            "Soporta banco adaptativo definitivo de 11 preguntas (Bloques A/B/C) y banco demo de 8 preguntas, "
            "diferenciando ejecución determinista, Ollama local loopback, modo híbrido para jurado/demo y pruebas sintéticas externas. "
            "Ante señales de riesgo se responde `estado: apoyo` (HTTP 200). "
            "Contrato: docs/contrato-api-integracion.md y docs/api-rol-a.md."
        ),
        lifespan=ciclo,
    )
    app.state.flujo = flujo
    app.state.flujo_respaldo = (
        flujo_respaldo
        if flujo_respaldo is not None
        else (_construir_flujo_respaldo(flujo) if flujo is not None and modo_activo in MODOS_HIBRIDOS else None)
    )
    app.state.control_hibrido = _ControlAccesoHibrido(
        config_hibrida,
        requiere_token=(modo_activo != "hibrido_demo_abierto"),
    )
    app.state.perfiles = perfiles
    app.state.banco = banco
    app.state.modo_ia = modo_activo
    try:  # tiempo que una conversación queda retomable con "Continuar" (minutos; 120 por defecto)
        ttl_chat = max(1.0, float(os.getenv("TURUMBO_SESION_TTL_MIN", "120"))) * 60
    except ValueError:
        ttl_chat = 120 * 60.0
    app.state.sesiones_chat = _AlmacenSesiones(ttl_segundos=ttl_chat)
    app.state.sesiones_aclaracion = _AlmacenSesiones()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_origenes(),
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Accept", "X-TuRumbo-Jurado-Token"],
        expose_headers=["X-TuRumbo-IA-Modo", "X-TuRumbo-IA-Origen", "X-TuRumbo-Catalogo"],
    )

    @app.exception_handler(RequestValidationError)
    async def entrada_invalida(request: Request, exc: RequestValidationError):
        return _error(422, ENTRADA_INVALIDA)

    async def _ejecutar(
        llamada,
        proyectar,
        response: Response | None = None,
        origen_resolver=None,
        flujo_objetivo=None,
    ):
        flujo_actual = flujo_objetivo if flujo_objetivo is not None else app.state.flujo
        if flujo_actual is None:
            return _error(503, NO_DISPONIBLE)
        try:
            resultado = await llamada(flujo_actual)
        except asyncio.CancelledError:
            raise
        except ValueError:
            return _error(422, ENTRADA_INVALIDA)
        except ErrorOrientacion:
            return _error(503, NO_DISPONIBLE)
        except Exception:
            log.exception("Fallo interno al orientar")
            return _error(503, NO_DISPONIBLE)
        try:
            cuerpo = proyectar(resultado)
        except Exception:
            log.exception("Resultado no proyectable al contrato público")
            return _error(503, NO_DISPONIBLE)
        if response is not None:
            origen = origen_resolver(resultado) if origen_resolver else app.state.modo_ia
            _fijar_cabeceras_ia(response, app.state.modo_ia, origen)
        return cuerpo

    def _diagnosticador():
        buscador = getattr(app.state.flujo, "buscador", None)
        return diagnostico_desde_buscador(buscador) if buscador is not None else None

    @app.post(
        "/api/orientar",
        tags=["orientación"],
        responses=RESPUESTAS_ERROR,
        response_model=Union[OrientacionPublica, ApoyoPublico, dict[str, Any]],
        summary="Procesa la entrevista y devuelve hasta tres caminos verificados",
    )
    async def orientar(
        request: Request,
        response: Response,
        solicitud: Annotated[Solicitud, Body(openapi_examples=EJEMPLOS_ORIENTAR)],
        ofrecer_aclaracion: Annotated[bool, Query(description="Si es true, abre una sesión opcional de aclaración tras resultados.")] = False,
    ):
        entrada = solicitud.model_dump()
        flujo_objetivo = app.state.flujo
        if app.state.modo_ia in MODOS_HIBRIDOS:
            tiene_texto = any((e.texto_libre or "").strip() for e in solicitud.escenarios)
            if not tiene_texto or not app.state.control_hibrido.autorizar_llamada_externa(request):
                flujo_objetivo = app.state.flujo_respaldo or app.state.flujo

        if not ofrecer_aclaracion:
            return await _ejecutar(
                lambda f: f.aorientar(entrada),
                orientacion_publica,
                response=response,
                origen_resolver=lambda r: _origen_desde_resultado_orientacion(r, app.state.modo_ia),
                flujo_objetivo=flujo_objetivo,
            )

        if flujo_objetivo is None:
            return _error(503, NO_DISPONIBLE)
        try:
            resultado = await flujo_objetivo.aorientar(entrada)
        except asyncio.CancelledError:
            raise
        except ValueError:
            return _error(422, ENTRADA_INVALIDA)
        except ErrorOrientacion:
            return _error(503, NO_DISPONIBLE)
        except Exception:
            log.exception("Fallo interno al orientar con aclaración")
            return _error(503, NO_DISPONIBLE)

        _fijar_cabeceras_ia(response, app.state.modo_ia, _origen_desde_resultado_orientacion(resultado, app.state.modo_ia))
        if resultado.get("estado") == "apoyo":
            return orientacion_publica(resultado)
        try:
            sesion = await asyncio.to_thread(
                SesionAclaracion,
                flujo_objetivo,
                resultado,
                diagnosticar=_diagnosticador(),
                habilitar=True,
            )
            estado = sesion.estado_publico()
            continuacion_id = app.state.sesiones_aclaracion.crear(sesion) if estado.get("necesita_aclaracion") else None
            return {
                "resultado": sesion.resultado_publico(),
                "aclaracion": estado,
                "continuacion_id": continuacion_id,
            }
        except Exception:
            log.exception("No se pudo iniciar la sesión opcional de aclaración")
            return _error(503, NO_DISPONIBLE)

    @app.post(
        "/api/orientaciones/{continuacion_id}/aclaraciones",
        tags=["aclaraciones"],
        responses=RESPUESTAS_SESION,
        summary="Responde u omite una pregunta opcional de aclaración sobre resultados previos",
    )
    async def aclarar_orientacion(continuacion_id: str, cuerpo: RespuestaAclaracion):
        sesion = app.state.sesiones_aclaracion.obtener(continuacion_id)
        if sesion is None:
            return _error(410, SESION_CADUCADA)
        try:
            estado = await asyncio.to_thread(sesion.continuar, cuerpo.model_dump())
            return {
                "continuacion_id": continuacion_id,
                "resultado": sesion.resultado_publico(),
                "aclaracion": estado,
            }
        except ValueError as exc:
            return _error_sesion(exc)
        except Exception:
            log.exception("Fallo interno en aclaración opcional")
            return _error(503, NO_DISPONIBLE)

    @app.post(
        "/api/reaccion",
        tags=["entrevista"],
        responses=RESPUESTAS_ERROR,
        response_model=Union[ReaccionPublica, ApoyoPublico],
        summary="Reacción corta de Rumbo a una respuesta de texto libre",
    )
    async def reaccion(
        request: Request,
        response: Response,
        solicitud: Annotated[ReaccionSolicitud, Body(openapi_examples=EJEMPLO_REACCION)],
    ):
        slot_traza, token_traza = abrir_traza_reaccion()
        flujo_objetivo = app.state.flujo
        if app.state.modo_ia in MODOS_HIBRIDOS:
            if not app.state.control_hibrido.autorizar_llamada_externa(request):
                flujo_objetivo = app.state.flujo_respaldo or app.state.flujo

        def _resolver_origen_reaccion(resultado: dict) -> str:
            if app.state.modo_ia == "determinista":
                return "determinista"
            if slot_traza.get("pregunta_id") == solicitud.pregunta_id:
                return str(slot_traza.get("origen") or "determinista")
            return "determinista"

        try:
            return await _ejecutar(
                lambda f: f.areaccionar(solicitud.pregunta_id, solicitud.texto_libre),
                reaccion_publica,
                response=response,
                origen_resolver=_resolver_origen_reaccion,
                flujo_objetivo=flujo_objetivo,
            )
        finally:
            cerrar_traza_reaccion(token_traza)

    @app.post(
        "/api/conversaciones",
        tags=["conversación"],
        responses=RESPUESTAS_ERROR,
        summary="Inicia una sesión adaptativa de conversación sobre el banco configurado",
    )
    async def iniciar_conversacion(response: Response):
        flujo_actual = app.state.flujo
        banco_actual = app.state.banco
        if flujo_actual is None or banco_actual is None or getattr(flujo_actual, "entrevistador", None) is None:
            return _error(503, NO_DISPONIBLE)
        if app.state.modo_ia == "externo_sintetico" and not banco_actual.demostracion:
            return _error(503, NO_DISPONIBLE)
        try:
            llm_ent = getattr(flujo_actual.entrevistador, "llm", None)
            permitir_local = app.state.modo_ia == "ollama_local" and _es_endpoint_ollama_local(llm_ent)
            permitir_sint = app.state.modo_ia == "externo_sintetico" and banco_actual.demostracion
            permitir_hibrido = app.state.modo_ia in MODOS_HIBRIDOS
            repositorio = getattr(getattr(flujo_actual, "buscador", None), "repositorio", None)
            sesion = await asyncio.to_thread(
                SesionConversacion,
                banco_actual,
                flujo_actual.entrevistador,
                permitir_llm_local=permitir_local,
                permitir_llm_sintetico=permitir_sint,
                permitir_hibrido_jurado=permitir_hibrido,
                modo_hibrido=app.state.modo_ia if permitir_hibrido else None,
                max_llamadas_hibridas=app.state.control_hibrido.max_llamadas_sesion,
                llm_en_alternativas=False,
                catalogo=repositorio,
            )
            cid = app.state.sesiones_chat.crear(sesion)
            vista_inicial = await asyncio.to_thread(sesion.vista)
            _fijar_cabeceras_ia(response, app.state.modo_ia, "determinista")
            return {"conversacion_id": cid, **vista_inicial}
        except ValueError:
            return _error(503, NO_DISPONIBLE)
        except Exception:
            log.exception("No se pudo iniciar la conversación")
            return _error(503, NO_DISPONIBLE)

    @app.get(
        "/api/conversaciones/{conversacion_id}",
        tags=["conversación"],
        responses=RESPUESTAS_SESION,
        summary="Consulta la pregunta o estado público actual de una conversación",
    )
    async def estado_conversacion(conversacion_id: str):
        sesion = app.state.sesiones_chat.obtener(conversacion_id)
        if sesion is None:
            return _error(410, SESION_CADUCADA)
        vista = await asyncio.to_thread(sesion.vista)
        resultado = await asyncio.to_thread(sesion.resultado_vigente)
        return {"conversacion_id": conversacion_id, **vista, "resultado": resultado}

    @app.post(
        "/api/conversaciones/{conversacion_id}/respuestas",
        tags=["conversación"],
        responses=RESPUESTAS_SESION,
        summary="Registra alternativa, texto libre, notas por curso u omisión en el turno activo",
    )
    async def responder_conversacion(request: Request, response: Response, conversacion_id: str, cuerpo: RespuestaChat):
        sesion = app.state.sesiones_chat.obtener(conversacion_id)
        if sesion is None:
            return _error(410, SESION_CADUCADA)
        autorizar_turno_llm = None
        if app.state.modo_ia in MODOS_HIBRIDOS:
            tiene_texto = bool((cuerpo.texto_libre or "").strip()) and not bool(cuerpo.omitir)
            autorizar_turno_llm = (
                app.state.control_hibrido.autorizar_llamada_externa(request) if tiene_texto else False
            )
        try:
            vista = await asyncio.to_thread(
                sesion.responder,
                cuerpo.model_dump(),
                autorizar_turno_llm=autorizar_turno_llm,
            )
            insp = await asyncio.to_thread(sesion.inspeccion_laboratorio)
            traza = insp.get("ultima_traza") or {}
            origen = traza.get("origen") or "determinista"
            log.info(
                "conversacion_turno modo=%s origen=%s pregunta=%s tokens=%s",
                app.state.modo_ia,
                origen,
                traza.get("pregunta_id", ""),
                traza.get("tokens", 0),
            )
            _fijar_cabeceras_ia(response, app.state.modo_ia, str(origen))
            return {"conversacion_id": conversacion_id, **vista}
        except ValueError as exc:
            return _error_sesion(exc)
        except Exception:
            log.exception("Fallo interno en turno de conversación")
            return _error(503, NO_DISPONIBLE)

    @app.post(
        "/api/conversaciones/{conversacion_id}/orientar",
        tags=["conversación"],
        responses=RESPUESTAS_SESION,
        summary="Genera recomendaciones verificadas tras completar el cuestionario (11 preguntas por defecto)",
    )
    async def orientar_conversacion(
        response: Response,
        conversacion_id: str,
        habilitar_aclaraciones: Annotated[bool, Query(description="Habilita aclaración opcional post-resultados si existe ambigüedad.")] = True,
    ):
        flujo_actual = app.state.flujo
        if flujo_actual is None:
            return _error(503, NO_DISPONIBLE)
        sesion = app.state.sesiones_chat.obtener(conversacion_id)
        if sesion is None:
            return _error(410, SESION_CADUCADA)
        try:
            salida = await asyncio.to_thread(
                sesion.orientar,
                flujo_actual,
                diagnosticar=_diagnosticador(),
                habilitar_aclaraciones=habilitar_aclaraciones,
            )
            insp = await asyncio.to_thread(sesion.inspeccion_laboratorio)
            res_ia = insp.get("ultimo_resultado_ia") or {}
            origen = _origen_desde_resultado_orientacion(res_ia, app.state.modo_ia)
            _fijar_cabeceras_ia(response, app.state.modo_ia, origen)
            return {"conversacion_id": conversacion_id, **salida}
        except ValueError as exc:
            return _error_sesion(exc)
        except ErrorOrientacion:
            return _error(503, NO_DISPONIBLE)
        except Exception:
            log.exception("Fallo interno al orientar conversación")
            return _error(503, NO_DISPONIBLE)

    @app.post(
        "/api/conversaciones/{conversacion_id}/aclaraciones",
        tags=["conversación"],
        responses=RESPUESTAS_SESION,
        summary="Responde u omite una aclaración opcional dentro de una conversación activa",
    )
    async def aclarar_conversacion(conversacion_id: str, cuerpo: RespuestaAclaracion):
        sesion = app.state.sesiones_chat.obtener(conversacion_id)
        if sesion is None:
            return _error(410, SESION_CADUCADA)
        try:
            salida = await asyncio.to_thread(sesion.aclarar, cuerpo.model_dump())
            return {"conversacion_id": conversacion_id, **salida}
        except ValueError as exc:
            return _error_sesion(exc)
        except Exception:
            log.exception("Fallo interno en aclaración de conversación")
            return _error(503, NO_DISPONIBLE)

    @app.get(
        "/api/demo/{perfil_id}",
        tags=["demo"],
        responses=RESPUESTAS_ERROR,
        response_model=Union[OrientacionPublica, ApoyoPublico],
        summary="Orienta con un perfil ficticio de Manantial (P01–P10), sin entrevista",
    )
    async def demo(perfil_id: Annotated[str, Ruta(pattern=r"^P(0[1-9]|10)$", examples=["P01"])]):
        if app.state.modo_ia == "externo_sintetico":
            return _error(503, NO_DISPONIBLE)
        fila = (app.state.perfiles or {}).get(perfil_id)
        if fila is None:
            return _error(503, NO_DISPONIBLE)
        entrada = adaptar_perfil_csv(fila).model_dump()
        flujo_demo = (
            app.state.flujo_respaldo or app.state.flujo
            if app.state.modo_ia in MODOS_HIBRIDOS
            else app.state.flujo
        )
        return await _ejecutar(lambda f: f.aorientar(entrada), orientacion_publica, flujo_objetivo=flujo_demo)

    def _armar_panel_tutor(flujo_actual, perfiles_dict: dict[str, dict]) -> list[dict]:
        panel = []
        for perfil_id in sorted(perfiles_dict):
            entrada = Solicitud.model_validate(adaptar_perfil_csv(perfiles_dict[perfil_id]).model_dump())
            textos = list(textos_entrada(entrada.model_dump()))
            if any(necesita_apoyo(t) for t in textos):
                continue
            for texto in textos:
                validar_texto(texto)
            perfil = flujo_actual.analista.analizar(entrada)
            if perfil.alerta_bienestar:
                continue
            carreras = flujo_actual.buscador.buscar(perfil)
            panel.append(
                {
                    "perfil_id": perfil_id,
                    "caminos": [
                        {
                            "ranking": c.ranking,
                            "carrera_id": c.carrera_id,
                            "nombre": c.datos_catalogo["nombre"],
                            "tipo": c.datos_catalogo["tipo"],
                            "opcion_para_explorar": c.opcion_para_explorar,
                        }
                        for c in carreras
                    ],
                }
            )
        return panel

    @app.get("/api/tutor", tags=["demo"], responses=RESPUESTAS_ERROR,
             summary="Panel de tutor: top 3 de los perfiles ficticios P01–P10 (sin datos personales)")
    async def tutor():
        perfiles = app.state.perfiles or {}
        flujo_tutor = (
            app.state.flujo_respaldo or app.state.flujo
            if app.state.modo_ia in MODOS_HIBRIDOS
            else app.state.flujo
        )
        if flujo_tutor is None or not perfiles:
            return _error(503, NO_DISPONIBLE)
        if getattr(app.state, "tutor", None) is None:
            try:
                if hasattr(flujo_tutor, "analista") and hasattr(flujo_tutor, "buscador"):
                    panel = await asyncio.to_thread(_armar_panel_tutor, flujo_tutor, perfiles)
                else:
                    panel = []
                    for perfil_id in sorted(perfiles):
                        resultado = await flujo_tutor.aorientar(adaptar_perfil_csv(perfiles[perfil_id]).model_dump())
                        publico = orientacion_publica(resultado)
                        if publico["estado"] != "orientacion":
                            continue  # los perfiles de apoyo no se listan
                        panel.append({"perfil_id": perfil_id, "caminos": [
                            {"ranking": c["ranking"], "carrera_id": c["carrera_id"], "nombre": c["nombre"],
                             "tipo": c["tipo"], "opcion_para_explorar": c["opcion_para_explorar"]}
                            for c in publico["caminos"]]})
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("No se pudo armar el panel de tutor")
                return _error(503, NO_DISPONIBLE)
            app.state.tutor = panel
        return {"perfiles": app.state.tutor}

    @app.get("/api/salud", tags=["servicio"], summary="Estado del servicio")
    async def salud(response: Response):
        response.headers["X-TuRumbo-IA-Modo"] = app.state.modo_ia
        response.headers["X-TuRumbo-Catalogo"] = _tipo_catalogo_desde(app.state.flujo, app.state.banco)
        return {
            "estado": "ok",
            "orientacion_disponible": app.state.flujo is not None,
            "demo_disponible": bool(app.state.perfiles),
        }

    return app


app = crear_app()
