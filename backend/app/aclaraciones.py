"""Continuación local opcional, determinista y acotada; no altera el grafo ni HTTP."""
from copy import deepcopy
from dataclasses import dataclass
import math
import os
from threading import Lock
from typing import Literal
from uuid import uuid4
from pydantic import Field, StrictStr, StrictFloat, model_validator
from app.modelos import Modelo, Perfil, Carrera
from app.contrato_publico import orientacion_publica
from app.agentes.explicador import Explicador
from app.agentes.verificador import Verificador, verificar_datos
from app.motor_afinidad import tipo_preferencia
from app.seguridad import validar_texto

MAX_PREGUNTAS_ACLARACION = 3
TIPOS_DE_PREFERENCIA = {'tecnica', 'universidad', 'universidad_publica'}  # ya distinguen técnica/universitaria


def limite_configurado(valor=None):
    valor = os.environ.get('MAX_PREGUNTAS_ACLARACION', '3') if valor is None else valor
    if isinstance(valor, bool) or not (type(valor) is int or isinstance(valor, str) and valor.isdecimal()):
        raise ValueError('Límite de aclaraciones inválido')
    limite = int(valor)
    if not 0 <= limite <= MAX_PREGUNTAS_ACLARACION:
        raise ValueError('El límite debe estar entre cero y tres')
    return limite


class Ambiguedad(Modelo):
    campo: Literal['preferencia', 'intereses', 'presupuesto_max_soles']
    motivo: Literal['empate', 'informacion_insuficiente']
    valores_autorizados: list[StrictStr | StrictFloat] = Field(min_length=2, max_length=8, strict=True)


class DiagnosticoAclaracion(Modelo):
    ambiguedades: list[Ambiguedad] = Field(default_factory=list, max_length=3)


class RespuestaAclaracion(Modelo):
    pregunta_id: str = Field(min_length=1, max_length=100, strict=True)
    opcion_id: str | None = Field(default=None, min_length=1, max_length=20, strict=True)
    omitir: bool = Field(default=False, strict=True)

    @model_validator(mode='after')
    def accion_unica(self):
        if self.omitir == (self.opcion_id is not None):
            raise ValueError('Indica una opción o la acción de omitir')
        return self


@dataclass(frozen=True)
class Opcion:
    id: str
    etiqueta: str
    valor: str | float


@dataclass(frozen=True)
class Pregunta:
    id: str
    campo: str
    texto: str
    motivo: str
    opciones: tuple[Opcion, ...]


PLANTILLAS = {
    'preferencia': '¿Qué tipo de alternativa de las mostradas te gustaría explorar primero?',
    'intereses': '¿Cuál de estas actividades relacionadas con las alternativas te interesa explorar?',
    'presupuesto_max_soles': '¿Cuál de estos montos declararías como tu máximo mensual educativo en soles?',
}
TIPOS = {'Programa técnico': 'programa técnico', 'Carrera universitaria': 'universidad'}


def opciones_verificadas(ambiguedad, carreras):
    """Las opciones del diagnóstico se contrastan con el catálogo ya verificado."""
    datos = [c.datos_catalogo for c in carreras]
    if ambiguedad.campo == 'preferencia':
        permitidos = {TIPOS[d['tipo']]: d['tipo'] for d in datos if d.get('tipo') in TIPOS}
    elif ambiguedad.campo == 'intereses':
        permitidos = {t.strip(): t.strip() for d in datos
                      for t in d.get('intereses_afines', '').split(';') if t.strip()}
    else:
        permitidos = {d[k]: str(d[k]) + ' soles mensuales' for d in datos for k in (
            'pension_mensual_min_soles_ref', 'pension_mensual_max_soles_ref')
            if type(d.get(k)) in (int, float) and math.isfinite(d[k]) and d[k] >= 0}
    opciones = []
    vistos = set()
    for valor in ambiguedad.valores_autorizados:
        if ambiguedad.campo == 'presupuesto_max_soles':
            valido = type(valor) in (int, float) and math.isfinite(valor) and valor >= 0
        else:
            valido = isinstance(valor, str)
        if not valido or valor not in permitidos or valor in vistos:
            raise ValueError('Opciones de aclaración no autorizadas')
        etiqueta = permitidos[valor]
        validar_texto(etiqueta)
        vistos.add(valor)
        opciones.append(Opcion(f'o{len(opciones)+1}', etiqueta, valor))
    return tuple(opciones)


class SesionAclaracion:
    """A conserva esta instancia solo durante una orientación, nunca en el cliente.

    diagnosticar(perfil, carreras) debe devolver DiagnosticoAclaracion desde el
    Buscador/adaptador de A. Sin ese contexto, el resultado v1 sigue disponible.
    Las búsquedas y explicaciones posteriores son locales, sin clientes LLM.
    """
    def __init__(self, flujo, resultado, *, diagnosticar=None, habilitar=False, max_preguntas=None):
        self._lock = Lock()
        self._limite = limite_configurado(max_preguntas)
        self._flujo = flujo
        self._diagnosticar = diagnosticar
        resultado = deepcopy(resultado)
        self._publico = orientacion_publica(resultado)
        self._perfil = None
        self._carreras = []
        self._pregunta = None
        self._realizadas = 0
        self._campos_preguntados = set()
        self._finalizada = False
        self._motivo_fin = None
        self._nonce = uuid4().hex
        if self._publico['estado'] == 'apoyo':
            self._cerrar('apoyo')
            return
        self._perfil = Perfil.model_validate(resultado['perfil'])
        self._carreras = [Carrera.model_validate(c) for c in resultado['caminos']]
        self._verificar_carreras(self._carreras)
        if not habilitar or not self._limite:
            self._cerrar('deshabilitada')
        else:
            self._siguiente()

    def _verificar_carreras(self, carreras):
        fuente = self._flujo.repositorio.obtener([c.carrera_id for c in carreras])
        verificar_datos(carreras, fuente)

    def _cerrar(self, motivo):
        self._finalizada, self._motivo_fin, self._pregunta = True, motivo, None

    def _siguiente(self):
        if self._diagnosticar is None:
            self._cerrar('sin_contexto')
            return
        try:
            diagnostico = DiagnosticoAclaracion.model_validate(self._diagnosticar(
                self._perfil.model_copy(deep=True), deepcopy(self._carreras)))
            if not diagnostico.ambiguedades:
                self._cerrar('sin_ambiguedades')
                return
            if self._realizadas >= self._limite:
                self._cerrar('limite')
                return
            for ambiguedad in diagnostico.ambiguedades:
                if ambiguedad.campo in self._campos_preguntados:
                    continue
                opciones = opciones_verificadas(ambiguedad, self._carreras)
                # No preguntar algo que solo reafirmaría la preferencia ya declarada.
                if ambiguedad.campo == 'preferencia' and self._perfil.preferencia in {o.valor for o in opciones}:
                    continue
                if ambiguedad.campo == 'presupuesto_max_soles' and self._perfil.presupuesto_max_soles is not None:
                    continue
                if ambiguedad.campo == 'intereses':
                    opciones = tuple(o for o in opciones if o.valor not in self._perfil.intereses)
                    if len(opciones) < 2:
                        continue
                self._realizadas += 1
                self._campos_preguntados.add(ambiguedad.campo)
                self._pregunta = Pregunta(f'{self._nonce}-{self._realizadas}', ambiguedad.campo,
                    PLANTILLAS[ambiguedad.campo], ambiguedad.motivo, opciones)
                return
            self._cerrar('sin_preguntas_nuevas')
        except Exception:
            # Un fallo opcional no descarta la orientación ya verificada.
            self._cerrar('no_disponible')

    def resultado_publico(self):
        with self._lock:
            return deepcopy(self._publico)

    @property
    def perfil(self):
        with self._lock:
            return self._perfil.model_copy(deep=True) if self._perfil is not None else None

    def _estado(self):
        p = self._pregunta
        return {'necesita_aclaracion': p is not None, 'pregunta_id': p.id if p else None,
                'pregunta_aclaracion': p.texto if p else None,
                'opciones_aclaracion': [{'id': o.id, 'etiqueta': o.etiqueta} for o in p.opciones] if p else [],
                'motivo_aclaracion': p.motivo if p else None, 'preguntas_realizadas': self._realizadas,
                'max_preguntas': self._limite, 'finalizada': self._finalizada, 'motivo_fin': self._motivo_fin}

    def estado_publico(self):
        with self._lock:
            return self._estado()

    def continuar(self, respuesta):
        try:
            respuesta = RespuestaAclaracion.model_validate(respuesta)
        except ValueError:
            raise ValueError('Respuesta de aclaración inválida') from None
        with self._lock:
            p = self._pregunta
            if self._finalizada or p is None or respuesta.pregunta_id != p.id:
                raise ValueError('Aclaración finalizada, repetida o desactualizada')
            if respuesta.omitir:
                self._cerrar('omitida')
                return self._estado()
            opcion = next((o for o in p.opciones if o.id == respuesta.opcion_id), None)
            if opcion is None:
                raise ValueError('Respuesta fuera de las opciones autorizadas')
            candidato = self._perfil.model_copy(deep=True)
            if p.campo == 'intereses':
                candidato.intereses = list(dict.fromkeys([*candidato.intereses, opcion.valor]))
                candidato.exploratorio = False
            else:
                setattr(candidato, p.campo, opcion.valor)
            try:
                carreras = self._flujo.buscador.buscar(candidato.model_copy(deep=True))
                self._verificar_carreras(carreras)
                textos = Explicador.respaldo(candidato, carreras)
                if not Verificador().verificar(candidato, carreras, textos).aprobado:
                    raise ValueError('Resultado no verificado')
                resultado = {'estado': 'completado', 'verificado': True,
                             'caminos': [c.model_dump() for c in carreras], 'textos': textos.model_dump()}
                publico = orientacion_publica(resultado)
            except Exception:
                self._cerrar('no_disponible')
                return self._estado()
            # Actualización atómica: errores no mutan el perfil ni el último resultado.
            self._perfil, self._carreras, self._publico = candidato, carreras, publico
            self._pregunta = None
            self._siguiente()
            return self._estado()


def diagnostico_desde_buscador(buscador):
    """Adaptador determinista sobre Buscador.buscar_con_pregunta() y las carreras verificadas."""
    def _diagnosticar(perfil: Perfil, carreras: list[Carrera]) -> dict:
        motivo_preferencia = 'informacion_insuficiente'
        if hasattr(buscador, 'buscar_con_pregunta'):
            diag = buscador.buscar_con_pregunta(perfil)
            niveles = diag.get('niveles') or {}
            if sum(1 for v in niveles.values() if v == 1) >= 2:
                motivo_preferencia = 'empate'
        datos = [c.datos_catalogo for c in carreras]
        # La preferencia solo desempata si ya es un tipo de carrera; "pública o con beca",
        # ubicación o vacía no distinguen entre técnica y universitaria: se pregunta.
        preferencia_de_tipo = tipo_preferencia(perfil.preferencia) in TIPOS_DE_PREFERENCIA
        candidatos = [
            ('preferencia', motivo_preferencia, not preferencia_de_tipo,
             sorted({TIPOS[d['tipo']] for d in datos if d.get('tipo') in TIPOS})),
            ('intereses', 'informacion_insuficiente', not perfil.intereses,
             sorted({t.strip() for d in datos for t in str(d.get('intereses_afines', '')).split(';') if t.strip()})),
            ('presupuesto_max_soles', 'informacion_insuficiente', perfil.presupuesto_max_soles is None,
             sorted({
                 d[k] for d in datos for k in ('pension_mensual_min_soles_ref', 'pension_mensual_max_soles_ref')
                 if type(d.get(k)) in (int, float) and math.isfinite(d[k]) and d[k] >= 0
             })),
        ]
        return {
            'ambiguedades': [
                {'campo': campo, 'motivo': motivo, 'valores_autorizados': valores[:8]}
                for campo, motivo, pendiente, valores in candidatos
                if pendiente and len(valores) >= 2
            ][:3]
        }

    return _diagnosticar
