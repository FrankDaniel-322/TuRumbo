"""Vocabulario inyectado por Backend. No incluye términos extraídos del catálogo."""
import unicodedata
from dataclasses import dataclass, field


def normalizar(texto: str) -> str:
    return ' '.join(''.join(c for c in unicodedata.normalize('NFKD', texto.casefold())
                           if not unicodedata.combining(c)).split())


@dataclass
class Vocabulario:
    intereses: set[str]
    fortalezas: set[str] = field(default_factory=set)
    alias_aprobados: dict[str, str] = field(default_factory=dict)

    def __post_init__(self):
        self._intereses = {normalizar(x): x for x in self.intereses}
        self._fortalezas = {normalizar(x): x for x in self.fortalezas}
        if any(v not in self.intereses for v in self.alias_aprobados.values()):
            raise ValueError('El destino de cada alias debe pertenecer al vocabulario')

    def resolver(self, valores: list[str], *, fortalezas=False) -> tuple[list[str], list[str]]:
        indice = self._fortalezas if fortalezas else self._intereses
        validos, desconocidos = [], []
        for valor in valores:
            clave = normalizar(valor)
            destino = indice.get(clave)
            if destino is None and not fortalezas:
                destino = self.alias_aprobados.get(clave)
            lista, item = (validos, destino) if destino else (desconocidos, valor.strip())
            if item and item not in lista:
                lista.append(item)
        return validos, desconocidos
