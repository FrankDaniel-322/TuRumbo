"""Estado efímero por petición; sin conversaciones ni memoria entre ejecuciones."""
from dataclasses import dataclass, field
from threading import Event
from typing import Literal
from typing_extensions import TypedDict


class EntradaGrafo(TypedDict):
    entrada: dict
    tipo: Literal['orientacion', 'reaccion']


class Estado(EntradaGrafo, total=False):
    validada: dict
    perfil: dict
    carreras: list[dict]
    textos: dict
    revision: dict
    errores: list[str]
    correcciones: int
    inicio: float
    segundos: float
    max_llamadas: int
    llamadas: int
    bienestar: bool
    respaldo: bool
    reaccion: dict
    resultado: dict
    latencias: dict[str, float]
    nodos: list[str]


@dataclass
class Contexto:
    # No es estado serializado ni checkpoint; solo comunica cancelación al worker.
    cancelacion: Event = field(default_factory=Event)
