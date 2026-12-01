"""Interfaces internas propuestas, pendientes de aprobación con el Rol A y Frontend."""
from typing import Protocol
from app.modelos import Solicitud, Perfil, Carrera, Textos, Revision

# Alias para migrar la propuesta inicial a esquemas ejecutables.
RespuestaEstudiante = Solicitud
PerfilNormalizado = Perfil
CarreraRecomendada = Carrera
ResultadoVerificacion = Revision


class Analista(Protocol):
    def analizar(self, respuestas: Solicitud | dict) -> Perfil: ...


class Explicador(Protocol):
    def explicar(self, perfil: Perfil, recomendaciones: list[Carrera],
                 correcciones: list[str] | None = None) -> Textos: ...


class VerificadorTono(Protocol):
    def verificar(self, perfil: Perfil, recomendaciones: list[Carrera], textos: Textos) -> Revision: ...


class Buscador(Protocol):
    def buscar(self, perfil: Perfil) -> list[Carrera]: ...
