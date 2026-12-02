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
from app.vocabulario import normalizar

PROMPT = (Path(__file__).resolve().parents[1] / 'prompts/explicador.txt').read_text(encoding='utf-8')


def _fragmento_seguro(texto: str) -> str:
    limpio = (texto or '').strip()
    if not limpio:
        return ''
    from app.agentes.verificador import CIFRAS_EN_PALABRAS, PROHIBIDO

    norm = normalizar(limpio)
    if re.search(r'\d', limpio) or CIFRAS_EN_PALABRAS.search(norm) or PROHIBIDO.search(norm):
        return ''
    try:
        validar_texto(limpio)
    except ValueError:
        return ''
    return limpio


def _cursos_altos_perfil(perfil, cursos_relacionados: str = '') -> list[str]:
    notas = getattr(perfil, 'notas', None) or {}
    altos = [curso for curso, val in notas.items() if val in ('AD', 'A') and _fragmento_seguro(curso)]
    if not cursos_relacionados:
        return altos[:3]
    rel_norm = normalizar(cursos_relacionados)
    relacionados = [c for c in altos if normalizar(c) in rel_norm]
    return (relacionados or altos)[:3]


def _resumen_presupuesto(perfil, caminos_g) -> str:
    pres = getattr(perfil, 'presupuesto_max_soles', None)
    hay_publica = any(cg.hechos.opcion_publica_o_gratuita is True for cg in caminos_g)
    hay_fuera = any(
        any(ev.evidencia_id.endswith('-INF-ASEQ') and 'supera' in normalizar(ev.texto) for ev in cg.evidencias_trazables)
        for cg in caminos_g
    )
    if pres == 0:
        base = 'Se prioriza alternativa pública o con beca según el presupuesto declarado.'
    elif pres is not None:
        base = (
            'Algunas rutas podrían requerir apoyo o beca frente al presupuesto declarado; conviene comparar sus costos mensuales referenciales.'
            if hay_fuera
            else 'Las opciones mostradas contemplan el presupuesto mensual referido.'
        )
    else:
        base = 'El presupuesto familiar aún está abierto; conviene revisar en las tarjetas los rangos referenciales.'
    if hay_publica:
        base += ' Hay alternativa pública o gratuita referencial disponible.'
    return base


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
                'cursos_relacionados': camino_g.hechos.cursos_relacionados,
                'opcion_publica_o_gratuita': camino_g.hechos.opcion_publica_o_gratuita,
            }
            for valor in hechos_cualitativos.values():
                if isinstance(valor, str) and valor:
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
            'notas_destacadas': _cursos_altos_perfil(perfil),
            'preferencia_declarada': paquete.preferencia_declarada,
            'resumen_presupuesto': _resumen_presupuesto(perfil, paquete.caminos),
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
        pref = _fragmento_seguro(paquete.preferencia_declarada or '')
        pref_norm = normalizar(pref)

        def _encaja_preferencia(tipo: str) -> bool:
            if not pref_norm or pref_norm in ('todavia no sabe', 'no se'):
                return False
            t_norm = normalizar(tipo)
            if 'tecnic' in pref_norm and 'tecnic' in t_norm:
                return True
            if 'universi' in pref_norm and 'universi' in t_norm:
                return True
            return False

        def _nombre_sin_cifras(texto: str, tipo_alt: str) -> str:
            limpio = _fragmento_seguro(texto)
            if limpio:
                return limpio
            sin_digitos = _fragmento_seguro(re.sub(r'\s*\d+\b', '', texto or ''))
            if sin_digitos:
                return sin_digitos
            return _fragmento_seguro(tipo_alt) or 'Alternativa recomendada'

        def _salidas_sin_colision(camino_g) -> str:
            bruto = _fragmento_seguro(camino_g.hechos.salidas_laborales)
            if not bruto:
                return ''
            otros = [
                normalizar(otro.hechos.nombre)
                for otro in paquete.caminos
                if otro.carrera_id != camino_g.carrera_id and normalizar(otro.hechos.nombre)
            ]
            partes_ok = [
                seg.strip()
                for seg in bruto.split(';')
                if seg.strip()
                and not any(re.search(rf'\b{re.escape(nom)}\b', normalizar(seg)) for nom in otros)
            ]
            return '; '.join(partes_ok)

        def _detalle_hechos(camino_g) -> tuple[str, str, str, str]:
            nombre = _nombre_sin_cifras(camino_g.hechos.nombre, camino_g.hechos.tipo)
            tipo = _fragmento_seguro(camino_g.hechos.tipo) or 'opción formativa'
            area = _fragmento_seguro(camino_g.hechos.area)
            salidas = _salidas_sin_colision(camino_g)
            cursos = _fragmento_seguro(camino_g.hechos.cursos_relacionados)
            return nombre, f'{tipo} en {area}' if area else tipo, salidas, cursos

        def _paso_carrera(camino_g) -> str:
            cursos = _fragmento_seguro(camino_g.hechos.cursos_relacionados)
            salidas = _salidas_sin_colision(camino_g)
            if cursos and salidas:
                paso = f'Revisa la malla de {cursos} y conversa con tu tutor sobre el campo de {salidas}.'
            elif cursos:
                paso = f'Revisa los cursos clave ({cursos}) y compara qué tanto disfrutas esas materias.'
            elif salidas:
                paso = f'Explora qué tareas reales realiza quien trabaja en {salidas} y coméntalo en casa.'
            else:
                paso = 'Revisa el plan de estudios y conversa con tu tutor sobre lo que te interesa.'
            return paso[:300]

        def razon(c, camino_g):
            nombre, marco, salidas, cursos = _detalle_hechos(camino_g)
            cursos_altos = _cursos_altos_perfil(perfil, cursos)
            tiene_fort_ev = bool(paquete.fortalezas_declaradas) and any(
                ev.evidencia_id.endswith(('-INF-FORT', '-PREF-FORT')) for ev in camino_g.evidencias_trazables
            )
            if c.opcion_para_explorar:
                evs = [e.evidencia_id for e in camino_g.evidencias_trazables if e.evidencia_id.endswith('-ABSTENCION')]
                extra = f' Permite explorar {salidas}.' if salidas else ''
                texto = (
                    f'Esta alternativa ({marco}) requiere más exploración; faltan evidencias de afinidad directa con tu perfil.{extra}'
                )[:600]
                return texto, (evs[:2] or camino_g.evidencia_ids_validos[:1]), _paso_carrera(camino_g)

            intereses, fortalezas = coincidencias_declaradas(perfil, c)
            coincidencias = [_fragmento_seguro(i) for i in intereses if _fragmento_seguro(i)]
            forts_seg = [_fragmento_seguro(f) for f in fortalezas if _fragmento_seguro(f)]
            complementos: list[str] = []
            if cursos_altos:
                complementos.append(f"buen desempeño en {', '.join(cursos_altos)}")
            if _encaja_preferencia(camino_g.hechos.tipo):
                complementos.append(f'tu preferencia por {pref}')

            if coincidencias:
                temas = ', '.join(coincidencias[:3])
                texto = f'Tu interés por {temas} conecta con esta opción de {marco}'
                if forts_seg and tiene_fort_ev:
                    texto += f" y tus fortalezas en {', '.join(forts_seg[:2])}"
                if complementos:
                    texto += f", respaldado por {' y '.join(complementos)}"
                texto += f'. Puede orientarte hacia {salidas}.' if salidas else '.'
                evs = [
                    e.evidencia_id
                    for e in camino_g.evidencias_trazables
                    if e.evidencia_id.endswith(('-PREF-INT-01', '-PREF-INT-02', '-INF-INT', '-INF-NOTA', '-HECHO-CAT'))
                ]
                return texto[:600], evs[:4], _paso_carrera(camino_g)

            if forts_seg and tiene_fort_ev:
                texto = f'Hay coincidencias con tus fortalezas en actividades relacionadas con {forts_seg[0]} en esta opción de {marco}'
                if complementos:
                    texto += f", junto con {' y '.join(complementos)}"
                texto += f'. Proyecta desempeño hacia {salidas}.' if salidas else '. Puedes explorarlas con tu tutor.'
                evs = [
                    e.evidencia_id
                    for e in camino_g.evidencias_trazables
                    if e.evidencia_id.endswith(('-PREF-FORT', '-INF-FORT', '-INF-NOTA', '-HECHO-CAT'))
                ]
                return texto[:600], evs[:4], _paso_carrera(camino_g)

            evs = [e.evidencia_id for e in camino_g.evidencias_trazables if e.evidencia_id.endswith('-ABSTENCION')]
            texto = f'Esta alternativa ({marco}) requiere más exploración; faltan evidencias de afinidad.'
            return texto[:600], (evs[:2] or camino_g.evidencia_ids_validos[:1]), _paso_carrera(camino_g)

        respuesta = respuesta_preocupacion(perfil.preocupacion)
        explicaciones = []
        resumenes_familia = []
        for c, camino_g in zip(recomendaciones, paquete.caminos):
            por_que, ev_ids, paso = razon(c, camino_g)
            explicaciones.append(
                Razon(
                    carrera_id=c.carrera_id,
                    por_que_tu=por_que,
                    siguiente_paso=paso,
                    evidencia_ids=ev_ids,
                )
            )
            nombre = _nombre_sin_cifras(camino_g.hechos.nombre, camino_g.hechos.tipo)
            tipo = _fragmento_seguro(camino_g.hechos.tipo) or 'Opción'
            motivo_corto = por_que.split('.', 1)[0].strip()
            resumenes_familia.append(f'• {nombre} ({tipo}): {motivo_corto}.')

        partes_sintesis: list[str] = []
        ints_seg = [_fragmento_seguro(i) for i in paquete.intereses_vigentes if _fragmento_seguro(i)]
        forts_p = [_fragmento_seguro(f) for f in paquete.fortalezas_declaradas if _fragmento_seguro(f)]
        if ints_seg:
            partes_sintesis.append(f"intereses en {', '.join(ints_seg[:4])}")
        if forts_p:
            partes_sintesis.append(f"fortalezas en {', '.join(forts_p[:3])}")
        if pref and pref_norm not in ('todavia no sabe', 'no se'):
            partes_sintesis.append(f'preferencia por {pref}')
        notas_p = _cursos_altos_perfil(perfil)
        if notas_p:
            partes_sintesis.append(f"desempeño destacado en {', '.join(notas_p)}")

        sintesis = (
            f"Síntesis vocacional: se identificaron {', '.join(partes_sintesis)}."
            if partes_sintesis
            else 'Síntesis vocacional: el perfil se encuentra en exploración inicial abierta.'
        )
        economia = f'Consideración económica: {_resumen_presupuesto(perfil, paquete.caminos)}'
        pautas = (
            'Orientaciones para conversar en casa: comparen los cursos, la duración y los costos mensuales referenciales de cada ficha, '
            'escuchen qué actividades entusiasman más sin presionar.'
        )
        cierre = 'Recuerda: Rumbo orienta y el estudiante conserva siempre la decisión final.'
        bloque_caminos = 'Alternativas recomendadas:\n' + '\n'.join(resumenes_familia)
        familia_texto = f'{sintesis}\n{bloque_caminos}\n{economia}\n{pautas}\n{cierre}'
        if len(familia_texto) > 1500:
            exceso = len(familia_texto) - 1500
            bloque_recortado = bloque_caminos[: max(40, len(bloque_caminos) - exceso - 3)].rstrip() + '...'
            familia_texto = f'{sintesis}\n{bloque_recortado}\n{economia}\n{pautas}\n{cierre}'[:1500]

        return Textos(
            explicaciones=explicaciones,
            respuesta_preocupacion=respuesta,
            familia=familia_texto,
        )
