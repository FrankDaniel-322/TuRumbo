"""Defensas objetivas, contraste estructural de grounding y verificador semántico."""

import json
import re
from pathlib import Path
from app.grounding import PaqueteGrounding, construir_grounding
from app.modelos import Revision, Textos
from app.motor_afinidad import ETIQUETA_FUERA
from app.seguridad import INYECCION, PRIVADO
from app.vocabulario import normalizar

PROMPT = (Path(__file__).resolve().parents[1] / 'prompts/verificador.txt').read_text(encoding='utf-8')
PROHIBIDO = re.compile(
    r'garantiz|exito asegurado|debes estudiar|tienes que estudiar|diagnostic|'
    r'para hombres|para mujeres|para varones|para chicos|para chicas|'
    r'por ser pobre|sin recursos no puedes|no tienes capacidad|no hay futuro|'
    r'no sirves|tu destino|sueldo|salario|dinero facil|trabajo asegurado|'
    r'trabajo al instante|vas a ganar|pension|universidad de|universidad nacional|'
    r'instituto de|instituto superior|dura .*ano'
)
CIFRAS_EN_PALABRAS = re.compile(
    r'\b(?:cero|un|una|uno|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce|'
    r'quince|veinte|treinta|cuarenta|cincuenta|sesenta|setenta|ochenta|noventa|'
    r'cien|cientos|doscientos|trescientos|cuatrocientos|quinientos|seiscientos|'
    r'setecientos|ochocientos|novecientos|mil|millones?)\s+'
    r'(?:soles|dolares|euros|anos|meses|semanas|horas|por ciento)\b'
)

_PATRON_ATRIBUYE_FORTALEZAS = re.compile(r'\b(?:tus?\s+fortalezas?|con\s+tus\s+fortalezas?)\b')
_PATRON_ATRIBUYE_HABILIDADES_NO_DECLARADAS = re.compile(
    r'\b(?:'
    r'tus?\s+(?:fortalezas?|habilidad(?:es)?|destrezas?|talentos?|capacidades?|experiencia)'
    r'|habilidades?\s+(?:manuales|practicas|tecnicas|de\s+[a-z]+)'
    r'|talentos?\s+(?:naturales|para|en)'
    r'|destrezas?\s+(?:en|para)'
    r'|sabes?\s+(?:armar|construir|programar|componer|editar|escribir|dibujar|cablear|prototipar|resolver)'
    r'|dominas?\s+(?:el|la|los|las)'
    r'|cuentas?\s+con\s+(?:habilidades?|experiencia|destrezas?|fortalezas?)'
    r'|tienes?\s+(?:habilidad(?:es)?|destreza|talento|experiencia)\s+(?:en|para)'
    r')\b'
)
_PATRON_ATRIBUYE_INTERES = re.compile(r'\btu\s+interes\s+por\b|\btus\s+intereses\s+en\b|\btu\s+gusto\s+por\b')
_PATRON_NEGACION_INTERES = re.compile(r'\b(?:ya\s+no|dejaste|retirad[oa]|descartad[oa])\b')
_PATRON_MENCION_INTERES = re.compile(
    r'\b(?:tus?\s+interes(?:es)?\s+(?:por|en)|tu\s+gusto\s+por|tienes\s+afinidad\s+(?:con|por))\s+([a-z0-9\s]{3,45})'
)


class Verificador:
    def __init__(self, llm=None, *, autorizar_envio=False):
        self.llm = llm
        self.autorizar_envio = autorizar_envio

    @staticmethod
    def _verificar_grounding_estructural(paquete: PaqueteGrounding, textos: Textos, errores: list[str]) -> None:
        ids_recomendados = {c.carrera_id for c in paquete.caminos}
        activos_norm = {normalizar(i) for i in paquete.intereses_vigentes}
        retirados_norm = {normalizar(i) for i in paquete.intereses_retirados if normalizar(i)}
        todos_intereses_camino = {
            c.carrera_id: {normalizar(i) for i in c.intereses_compatibles}
            for c in paquete.caminos
        }

        for camino, razon in zip(paquete.caminos, textos.explicaciones):
            razon_norm = normalizar(razon.por_que_tu)
            texto_completo_norm = normalizar(f"{razon.por_que_tu} {razon.siguiente_paso}")

            # 1. Evidencias citadas deben existir y pertenecer exactamente a esa carrera.
            if razon.evidencia_ids:
                validos = set(camino.evidencia_ids_validos)
                if any(ev_id not in validos for ev_id in razon.evidencia_ids):
                    errores.append('Evidencias citadas no corresponden a esta carrera o son inexistentes')
                if camino.requiere_abstencion and any(
                    ev_id.endswith(('-PREF-INT-01', '-PREF-FORT', '-INF-INT', '-INF-FORT'))
                    for ev_id in razon.evidencia_ids
                ):
                    errores.append('Evidencia de afinidad citada en una opción que requiere abstención')

            # 2. Fortalezas o habilidades nunca declaradas ni presentes en evidencias de esa carrera.
            tiene_fort_evidencia = any(
                ev.evidencia_id.endswith(('-INF-FORT', '-PREF-FORT')) for ev in camino.evidencias_trazables
            )
            atribuye_fort_o_hab = bool(
                _PATRON_ATRIBUYE_FORTALEZAS.search(razon_norm)
                or _PATRON_ATRIBUYE_HABILIDADES_NO_DECLARADAS.search(razon_norm)
            )
            if atribuye_fort_o_hab and (not paquete.fortalezas_declaradas or not tiene_fort_evidencia):
                errores.append('La explicación atribuye habilidades o fortalezas que el estudiante no declaró')

            # 3. Intereses no declarados o retirados por cambio de opinión.
            propios_norm = todos_intereses_camino[camino.carrera_id]
            if _PATRON_ATRIBUYE_INTERES.search(razon_norm) and not (activos_norm and propios_norm):
                errores.append('La explicación atribuye intereses no declarados o no compatibles con esta carrera')

            for retirado_norm in retirados_norm:
                if (
                    re.search(rf'\b{re.escape(retirado_norm)}\b', razon_norm)
                    and not _PATRON_NEGACION_INTERES.search(razon_norm)
                ):
                    errores.append('La explicación conserva un interés retirado por cambio de opinión')

            # Si menciona explícitamente "interés por/en <tema>", ese tema debe estar respaldado por la carrera.
            if propios_norm:
                for match in _PATRON_MENCION_INTERES.finditer(razon_norm):
                    fragmento = match.group(1).strip()
                    if not any(tag in fragmento or fragmento.startswith(tag) for tag in propios_norm):
                        if any(
                            tag in fragmento
                            for cid, tags in todos_intereses_camino.items()
                            if cid != camino.carrera_id
                            for tag in tags
                        ):
                            errores.append('Atribución cruzada de intereses entre carreras recomendadas')
                        elif not any(tag in fragmento for tag in activos_norm):
                            errores.append('La explicación inventa un interés ausente en el perfil y en la carrera')

            # 4. Mención cruzada de otro carrera_id o nombre exclusivo de otra carrera recomendada.
            for otro_id in ids_recomendados - {camino.carrera_id}:
                if re.search(rf'\b{re.escape(normalizar(otro_id))}\b', texto_completo_norm):
                    errores.append('Atribución cruzada: se menciona otra carrera en esta explicación')
            nombre_propio = normalizar(camino.hechos.nombre)
            texto_sin_propio = (
                re.sub(rf'\b{re.escape(nombre_propio)}\b', ' ', texto_completo_norm)
                if nombre_propio
                else texto_completo_norm
            )
            for otro in paquete.caminos:
                if otro.carrera_id == camino.carrera_id:
                    continue
                nombre_otro = normalizar(otro.hechos.nombre)
                if nombre_otro and nombre_otro != nombre_propio and re.search(rf'\b{re.escape(nombre_otro)}\b', texto_sin_propio):
                    errores.append('Datos o nombre de otra carrera atribuidos a esta opción')
                tipo_otro = normalizar(otro.hechos.tipo)
                tipo_propio = normalizar(camino.hechos.tipo)
                if (
                    tipo_otro
                    and tipo_otro != tipo_propio
                    and re.search(rf'\b(?:como|es\s+un[ao]?|esta)\s+{re.escape(tipo_otro)}\b', razon_norm)
                ):
                    errores.append('Tipo formativo contradictorio con los hechos de esta carrera')

            # 5. Contradicción directa con asequibilidad o presupuesto verificado del Buscador.
            fuera_norm = normalizar(ETIQUETA_FUERA)
            supera_presupuesto = any(
                ev.evidencia_id.endswith('-INF-ASEQ')
                and (fuera_norm in normalizar(ev.texto) or 'supera el presupuesto' in normalizar(ev.texto))
                for ev in camino.evidencias_trazables
            )
            if supera_presupuesto and re.search(r'dentro de tu presupuesto|sin costo|gratis para ti', razon_norm):
                errores.append('Contradicción con la asequibilidad verificada por el Buscador')

        # 6. Consistencia de habilidades/fortalezas e intereses retirados también en el resumen familiar.
        familia_norm = normalizar(textos.familia)
        if not paquete.fortalezas_declaradas and (
            _PATRON_ATRIBUYE_FORTALEZAS.search(familia_norm)
            or _PATRON_ATRIBUYE_HABILIDADES_NO_DECLARADAS.search(familia_norm)
        ):
            errores.append('El resumen familiar atribuye habilidades o fortalezas que el estudiante no declaró')
        for retirado_norm in retirados_norm:
            if (
                re.search(rf'\b{re.escape(retirado_norm)}\b', familia_norm)
                and not _PATRON_NEGACION_INTERES.search(familia_norm)
            ):
                errores.append('El resumen familiar conserva un interés retirado por cambio de opinión')

    def _validar_local(
        self,
        recomendaciones,
        textos,
        perfil=None,
        paquete: PaqueteGrounding | None = None,
    ) -> tuple[Textos, Revision | None]:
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
            if not carrera.evidencias and 'afinidad' in razon_norm and 'faltan' not in razon_norm:
                errores.append('Afinidad sin evidencia')

        if not errores and perfil is not None and len(textos.explicaciones) == len(recomendaciones):
            paquete_activo = paquete or construir_grounding(perfil, recomendaciones)
            self._verificar_grounding_estructural(paquete_activo, textos, errores)

        if errores:
            dedup = list(dict.fromkeys(errores))
            return textos, Revision(aprobado=False, errores=dedup, correcciones=dedup, severidad='alta')
        return textos, None

    @staticmethod
    def _preparar_contexto_verificador(paquete: PaqueteGrounding, textos: Textos) -> str:
        perfil_compacto: dict = {
            'intereses_vigentes': paquete.intereses_vigentes,
            'fortalezas_declaradas': paquete.fortalezas_declaradas,
            'preferencia_declarada': paquete.preferencia_declarada,
            'presupuesto_conocido': paquete.presupuesto_conocido,
            'exploratorio': paquete.exploratorio,
            'categoria_preocupacion': paquete.categoria_preocupacion,
        }
        if paquete.intereses_retirados:
            perfil_compacto['intereses_retirados'] = paquete.intereses_retirados
        payload = {
            'perfil_grounded': perfil_compacto,
            'caminos_grounded': [
                {
                    'carrera_id': c.carrera_id,
                    'opcion_para_explorar': c.opcion_para_explorar,
                    'requiere_abstencion': c.requiere_abstencion,
                    'hechos_catalogo': {
                        'nombre': c.hechos.nombre,
                        'tipo': c.hechos.tipo,
                        'area': c.hechos.area,
                        'salidas_laborales': c.hechos.salidas_laborales,
                        'cursos_relacionados': c.hechos.cursos_relacionados,
                        'opcion_publica_o_gratuita': c.hechos.opcion_publica_o_gratuita,
                        'datos_numericos_backend': c.hechos.datos_numericos_backend.model_dump(),
                    },
                    'evidencias': [f"{ev.evidencia_id}: {ev.texto}" for ev in c.evidencias_trazables],
                }
                for c in paquete.caminos
            ],
            'textos_generados': textos.model_dump(),
        }
        return json.dumps(payload, ensure_ascii=False)

    @staticmethod
    def _finalizar_revision(payload: dict) -> Revision:
        resultado = Revision.model_validate(payload)
        if resultado.errores or resultado.correcciones or resultado.severidad != 'ninguna':
            resultado.aprobado = False
        return resultado

    def verificar(self, perfil, recomendaciones, textos, *, prompt_sistema=None, repositorio=None):
        paquete = construir_grounding(perfil, recomendaciones, repositorio=repositorio)
        textos, rechazo = self._validar_local(recomendaciones, textos, perfil=perfil, paquete=paquete)
        if rechazo is not None:
            return rechazo
        if self.llm and self.autorizar_envio:
            contexto = self._preparar_contexto_verificador(paquete, textos)
            payload = self.llm.chat_json(
                PROMPT if prompt_sistema is None else prompt_sistema,
                contexto,
                validator=Revision.model_validate,
            )
            return self._finalizar_revision(payload)
        return Revision(aprobado=True)

    async def averificar(self, perfil, recomendaciones, textos, *, prompt_sistema=None, repositorio=None):
        paquete = construir_grounding(perfil, recomendaciones, repositorio=repositorio)
        textos, rechazo = self._validar_local(recomendaciones, textos, perfil=perfil, paquete=paquete)
        if rechazo is not None:
            return rechazo
        if self.llm and self.autorizar_envio:
            contexto = self._preparar_contexto_verificador(paquete, textos)
            payload = await self.llm.achat_json(
                PROMPT if prompt_sistema is None else prompt_sistema,
                contexto,
                validator=Revision.model_validate,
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
