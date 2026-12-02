"""Proyección propuesta para HTTP: no expone perfil interno, puntajes ni métricas."""
from typing import Literal
from pydantic import Field
from app.modelos import Modelo, PATRON_ID_PREGUNTA


class ReaccionSolicitud(Modelo):
    pregunta_id: str = Field(pattern=PATRON_ID_PREGUNTA)
    texto_libre: str = Field(min_length=1, max_length=1000)


class CaminoPublico(Modelo):
    carrera_id: str
    ranking: int
    nombre: str
    tipo: str
    area: str
    duracion_anios: int
    pension_mensual_min_soles_ref: int
    pension_mensual_max_soles_ref: int
    requisitos: str
    salidas_laborales: str
    opcion_para_explorar: bool
    por_que_tu: str
    siguiente_paso: str


class OrientacionPublica(Modelo):
    estado: Literal['orientacion'] = 'orientacion'
    caminos: list[CaminoPublico] = Field(min_length=1, max_length=3)
    respuesta_preocupacion: str
    familia: str
    verificado: Literal[True] = True


class ApoyoPublico(Modelo):
    estado: Literal['apoyo'] = 'apoyo'
    mensaje: str


class ReaccionPublica(Modelo):
    estado: Literal['reaccion'] = 'reaccion'
    frase: str
    etiquetas: list[str]
    alerta_bienestar: Literal[False] = False


class ErrorPublico(Modelo):
    estado: Literal['error'] = 'error'
    codigo: Literal['ENTRADA_INVALIDA', 'ORIENTACION_NO_DISPONIBLE']
    mensaje: str


def orientacion_publica(resultado):
    if resultado['estado'] == 'apoyo':
        return ApoyoPublico(mensaje=resultado['mensaje']).model_dump()
    if not resultado.get('verificado'):
        raise ValueError('No se puede entregar una orientación sin verificar')
    textos = resultado['textos']
    razones = {x['carrera_id']: x for x in textos['explicaciones']}
    caminos = []
    for carrera in resultado['caminos']:
        datos = {k: carrera['datos_catalogo'][k] for k in (
            'nombre', 'tipo', 'area', 'duracion_anios', 'pension_mensual_min_soles_ref',
            'pension_mensual_max_soles_ref', 'requisitos', 'salidas_laborales')}
        caminos.append(CaminoPublico(**datos, carrera_id=carrera['carrera_id'], ranking=carrera['ranking'],
            opcion_para_explorar=carrera.get('opcion_para_explorar', False),
            por_que_tu=razones[carrera['carrera_id']]['por_que_tu'],
            siguiente_paso=razones[carrera['carrera_id']]['siguiente_paso']))
    return OrientacionPublica(caminos=caminos, respuesta_preocupacion=textos['respuesta_preocupacion'],
                             familia=textos['familia']).model_dump()


def reaccion_publica(resultado):
    if resultado.get('estado') == 'apoyo':
        return ApoyoPublico(mensaje=resultado['mensaje']).model_dump()
    return ReaccionPublica(**resultado).model_dump()


def error_publico(codigo):
    mensaje = ('Revisa los campos enviados y evita incluir datos personales.' if codigo == 'ENTRADA_INVALIDA'
               else 'No pudimos preparar una orientación verificada. Intenta nuevamente.')
    return ErrorPublico(codigo=codigo, mensaje=mensaje).model_dump()
