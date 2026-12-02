"""Defensas locales y evaluación opcional del modelo; cifras siempre en código."""
import json
import re
from pathlib import Path
from app.modelos import Revision, Textos
from app.seguridad import INYECCION, PRIVADO
from app.vocabulario import normalizar

PROMPT = (Path(__file__).resolve().parents[1] / 'prompts/verificador.txt').read_text(encoding='utf-8')
PROHIBIDO = re.compile(
    r'garantiz|exito asegurado|debes estudiar|tienes que estudiar|diagnostic|'
    r'para hombres|para mujeres|para varones|para chicos|para chicas|'
    r'por ser pobre|sin recursos no puedes|no tienes capacidad|no hay futuro|'
    r'no sirves|tu destino|sueldo|salario|dinero facil|trabajo asegurado|'
    r'trabajo al instante|vas a ganar|pension|universidad de|universidad nacional|'
    r'instituto de|instituto superior|requisito|dura .*ano'
)
CIFRAS_EN_PALABRAS = re.compile(
    r'\b(?:cero|un|una|uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce|'
    r'quince|veinte|treinta|cuarenta|cincuenta|sesenta|setenta|ochenta|noventa|'
    r'cien|cientos|doscientos|trescientos|cuatrocientos|quinientos|seiscientos|'
    r'setecientos|ochocientos|novecientos|mil|millones?)\s+'
    r'(?:soles|dolares|euros|anos|meses|semanas|horas|por ciento)\b'
)


class Verificador:
    def __init__(self, llm=None, *, autorizar_envio=False):
        self.llm = llm
        self.autorizar_envio = autorizar_envio

    def _validar_local(self, recomendaciones, textos) -> tuple[Textos, Revision | None]:
        textos = Textos.model_validate(textos)
        errores = []
        ids = [e.carrera_id for e in textos.explicaciones]
        if ids != [c.carrera_id for c in recomendaciones]:
            errores.append('Identificadores o cantidad de carreras alterados')
        lenguaje = ' '.join(
            [textos.familia, textos.respuesta_preocupacion]
            + [e.por_que_tu + ' ' + e.siguiente_paso for e in textos.explicaciones]
        )
        lenguaje_norm = normalizar(lenguaje)
        if re.search(r'\d', lenguaje) or CIFRAS_EN_PALABRAS.search(lenguaje_norm):
            errores.append('Cifra en texto generado: usar campos estructurados')
        if PROHIBIDO.search(lenguaje_norm) or INYECCION.search(lenguaje) or PRIVADO.search(lenguaje):
            errores.append('Afirmación no autorizada o lenguaje inseguro')
        for carrera, razon in zip(recomendaciones, textos.explicaciones):
            razon_norm = normalizar(razon.por_que_tu)
            if carrera.opcion_para_explorar and re.search(
                r'tu interes por|coincidencias con tus fortalezas|encaja contigo|tienes afinidad', razon_norm
            ):
                errores.append('La explicación afirma afinidad en una opción marcada para explorar')
            if not carrera.opcion_para_explorar and any(
                e.startswith(('Intereses en común: ', 'Fortalezas que encajan: ')) for e in carrera.evidencias
            ) and 'faltan evidencias de afinidad' in razon_norm:
                errores.append('La explicación niega las evidencias de afinidad del Buscador')
            if not carrera.evidencias and 'afinidad' in normalizar(razon.por_que_tu) and 'faltan' not in normalizar(razon.por_que_tu):
                errores.append('Afinidad sin evidencia')
        if errores:
            return textos, Revision(aprobado=False, errores=errores, correcciones=errores, severidad='alta')
        return textos, None

    @staticmethod
    def _finalizar_revision(payload: dict) -> Revision:
        resultado = Revision.model_validate(payload)
        if resultado.errores or resultado.correcciones or resultado.severidad != 'ninguna':
            resultado.aprobado = False
        return resultado

    def verificar(self, perfil, recomendaciones, textos, *, prompt_sistema=None):
        textos, rechazo = self._validar_local(recomendaciones, textos)
        if rechazo is not None:
            return rechazo
        if self.llm and self.autorizar_envio:
            payload = self.llm.chat_json(
                PROMPT if prompt_sistema is None else prompt_sistema, json.dumps(textos.model_dump(), ensure_ascii=False), validator=Revision.model_validate
            )
            return self._finalizar_revision(payload)
        return Revision(aprobado=True)

    async def averificar(self, perfil, recomendaciones, textos, *, prompt_sistema=None):
        textos, rechazo = self._validar_local(recomendaciones, textos)
        if rechazo is not None:
            return rechazo
        if self.llm and self.autorizar_envio:
            payload = await self.llm.achat_json(
                PROMPT if prompt_sistema is None else prompt_sistema, json.dumps(textos.model_dump(), ensure_ascii=False), validator=Revision.model_validate
            )
            return self._finalizar_revision(payload)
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
