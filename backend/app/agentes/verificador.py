"""Defensas locales y evaluación opcional del modelo; cifras siempre en código."""
import json
import re
from pathlib import Path
from app.modelos import Revision, Textos
from app.seguridad import INYECCION, PRIVADO
from app.vocabulario import normalizar

PROMPT = (Path(__file__).resolve().parents[1] / 'prompts/verificador.txt').read_text(encoding='utf-8')
PROHIBIDO = re.compile(r'garantiz|exito asegurado|debes estudiar|tienes que estudiar|diagnostic|para hombres|para mujeres|por ser pobre|no sirves|tu destino|sueldo|salario|pension|universidad de|instituto de|requisito|dura .*ano')


class Verificador:
    def __init__(self, llm=None, *, autorizar_envio=False):
        self.llm = llm
        self.autorizar_envio = autorizar_envio

    def verificar(self, perfil, recomendaciones, textos):
        textos = Textos.model_validate(textos)
        errores = []
        ids = [e.carrera_id for e in textos.explicaciones]
        if ids != [c.carrera_id for c in recomendaciones]:
            errores.append('Identificadores o cantidad de carreras alterados')
        lenguaje = ' '.join([textos.familia, textos.respuesta_preocupacion] +
                            [e.por_que_tu + ' ' + e.siguiente_paso for e in textos.explicaciones])
        if re.search(r'\d', lenguaje):
            errores.append('Cifra en texto generado: usar campos estructurados')
        if PROHIBIDO.search(normalizar(lenguaje)) or INYECCION.search(lenguaje) or PRIVADO.search(lenguaje):
            errores.append('Afirmación no autorizada o lenguaje inseguro')
        for carrera, razon in zip(recomendaciones, textos.explicaciones):
            if not carrera.evidencias and 'afinidad' in normalizar(razon.por_que_tu) and 'faltan' not in normalizar(razon.por_que_tu):
                errores.append('Afinidad sin evidencia')
        if errores:
            return Revision(aprobado=False, errores=errores, correcciones=errores, severidad='alta')
        if self.llm and self.autorizar_envio:
            resultado = Revision.model_validate(self.llm.chat_json(
                PROMPT, json.dumps(textos.model_dump(), ensure_ascii=False), validator=Revision.model_validate))
            if resultado.errores or resultado.correcciones or resultado.severidad != 'ninguna':
                resultado.aprobado = False
            return resultado
        return Revision(aprobado=True)


def verificar_datos(carreras, catalogo):
    """Comparación por ID, campo y valor con la fuente que proporciona el Rol A."""
    ids = [c.carrera_id for c in carreras]
    if [c.ranking for c in carreras] != list(range(1, len(carreras) + 1)):
        raise ValueError('Orden de ranking inválido')
    if not 1 <= len(ids) <= 3 or len(set(ids)) != len(ids):
        raise ValueError('Se requieren de una a tres carreras distintas')
    for c in carreras:
        if c.carrera_id not in catalogo or c.datos_catalogo != catalogo[c.carrera_id]:
            raise ValueError('Datos de carrera no corresponden a la fuente autorizada')
