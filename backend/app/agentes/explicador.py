"""Generación de textos con grounding trazable por carrera_id y respaldo determinista."""

import json
import re
from pathlib import Path
from app.agentes.entrevistador import _soporta_json_schema_estricto
from app.evidencias import coincidencias_declaradas
from app.grounding import construir_grounding
from app.llm import LLMResponseError, LLMUnavailableError
from app.modelos import Razon, Textos
from app.preocupaciones import respuesta_preocupacion
from app.seguridad import validar_texto

PROMPT = (Path(__file__).resolve().parents[1] / 'prompts/explicador.txt').read_text(encoding='utf-8')


class Explicador:
    def __init__(self, llm=None, *, autorizar_envio=False):
        self.llm = llm
        self.autorizar_envio = autorizar_envio

    @staticmethod
    def _preparar_contexto(perfil, recomendaciones, correcciones, repositorio=None) -> str:
        # Cifras del catálogo y texto crudo de preocupación no salen hacia el modelo.
        paquete = construir_grounding(perfil, recomendaciones, repositorio=repositorio)
        caminos = []
        for carrera, camino_g in zip(recomendaciones, paquete.caminos):
            for evidencia in carrera.evidencias:
                validar_texto(evidencia)
            hechos_cualitativos = {
                'nombre': camino_g.hechos.nombre,
                'tipo': camino_g.hechos.tipo,
                'area': camino_g.hechos.area,
                'salidas_laborales': camino_g.hechos.salidas_laborales,
                'requisitos': camino_g.hechos.requisitos,
            }
            for valor in hechos_cualitativos.values():
                if valor:
                    validar_texto(valor)
            for ev in camino_g.evidencias_trazables:
                validar_texto(ev.texto)
            caminos.append({
                'carrera_id': carrera.carrera_id,
                'opcion_para_explorar': carrera.opcion_para_explorar,
                'requiere_abstencion': camino_g.requiere_abstencion,
                'hechos_carrera': hechos_cualitativos,
                'evidencias_trazables': [
                    {'evidencia_id': ev.evidencia_id, 'tipo': ev.tipo, 'texto': ev.texto}
                    for ev in camino_g.evidencias_trazables
                ],
                'datos_no_disponibles': camino_g.hechos.datos_no_disponibles,
            })
        contexto = {
            'intereses': paquete.intereses_vigentes,
            'intereses_retirados': paquete.intereses_retirados,
            'fortalezas_declaradas': paquete.fortalezas_declaradas,
            'preferencia_declarada': paquete.preferencia_declarada,
            'caminos': caminos,
            'correcciones': correcciones or [],
            'categoria_preocupacion': paquete.categoria_preocupacion,
            'cifras_entregadas_por_backend': ['duracion_anios', 'pension_mensual_min_soles_ref', 'pension_mensual_max_soles_ref'],
        }
        return json.dumps(contexto, ensure_ascii=False)

    @staticmethod
    def _esquema_explicacion(recomendaciones) -> dict:
        ids = [c.carrera_id for c in recomendaciones]
        n = len(ids)
        return {
            'name': 'respuesta_explicador_rumbo',
            'strict': True,
            'schema': {
                'type': 'object',
                'additionalProperties': False,
                'properties': {
                    'explicaciones': {
                        'type': 'array',
                        'minItems': n,
                        'maxItems': n,
                        'items': {
                            'type': 'object',
                            'additionalProperties': False,
                            'properties': {
                                'carrera_id': {'type': 'string', 'enum': ids},
                                'por_que_tu': {'type': 'string'},
                                'siguiente_paso': {'type': 'string'},
                                'evidencia_ids': {'type': 'array', 'items': {'type': 'string'}},
                            },
                            'required': ['carrera_id', 'por_que_tu', 'siguiente_paso', 'evidencia_ids'],
                        },
                    },
                    'respuesta_preocupacion': {'type': 'string'},
                    'familia': {'type': 'string'},
                },
                'required': ['explicaciones', 'respuesta_preocupacion', 'familia'],
            },
        }

    @staticmethod
    def _validar_textos(payload: dict, recomendaciones) -> Textos:
        textos = Textos.model_validate(payload)
        esperados = [c.carrera_id for c in recomendaciones]
        if [r.carrera_id for r in textos.explicaciones] != esperados:
            raise LLMResponseError('Las explicaciones no coinciden con el orden o IDs recomendados')
        return textos

    def explicar(self, perfil, recomendaciones, correcciones=None, *, prompt_sistema=None):
        if self.llm is None or not self.autorizar_envio:
            return self.respaldo(perfil, recomendaciones)
        payload = self._preparar_contexto(perfil, recomendaciones, correcciones)
        prompt = PROMPT if prompt_sistema is None else prompt_sistema
        val_error = {'activo': False}

        def validar(data):
            try:
                self._validar_textos(data, recomendaciones)
            except Exception:
                val_error['activo'] = True
                raise

        schema = self._esquema_explicacion(recomendaciones) if _soporta_json_schema_estricto(self.llm) else None
        kwargs = {'validator': validar}
        if schema is not None:
            kwargs['response_schema'] = schema
        try:
            datos = self.llm.chat_json(prompt, payload, **kwargs)
        except (LLMResponseError, LLMUnavailableError) as exc:
            truncado = isinstance(getattr(exc, '__cause__', None), json.JSONDecodeError)
            rechazo_esquema = (
                (isinstance(exc, LLMResponseError) and not truncado)
                or bool(getattr(exc, 'permanente', False))
            )
            if schema is not None and not val_error['activo'] and rechazo_esquema:
                kwargs.pop('response_schema', None)
                datos = self.llm.chat_json(prompt, payload, **kwargs)
            else:
                raise
        return self._validar_textos(datos, recomendaciones)

    async def aexplicar(self, perfil, recomendaciones, correcciones=None, *, prompt_sistema=None):
        if self.llm is None or not self.autorizar_envio:
            return self.respaldo(perfil, recomendaciones)
        payload = self._preparar_contexto(perfil, recomendaciones, correcciones)
        prompt = PROMPT if prompt_sistema is None else prompt_sistema
        val_error = {'activo': False}

        def validar(data):
            try:
                self._validar_textos(data, recomendaciones)
            except Exception:
                val_error['activo'] = True
                raise

        schema = self._esquema_explicacion(recomendaciones) if _soporta_json_schema_estricto(self.llm) else None
        kwargs = {'validator': validar}
        if schema is not None:
            kwargs['response_schema'] = schema
        try:
            datos = await self.llm.achat_json(prompt, payload, **kwargs)
        except (LLMResponseError, LLMUnavailableError) as exc:
            truncado = isinstance(getattr(exc, '__cause__', None), json.JSONDecodeError)
            rechazo_esquema = (
                (isinstance(exc, LLMResponseError) and not truncado)
                or bool(getattr(exc, 'permanente', False))
            )
            if schema is not None and not val_error['activo'] and rechazo_esquema:
                kwargs.pop('response_schema', None)
                datos = await self.llm.achat_json(prompt, payload, **kwargs)
            else:
                raise
        return self._validar_textos(datos, recomendaciones)

    @staticmethod
    def respaldo(perfil, recomendaciones, repositorio=None):
        paquete = construir_grounding(perfil, recomendaciones, repositorio=repositorio)

        def razon(c, camino_g):
            if c.opcion_para_explorar:
                evs = [e.evidencia_id for e in camino_g.evidencias_trazables if e.evidencia_id.endswith('-ABSTENCION')]
                return (
                    'Esta alternativa requiere más exploración; faltan evidencias de afinidad.',
                    evs[:2] or camino_g.evidencia_ids_validos[:1],
                )
            intereses, fortalezas = coincidencias_declaradas(perfil, c)
            coincidencias = [i for i in intereses if not re.search(r'\d', i)]
            if coincidencias:
                validar_texto(coincidencias[0])
                evs = [
                    e.evidencia_id
                    for e in camino_g.evidencias_trazables
                    if e.evidencia_id.endswith(('-PREF-INT-01', '-INF-INT', '-HECHO-CAT'))
                ]
                return (
                    f'Tu interés por {coincidencias[0]} es una pista para explorar esta alternativa con tu tutor.',
                    evs[:4],
                )
            if fortalezas:
                actividad = fortalezas[0]
                validar_texto(actividad)
                evs = [
                    e.evidencia_id
                    for e in camino_g.evidencias_trazables
                    if e.evidencia_id.endswith(('-PREF-FORT', '-INF-FORT', '-HECHO-CAT'))
                ]
                return (
                    f'Hay coincidencias con tus fortalezas en actividades relacionadas con {actividad}. Puedes explorarlas con tu tutor.',
                    evs[:4],
                )
            evs = [e.evidencia_id for e in camino_g.evidencias_trazables if e.evidencia_id.endswith('-ABSTENCION')]
            return (
                'Esta alternativa requiere más exploración; faltan evidencias de afinidad.',
                evs[:2] or camino_g.evidencia_ids_validos[:1],
            )

        respuesta = respuesta_preocupacion(perfil.preocupacion)
        explicaciones = []
        for c, camino_g in zip(recomendaciones, paquete.caminos):
            por_que, ev_ids = razon(c, camino_g)
            explicaciones.append(
                Razon(
                    carrera_id=c.carrera_id,
                    por_que_tu=por_que,
                    siguiente_paso='Revisa el plan de estudios y conversa con tu tutor sobre lo que te interesa.',
                    evidencia_ids=ev_ids,
                )
            )
        return Textos(
            explicaciones=explicaciones,
            respuesta_preocupacion=respuesta,
            familia='Estas alternativas sirven para conversar y explorar juntos. La herramienta orienta y no decide por el estudiante.',
        )
