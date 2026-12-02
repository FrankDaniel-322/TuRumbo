"""API HTTP de TuRumbo (integración Backend e IA).

Expone el flujo de TuRumbo siguiendo docs/contrato-api-integracion.md, docs/api-rol-a.md,
docs/chat-vocacional.md y docs/propuesta-aclaracion-opcional.md:

- POST /api/orientar                                    Solicitud -> OrientacionPublica | ApoyoPublico (o con aclaración si ?ofrecer_aclaracion=true)
- POST /api/orientaciones/{continuacion_id}/aclaraciones RespuestaAclaracion -> aclaración opcional v1
- POST /api/reaccion                                    ReaccionSolicitud -> ReaccionPublica | ApoyoPublico
- POST /api/conversaciones                              inicia SesionConversacion sobre banco configurado
- GET  /api/conversaciones/{conversacion_id}            vista actual de la conversación
- POST /api/conversaciones/{conversacion_id}/respuestas  RespuestaChat -> siguiente pregunta/reacción/apoyo
- POST /api/conversaciones/{conversacion_id}/orientar   orienta tras completar e8 (+ aclaración opcional)
- POST /api/conversaciones/{conversacion_id}/aclaraciones RespuestaAclaracion -> aclara resultados del chat
- GET  /api/demo/{id}                                   P01..P10 de los perfiles ficticios de Manantial
- GET  /api/salud                                       estado del servicio (sin datos)

Reglas del contrato que aplica esta capa:
- Nunca se devuelve el estado interno del grafo: solo las proyecciones de contrato_publico y vistas públicas.
- 422 ENTRADA_INVALIDA: esquema inválido, datos personales, opciones desconocidas o instrucciones maliciosas.
- 409 CONFLICTO_ESTADO: turno repetido/desactualizado o acción incompatible con el estado de sesión.
- 410 SESION_CADUCADA: sesión inexistente o expirada en memoria.
- 503 ORIENTACION_NO_DISPONIBLE: timeout, catálogo ausente/inconsistente o sin respuesta verificada.
- Nunca se devuelve str(exc) ni la entrada enviada; los CSV no se exponen como archivos estáticos.

Ejecutar (desde la raíz del repo, con los CSV autorizados en data/):
    uvicorn app.main:app --app-dir backend --reload
Swagger: http://localhost:8000/docs
"""
import asyncio
from collections import OrderedDict
import csv
import inspect
import logging
import os
from pathlib import Path
import secrets
from threading import Lock
import time
from contextlib import asynccontextmanager
from typing import Annotated, Any, Union

from fastapi import Body, FastAPI, Path as Ruta, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.aclaraciones import RespuestaAclaracion, SesionAclaracion, diagnostico_desde_buscador
from app.agentes.analista import adaptar_perfil_csv
from app.catalogo_manantial import RUTA_PERFILES
from app.contrato_publico import (ApoyoPublico, ErrorPublico, OrientacionPublica, ReaccionPublica,
                                  ReaccionSolicitud, error_publico, orientacion_publica, reaccion_publica)
from app.dialogo import BancoPreguntas, RespuestaChat, SesionConversacion
from app.modelos import Modelo, Solicitud
from app.workflows.nodos import ErrorOrientacion

log = logging.getLogger("turumbo.api")

ORIGENES_POR_DEFECTO = "http://localhost:5173,http://127.0.0.1:5173"  # Vite
RUTA_BANCO_POR_DEFECTO = Path(__file__).resolve().parents[1] / "fixtures" / "banco-demo.json"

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
    "entrevista": {
        "summary": "Respuestas de la entrevista",
        "value": {"escenarios": [{"id": "e1", "opciones": ["crear"]}], "grado": "5",
                  "presupuesto_rango": "300-600", "preferencia": "carrera técnica",
                  "preocupacion": "Me preocupa el costo"},
    },
    "directo": {
        "summary": "Intereses y notas directos",
        "value": {"intereses": ["programar"], "fortalezas": ["lógica"],
                  "notas": {"Matemática": "AD", "Comunicación": "A"},
                  "presupuesto_mensual_soles": 600, "preferencia": "universidad"},
    },
    "vacio": {"summary": "Sin datos (resultado exploratorio)", "value": {}},
}

EJEMPLO_REACCION = {
    "texto_libre": {"summary": "Respuesta con texto libre",
                    "value": {"pregunta_id": "e3", "texto_libre": "Me gusta arreglar cosas en casa"}},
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


def _crear_flujo_local(banco: BancoPreguntas | None = None):
    """Crea el flujo con el Buscador real e inyecta las opciones del banco configurado."""
    from app.integracion import crear_orientacion_local
    banco_activo = banco if banco is not None else _cargar_banco()
    opciones = banco_activo.mapa_opciones() if banco_activo is not None else None
    try:
        return crear_orientacion_local(opciones=opciones)
    except FileNotFoundError:
        log.warning("Catálogo no disponible: coloca los CSV autorizados en data/")
        return None


def _llamar_fabrica(fabrica, banco: BancoPreguntas | None):
    try:
        params = inspect.signature(fabrica).parameters
    except (TypeError, ValueError):
        params = {}
    if "banco" in params:
        return fabrica(banco=banco)
    return fabrica()


def _error_sesion(exc: ValueError) -> JSONResponse:
    texto = str(exc)
    if any(clave in texto for clave in ("cerrado", "desactualizado", "repetido", "ya se inició", "No hay una aclaración", "lista para orientar", "faltan respuestas", "finalizada")):
        return _error(409, CONFLICTO_ESTADO)
    return _error(422, ENTRADA_INVALIDA)


def crear_app(
    flujo=None,
    *,
    perfiles: dict[str, dict] | None = None,
    fabrica=_crear_flujo_local,
    banco: BancoPreguntas | None = None,
) -> FastAPI:
    """`flujo` debe ofrecer aorientar(entrada) y areaccionar(pregunta_id, texto_libre).
    Si no se pasa, se crea una vez al arrancar con `fabrica`."""

    @asynccontextmanager
    async def ciclo(app: FastAPI):
        if app.state.banco is None:
            app.state.banco = _cargar_banco()
        if app.state.flujo is None:
            app.state.flujo = _llamar_fabrica(fabrica, app.state.banco)
        if app.state.perfiles is None:
            app.state.perfiles = _cargar_perfiles(RUTA_PERFILES)
        yield

    app = FastAPI(
        title="TuRumbo API",
        version="1.0.0",
        description=(
            "Orientación vocacional para estudiantes de 4.º y 5.º de secundaria. "
            "Las cifras salen del catálogo y se verifican; la IA solo redacta texto. "
            "Ante señales de riesgo se responde `estado: apoyo` (HTTP 200) y el frontend "
            "debe mostrar la pantalla de apoyo. Contrato: docs/contrato-api-integracion.md."
        ),
        lifespan=ciclo,
    )
    app.state.flujo = flujo
    app.state.perfiles = perfiles
    app.state.banco = banco
    app.state.sesiones_chat = _AlmacenSesiones()
    app.state.sesiones_aclaracion = _AlmacenSesiones()
    app.add_middleware(CORSMiddleware, allow_origins=_origenes(), allow_methods=["GET", "POST", "OPTIONS"],
                       allow_headers=["Content-Type", "Accept"])

    @app.exception_handler(RequestValidationError)
    async def entrada_invalida(request: Request, exc: RequestValidationError):
        return _error(422, ENTRADA_INVALIDA)  # sin detalles de Pydantic ni la entrada

    async def _ejecutar(llamada, proyectar):
        if app.state.flujo is None:
            return _error(503, NO_DISPONIBLE)
        try:
            resultado = await llamada(app.state.flujo)
        except asyncio.CancelledError:
            raise
        except ValueError:  # validación, datos personales, inyección, opciones desconocidas
            return _error(422, ENTRADA_INVALIDA)
        except ErrorOrientacion:
            return _error(503, NO_DISPONIBLE)
        except Exception:
            log.exception("Fallo interno al orientar")
            return _error(503, NO_DISPONIBLE)
        try:
            return proyectar(resultado)
        except Exception:
            log.exception("Resultado no proyectable al contrato público")
            return _error(503, NO_DISPONIBLE)

    def _diagnosticador():
        buscador = getattr(app.state.flujo, "buscador", None)
        return diagnostico_desde_buscador(buscador) if buscador is not None else None

    @app.post("/api/orientar", tags=["orientación"], responses=RESPUESTAS_ERROR,
              response_model=Union[OrientacionPublica, ApoyoPublico, dict[str, Any]],
              summary="Procesa la entrevista y devuelve hasta tres caminos verificados")
    async def orientar(
        solicitud: Annotated[Solicitud, Body(openapi_examples=EJEMPLOS_ORIENTAR)],
        ofrecer_aclaracion: Annotated[bool, Query(description="Si es true, abre una sesión opcional de aclaración tras resultados.")] = False,
    ):
        entrada = solicitud.model_dump()
        if not ofrecer_aclaracion:
            return await _ejecutar(lambda f: f.aorientar(entrada), orientacion_publica)

        if app.state.flujo is None:
            return _error(503, NO_DISPONIBLE)
        try:
            resultado = await app.state.flujo.aorientar(entrada)
        except asyncio.CancelledError:
            raise
        except ValueError:
            return _error(422, ENTRADA_INVALIDA)
        except ErrorOrientacion:
            return _error(503, NO_DISPONIBLE)
        except Exception:
            log.exception("Fallo interno al orientar con aclaración")
            return _error(503, NO_DISPONIBLE)

        if resultado.get("estado") == "apoyo":
            return orientacion_publica(resultado)
        try:
            sesion = await asyncio.to_thread(
                SesionAclaracion,
                app.state.flujo,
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

    @app.post("/api/orientaciones/{continuacion_id}/aclaraciones", tags=["aclaraciones"], responses=RESPUESTAS_SESION,
              summary="Responde u omite una pregunta opcional de aclaración sobre resultados previos")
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

    @app.post("/api/reaccion", tags=["entrevista"], responses=RESPUESTAS_ERROR,
              response_model=Union[ReaccionPublica, ApoyoPublico],
              summary="Reacción corta de la mascota a una respuesta de texto libre")
    async def reaccion(solicitud: Annotated[ReaccionSolicitud, Body(openapi_examples=EJEMPLO_REACCION)]):
        return await _ejecutar(lambda f: f.areaccionar(solicitud.pregunta_id, solicitud.texto_libre),
                               reaccion_publica)

    @app.post("/api/conversaciones", tags=["conversación"], responses=RESPUESTAS_ERROR,
              summary="Inicia una sesión adaptativa de conversación sobre el banco configurado")
    async def iniciar_conversacion():
        flujo_actual = app.state.flujo
        banco_actual = app.state.banco
        if flujo_actual is None or banco_actual is None or getattr(flujo_actual, "entrevistador", None) is None:
            return _error(503, NO_DISPONIBLE)
        try:
            sesion = SesionConversacion(banco_actual, flujo_actual.entrevistador)
            cid = app.state.sesiones_chat.crear(sesion)
            return {"conversacion_id": cid, **sesion.vista()}
        except ValueError:
            return _error(503, NO_DISPONIBLE)
        except Exception:
            log.exception("No se pudo iniciar la conversación")
            return _error(503, NO_DISPONIBLE)

    @app.get("/api/conversaciones/{conversacion_id}", tags=["conversación"], responses=RESPUESTAS_SESION,
             summary="Consulta la pregunta o estado público actual de una conversación")
    async def estado_conversacion(conversacion_id: str):
        sesion = app.state.sesiones_chat.obtener(conversacion_id)
        if sesion is None:
            return _error(410, SESION_CADUCADA)
        return {"conversacion_id": conversacion_id, **sesion.vista()}

    @app.post("/api/conversaciones/{conversacion_id}/respuestas", tags=["conversación"], responses=RESPUESTAS_SESION,
              summary="Registra la respuesta u omisión de un turno de entrevista en SesionConversacion")
    async def responder_conversacion(conversacion_id: str, cuerpo: RespuestaChat):
        sesion = app.state.sesiones_chat.obtener(conversacion_id)
        if sesion is None:
            return _error(410, SESION_CADUCADA)
        try:
            vista = await asyncio.to_thread(sesion.responder, cuerpo.model_dump())
            return {"conversacion_id": conversacion_id, **vista}
        except ValueError as exc:
            return _error_sesion(exc)
        except Exception:
            log.exception("Fallo interno en turno de conversación")
            return _error(503, NO_DISPONIBLE)

    @app.post("/api/conversaciones/{conversacion_id}/orientar", tags=["conversación"], responses=RESPUESTAS_SESION,
              summary="Genera recomendaciones verificadas tras completar las 8 preguntas de la conversación")
    async def orientar_conversacion(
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
            return {"conversacion_id": conversacion_id, **salida}
        except ValueError as exc:
            return _error_sesion(exc)
        except ErrorOrientacion:
            return _error(503, NO_DISPONIBLE)
        except Exception:
            log.exception("Fallo interno al orientar conversación")
            return _error(503, NO_DISPONIBLE)

    @app.post("/api/conversaciones/{conversacion_id}/aclaraciones", tags=["conversación"], responses=RESPUESTAS_SESION,
              summary="Responde u omite una aclaración opcional dentro de una conversación activa")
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

    @app.get("/api/demo/{perfil_id}", tags=["demo"], responses=RESPUESTAS_ERROR,
             response_model=Union[OrientacionPublica, ApoyoPublico],
             summary="Orienta con un perfil ficticio de Manantial (P01–P10), sin entrevista")
    async def demo(perfil_id: Annotated[str, Ruta(pattern=r"^P(0[1-9]|10)$", examples=["P01"])]):
        fila = (app.state.perfiles or {}).get(perfil_id)
        if fila is None:
            return _error(503, NO_DISPONIBLE)  # perfiles no disponibles localmente
        entrada = adaptar_perfil_csv(fila).model_dump()
        return await _ejecutar(lambda f: f.aorientar(entrada), orientacion_publica)

    @app.get("/api/tutor", tags=["demo"], responses=RESPUESTAS_ERROR,
             summary="Panel de tutor: top 3 de los perfiles ficticios P01–P10 (sin datos personales)")
    async def tutor():
        perfiles = app.state.perfiles or {}
        if app.state.flujo is None or not perfiles:
            return _error(503, NO_DISPONIBLE)
        if getattr(app.state, "tutor", None) is None:
            panel = []
            try:
                for perfil_id in sorted(perfiles):
                    resultado = await app.state.flujo.aorientar(adaptar_perfil_csv(perfiles[perfil_id]).model_dump())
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
    async def salud():
        return {"estado": "ok", "orientacion_disponible": app.state.flujo is not None,
                "demo_disponible": bool(app.state.perfiles)}

    return app


app = crear_app()
