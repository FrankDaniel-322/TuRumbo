"""Interfaces propuestas para integrar los componentes aún pendientes.

Estas firmas no implementan análisis, explicación ni verificación.
"""

from __future__ import annotations

from typing import Protocol, TypedDict


class RespuestaEstudiante(TypedDict):
    escenarios: list[dict]
    fortalezas: list[str]
    notas: dict[str, str]
    grado: str
    presupuesto_rango: str
    preferencia: str
    ciudad: str
    preocupacion: str


class PerfilNormalizado(TypedDict):
    intereses: list[str]
    fortalezas: list[str]
    evidencias: dict[str, list[str]]
    region: str
    presupuesto_max_soles: int | None


class CarreraRecomendada(TypedDict):
    carrera_id: str
    ranking: int
    puntaje: float
    datos_catalogo: dict
    evidencias: list[str]


class ExplicacionPersonalizada(TypedDict):
    carrera_id: str
    por_que_tu: str
    respuesta_preocupacion: str


class AlertaBienestar(TypedDict):
    activa: bool
    mensaje_apoyo: str | None


class ResumenFamilia(TypedDict):
    titulo: str
    caminos: list[str]
    por_que: str
    cierre: str


class ResultadoVerificacion(TypedDict):
    aprobado: bool
    errores_cifras: list[str]
    observaciones_tono: list[str]


class Analista(Protocol):
    def analizar(self, respuestas: RespuestaEstudiante) -> PerfilNormalizado: ...


class Explicador(Protocol):
    def explicar(
        self, perfil: PerfilNormalizado, recomendaciones: list[CarreraRecomendada]
    ) -> tuple[list[ExplicacionPersonalizada], ResumenFamilia]: ...


class VerificadorTono(Protocol):
    def verificar(
        self, perfil: PerfilNormalizado, explicaciones: list[ExplicacionPersonalizada]
    ) -> ResultadoVerificacion: ...
