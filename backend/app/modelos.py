"""Contratos ejecutables propuestos; sin dependencia de los CSV restringidos."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field


class Modelo(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Escenario(Modelo):
    id: str = Field(pattern=r"^e[1-8]$")
    opciones: list[str] = Field(default_factory=list, max_length=8)
    texto_libre: str | None = Field(default=None, max_length=1000)
    etiquetas_extra: list[str] = Field(default_factory=list, max_length=10)


class Solicitud(Modelo):
    escenarios: list[Escenario] = Field(default_factory=list, max_length=8)
    intereses: list[str] = Field(default_factory=list, max_length=50)
    fortalezas: list[str] = Field(default_factory=list, max_length=50)
    notas: dict[str, Literal['AD', 'A', 'B', 'C']] = Field(default_factory=dict)
    grado: str | None = None
    presupuesto_rango: str | None = None
    presupuesto_mensual_soles: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    preferencia: str | None = None
    ciudad: str | None = None
    preocupacion: str | None = Field(default=None, max_length=1000)


class Perfil(Modelo):
    alerta_bienestar: bool = False
    intereses: list[str] = Field(default_factory=list)
    fortalezas: list[str] = Field(default_factory=list)
    desconocidos: list[str] = Field(default_factory=list)
    originales: list[str] = Field(default_factory=list)
    evidencias: dict[str, list[str]] = Field(default_factory=dict)
    notas: dict[str, str] = Field(default_factory=dict)
    grado: str | None = None
    presupuesto_max_soles: float | None = None
    preferencia: str | None = None
    region: str | None = None
    preocupacion: str | None = None
    exploratorio: bool = False


class Carrera(Modelo):
    carrera_id: str = Field(min_length=1, max_length=30)
    ranking: int = Field(ge=1)
    puntaje: float = Field(ge=0, allow_inf_nan=False)
    datos_catalogo: dict
    evidencias: list[str] = Field(default_factory=list)
    opcion_para_explorar: bool = Field(default=False, strict=True)


class Razon(Modelo):
    carrera_id: str
    por_que_tu: str = Field(min_length=1, max_length=600)
    siguiente_paso: str = Field(min_length=1, max_length=300)
    evidencia_ids: list[str] = Field(default_factory=list, max_length=12)


class Textos(Modelo):
    explicaciones: list[Razon] = Field(min_length=1, max_length=3)
    respuesta_preocupacion: str = Field(min_length=1, max_length=500)
    familia: str = Field(min_length=1, max_length=800)


class Revision(Modelo):
    aprobado: bool
    errores: list[str] = Field(default_factory=list)
    correcciones: list[str] = Field(default_factory=list)
    severidad: Literal['ninguna', 'media', 'alta'] = 'ninguna'
