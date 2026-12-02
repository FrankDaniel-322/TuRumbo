"""API HTTP de TuRumbo (Rol A).

Expone el flujo de B (Orquestador) siguiendo docs/contrato-api-integracion.md:

- POST /api/orientar    Solicitud -> OrientacionPublica | ApoyoPublico
- POST /api/reaccion    ReaccionSolicitud -> ReaccionPublica | ApoyoPublico
- GET  /api/demo/{id}   P01..P10 de los perfiles ficticios de Manantial -> igual que orientar
- GET  /api/salud       estado del servicio (sin datos)

Reglas del contrato que aplica esta capa:
- Nunca se devuelve el estado interno del grafo: solo las proyecciones de contrato_publico.
- 422 ENTRADA_INVALIDA: esquema inválido, datos personales, opciones desconocidas o
  instrucciones maliciosas. 503 ORIENTACION_NO_DISPONIBLE: timeout, catálogo ausente o
  inconsistente, o sin respuesta verificada. Nunca se devuelve str(exc) ni la entrada.
- La cancelación de una solicitud no se trata como error normal.
- Los CSV no se exponen como archivos estáticos.

Ejecutar (desde la raíz del repo, con los CSV autorizados en data/):
    uvicorn app.main:app --app-dir backend --reload
Swagger: http://localhost:8000/docs
"""
import asyncio
import csv
import logging
import os
from contextlib import asynccontextmanager
from typing import Annotated, Union

from fastapi import Body, FastAPI, Path as Ruta, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.agentes.analista import adaptar_perfil_csv
from app.catalogo_manantial import RUTA_PERFILES
from app.contrato_publico import (ApoyoPublico, ErrorPublico, OrientacionPublica, ReaccionPublica,
                                  ReaccionSolicitud, error_publico, orientacion_publica, reaccion_publica)
from app.modelos import Solicitud
from app.workflows.nodos import ErrorOrientacion

log = logging.getLogger("turumbo.api")

ORIGENES_POR_DEFECTO = "http://localhost:5173,http://127.0.0.1:5173"  # Vite

ENTRADA_INVALIDA = "ENTRADA_INVALIDA"
NO_DISPONIBLE = "ORIENTACION_NO_DISPONIBLE"

RESPUESTAS_ERROR = {
    422: {"model": ErrorPublico, "description": "Entrada inválida (esquema, datos personales u opciones desconocidas)."},
    503: {"model": ErrorPublico, "description": "No se pudo preparar una respuesta verificada."},
}

EJEMPLOS_ORIENTAR = {
    "entrevista": {
        "summary": "Respuestas de la entrevista",
        "value": {"escenarios": [{"id": "e1", "opciones": ["o1"]}], "grado": "5",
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


def _error(status: int, codigo: str) -> JSONResponse:
    return JSONResponse(status_code=status, content=error_publico(codigo))


def _origenes() -> list[str]:
    valor = os.getenv("TURUMBO_CORS_ORIGENES", ORIGENES_POR_DEFECTO)
    return [o.strip() for o in valor.split(",") if o.strip()]


def _cargar_perfiles(ruta) -> dict[str, dict]:
    if not ruta.exists():
        return {}
    with ruta.open(encoding="utf-8-sig", newline="") as archivo:
        return {fila["id"]: fila for fila in csv.DictReader(archivo)}


def _crear_flujo_local():
    """Crea el flujo con el Buscador real. Devuelve None si faltan los CSV (la API responde 503)."""
    from app.integracion import crear_orientacion_local
    try:
        return crear_orientacion_local()
    except FileNotFoundError:
        log.warning("Catálogo no disponible: coloca los CSV autorizados en data/")
        return None


def crear_app(flujo=None, *, perfiles: dict[str, dict] | None = None, fabrica=_crear_flujo_local) -> FastAPI:
    """`flujo` debe ofrecer aorientar(entrada) y areaccionar(pregunta_id, texto_libre).
    Si no se pasa, se crea una vez al arrancar con `fabrica`."""

    @asynccontextmanager
    async def ciclo(app: FastAPI):
        if app.state.flujo is None:
            app.state.flujo = fabrica()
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
    app.add_middleware(CORSMiddleware, allow_origins=_origenes(), allow_methods=["GET", "POST"],
                       allow_headers=["Content-Type"])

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

    @app.post("/api/orientar", tags=["orientación"], responses=RESPUESTAS_ERROR,
              response_model=Union[OrientacionPublica, ApoyoPublico],
              summary="Procesa la entrevista y devuelve hasta tres caminos verificados")
    async def orientar(solicitud: Annotated[Solicitud, Body(openapi_examples=EJEMPLOS_ORIENTAR)]):
        entrada = solicitud.model_dump()
        return await _ejecutar(lambda f: f.aorientar(entrada), orientacion_publica)

    @app.post("/api/reaccion", tags=["entrevista"], responses=RESPUESTAS_ERROR,
              response_model=Union[ReaccionPublica, ApoyoPublico],
              summary="Reacción corta de la mascota a una respuesta de texto libre")
    async def reaccion(solicitud: Annotated[ReaccionSolicitud, Body(openapi_examples=EJEMPLO_REACCION)]):
        return await _ejecutar(lambda f: f.areaccionar(solicitud.pregunta_id, solicitud.texto_libre),
                               reaccion_publica)

    @app.get("/api/demo/{perfil_id}", tags=["demo"], responses=RESPUESTAS_ERROR,
             response_model=Union[OrientacionPublica, ApoyoPublico],
             summary="Orienta con un perfil ficticio de Manantial (P01–P10), sin entrevista")
    async def demo(perfil_id: Annotated[str, Ruta(pattern=r"^P(0[1-9]|10)$", examples=["P01"])]):
        fila = (app.state.perfiles or {}).get(perfil_id)
        if fila is None:
            return _error(503, NO_DISPONIBLE)  # perfiles no disponibles localmente
        entrada = adaptar_perfil_csv(fila).model_dump()
        return await _ejecutar(lambda f: f.aorientar(entrada), orientacion_publica)

    @app.get("/api/salud", tags=["servicio"], summary="Estado del servicio")
    async def salud():
        return {"estado": "ok", "orientacion_disponible": app.state.flujo is not None,
                "demo_disponible": bool(app.state.perfiles)}

    return app


app = crear_app()
