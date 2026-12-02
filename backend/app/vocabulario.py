"""Vocabulario inyectado por Backend. No incluye términos extraídos del catálogo."""
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field


def normalizar(texto: str) -> str:
    return ' '.join(''.join(c for c in unicodedata.normalize('NFKD', texto.casefold())
                           if not unicodedata.combining(c)).split())


@dataclass
class Vocabulario:
    intereses: set[str]
    fortalezas: set[str] = field(default_factory=set)
    alias_aprobados: dict[str, str | Iterable[str]] = field(default_factory=dict)

    def __post_init__(self):
        self._intereses = {normalizar(x): x for x in self.intereses}
        self._fortalezas = {normalizar(x): x for x in self.fortalezas}
        self._alias_normalizados: dict[str, tuple[str, ...]] = {}
        for clave, destino in self.alias_aprobados.items():
            destinos = (destino,) if isinstance(destino, str) else tuple(destino)
            canonicos = []
            for item in destinos:
                resuelto = self._intereses.get(normalizar(item))
                if resuelto is None:
                    raise ValueError('El destino de cada alias debe pertenecer al vocabulario')
                if resuelto not in canonicos:
                    canonicos.append(resuelto)
            self._alias_normalizados[normalizar(clave)] = tuple(canonicos)

    def resolver(self, valores: list[str], *, fortalezas=False) -> tuple[list[str], list[str]]:
        indice = self._fortalezas if fortalezas else self._intereses
        validos, desconocidos = [], []
        for valor in valores:
            clave = normalizar(valor)
            destino = indice.get(clave)
            if destino is not None:
                destinos = (destino,)
            elif not fortalezas and clave in self._alias_normalizados:
                destinos = self._alias_normalizados[clave]
            else:
                destinos = ()
            if destinos:
                for item in destinos:
                    if item and item not in validos:
                        validos.append(item)
            else:
                limpio = valor.strip()
                if limpio and limpio not in desconocidos:
                    desconocidos.append(limpio)
        return validos, desconocidos
