"""Estado efímero por petición; sin conversaciones ni memoria entre ejecuciones."""
from threading import Event
from typing import Literal
from typing_extensions import TypedDict
from pydantic import PrivateAttr
from .configuracion import PromptsStudio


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


class Contexto(PromptsStudio):
    # El evento no aparece en el JSON/schema de Studio ni en checkpoints.
    _cancelacion: Event = PrivateAttr(default_factory=Event)

    @property
    def cancelacion(self) -> Event:
        return self._cancelacion
