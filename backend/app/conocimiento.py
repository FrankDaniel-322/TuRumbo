"""Fuentes de catálogo inyectables; la interpretación del CSV corresponde al Rol A."""
import csv
from copy import deepcopy
from typing import Protocol, Callable


class RepositorioCatalogo(Protocol):
    def obtener(self, ids: list[str]) -> dict[str, dict]: ...


class CatalogoEnMemoria:
    def __init__(self, datos: dict[str, dict]):
        self._datos = deepcopy(datos)

    def snapshot(self):
        return deepcopy(self._datos)

    def obtener(self, ids):
        return {identificador: deepcopy(self._datos[identificador])
                for identificador in ids if identificador in self._datos}


class CatalogoCSV(CatalogoEnMemoria):
    """Carga una vez por instancia, usando el conversor aprobado del Rol A."""
    def __init__(self, ruta, convertir: Callable[[dict], tuple[str, dict]]):
        datos = {}
        with open(ruta, encoding='utf-8-sig', newline='') as archivo:
            for fila in csv.DictReader(archivo):
                identificador, contenido = convertir(fila)
                if not identificador or identificador in datos:
                    raise ValueError('Identificador de catálogo vacío o duplicado')
                datos[identificador] = contenido
        super().__init__(datos)
