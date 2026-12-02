"""Composición local con Buscador real; nunca crea clientes de proveedores externos."""
from app.agentes.analista import Analista
from app.agentes.buscador import Buscador
from app.agentes.explicador import Explicador
from app.agentes.verificador import Verificador
from app.agentes.entrevistador import Entrevistador, NEUTRAL
from app.catalogo_manantial import cargar_catalogo, vocabulario_manantial, MAPA_REGIONES, RUTA_CARRERAS
from app.orquestador import Orquestador
from app.vocabulario import Vocabulario


class InterpreteLocal:
    """Sin inferencias sobre texto libre: permite apoyo y devuelve reacción neutral."""
    def chat_json(self, *args, validator=None, **kwargs):
        respuesta = {'frase': NEUTRAL, 'etiquetas': [], 'alerta_bienestar': False}
        if validator:
            validator(respuesta)
        return respuesta

    async def achat_json(self, *args, **kwargs):
        return self.chat_json(*args, **kwargs)


def crear_orientacion_local(ruta=RUTA_CARRERAS, *, opciones=None):
    catalogo = cargar_catalogo(ruta)
    vocabulario = vocabulario_manantial(catalogo)
    if opciones:
        etiquetas_banco = {etiqueta for lista in opciones.values() for etiqueta in lista if etiqueta}
        if etiquetas_banco - vocabulario.intereses:
            vocabulario = Vocabulario(
                vocabulario.intereses | etiquetas_banco,
                vocabulario.fortalezas,
                vocabulario.alias_aprobados,
            )
    entrevistador = Entrevistador(InterpreteLocal(), vocabulario.intereses)
    return Orquestador(
        Analista(vocabulario, entrevistador, opciones=opciones, regiones=MAPA_REGIONES),
        Buscador(catalogo), Explicador(), Verificador(), repositorio=catalogo,
        entrevistador=entrevistador,
    )
