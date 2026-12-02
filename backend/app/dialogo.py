"""Banco compartido y conversación local; el navegador nunca controla el recorrido."""
from copy import deepcopy
import json
from pathlib import Path
from threading import Lock
from typing import Literal
from uuid import uuid4
from pydantic import Field, model_validator
from app.modelos import Modelo, Solicitud
from app.seguridad import validar_texto, necesita_apoyo
from app.agentes.entrevistador import APOYO, NEUTRAL
from app.aclaraciones import SesionAclaracion, limite_configurado


class OpcionBase(Modelo):
    id: str = Field(pattern=r'^[a-zA-Z0-9_-]{1,40}$')
    texto: str = Field(min_length=1, max_length=180)
    etiquetas: list[str] = Field(default_factory=list, max_length=5)


class RedaccionBase(Modelo):
    id: str = Field(pattern=r'^[a-zA-Z0-9_-]{1,40}$')
    texto: str = Field(min_length=1, max_length=500)


class PreguntaBase(Modelo):
    id: str = Field(pattern=r'^e[1-8]$')
    texto: str = Field(min_length=1, max_length=500)
    alternativas: list[OpcionBase] = Field(min_length=1, max_length=8)
    redacciones: list[RedaccionBase] = Field(default_factory=list, max_length=6)
    permite_texto_libre: bool = Field(default=True, strict=True)


class BancoPreguntas(Modelo):
    version: str = Field(min_length=1, max_length=60)
    demostracion: bool = Field(strict=True)
    preguntas: list[PreguntaBase] = Field(min_length=8, max_length=8)

    @model_validator(mode='after')
    def validar_banco(self):
        if [p.id for p in self.preguntas] != [f'e{i}' for i in range(1,9)]:
            raise ValueError('El banco debe contener e1–e8 en orden, sin duplicados')
        for p in self.preguntas:
            if len({o.id for o in p.alternativas}) != len(p.alternativas):
                raise ValueError('Identificadores de alternativas duplicados')
            if len({r.id for r in p.redacciones}) != len(p.redacciones) or any(r.id=='base' for r in p.redacciones):
                raise ValueError('Identificadores de redacción inválidos')
            for texto in [p.texto]+[o.texto for o in p.alternativas]+[r.texto for r in p.redacciones]+[
                    e for o in p.alternativas for e in o.etiquetas]:
                validar_texto(texto)
                if necesita_apoyo(texto):
                    raise ValueError('Contenido inseguro en el banco')
        return self

    @classmethod
    def cargar(cls, ruta):
        archivo=Path(ruta)
        if archivo.stat().st_size>100_000:
            raise ValueError('Banco demasiado grande')
        return cls.model_validate_json(archivo.read_text(encoding='utf-8'))

    def mapa_opciones(self):
        return {(p.id,o.id):list(o.etiquetas) for p in self.preguntas for o in p.alternativas}


class RespuestaChat(Modelo):
    turno_id: str = Field(min_length=1,max_length=100,strict=True)
    pregunta_id: str = Field(pattern=r'^e[1-8]$',strict=True)
    opciones: list[str] = Field(default_factory=list,max_length=8)
    texto_libre: str | None = Field(default=None,min_length=1,max_length=1000,strict=True)

    @model_validator(mode='after')
    def respuesta_no_vacia(self):
        if not self.opciones and not (self.texto_libre or '').strip():
            raise ValueError('Selecciona una alternativa o escribe una respuesta')
        if len(set(self.opciones))!=len(self.opciones):
            raise ValueError('Alternativas repetidas')
        return self


class SesionConversacion:
    """Estado efímero propiedad del backend; LLM solo con datos sintéticos autorizados.

    El banco definitivo se inyecta al crear la sesión. Su copia queda fijada durante
    la conversación, al igual que el límite de aclaraciones. No hay registro global.
    """
    def __init__(self, banco, entrevistador, *, permitir_llm_sintetico=False, max_aclaraciones=None,
                 llm_en_alternativas=True):
        self._banco=BancoPreguntas.model_validate(banco).model_copy(deep=True)
        self._entrevistador=entrevistador
        permitidas=entrevistador.etiquetas_permitidas
        if any(e not in permitidas for p in self._banco.preguntas for o in p.alternativas for e in o.etiquetas):
            raise ValueError('El banco contiene etiquetas fuera del vocabulario acordado')
        self._usar_llm=permitir_llm_sintetico is True
        if self._usar_llm and not self._banco.demostracion:
            raise ValueError('La inferencia conversacional externa sigue restringida a pruebas sintéticas')
        self._etiquetas_banco=frozenset(e for p in self._banco.preguntas for o in p.alternativas for e in o.etiquetas)
        self._llm_en_alternativas=llm_en_alternativas is True
        self._limite=limite_configurado(max_aclaraciones)
        self._lock=Lock()
        self._nonce=uuid4().hex
        self._historial=[]
        self._indice=0
        self._estado='entrevistando'
        self._reaccion='Hola, soy Rumbo. Vamos a explorar lo que te interesa, a tu ritmo.'
        if self._banco.demostracion:
            self._reaccion+=' Esta es una demo con preguntas provisionales.'
        self._transicion=''
        self._redaccion='base'
        self._aclaracion=None

    def _vista(self):
        pregunta=None
        if self._estado=='entrevistando':
            p=self._banco.preguntas[self._indice]
            textos={'base':p.texto,**{r.id:r.texto for r in p.redacciones}}
            pregunta={'id':p.id,'texto':textos[self._redaccion],
                      'alternativas':[{'id':o.id,'texto':o.texto} for o in p.alternativas],
                      'permite_texto_libre':p.permite_texto_libre}
        return {'estado_conversacion':self._estado,'reaccion_rumbo':self._reaccion,
                'transicion':self._transicion,'siguiente_pregunta':pregunta,
                'turno_id':f'{self._nonce}-{self._indice}' if pregunta else None,
                'progreso':{'respondidas':self._indice,'total':8},
                'banco':{'version':self._banco.version,'demostracion':self._banco.demostracion},
                'aclaracion':self._aclaracion.estado_publico() if self._aclaracion else None}

    def vista(self):
        with self._lock:
            return deepcopy(self._vista())

    def responder(self, valor, *, prompt_sistema=None):
        try:
            respuesta=RespuestaChat.model_validate(valor)
        except ValueError:
            raise ValueError('Respuesta conversacional inválida') from None
        with self._lock:
            if self._estado!='entrevistando' or respuesta.turno_id!=f'{self._nonce}-{self._indice}':
                raise ValueError('Turno cerrado, repetido o desactualizado')
            p=self._banco.preguntas[self._indice]
            if respuesta.pregunta_id!=p.id:
                raise ValueError('Pregunta fuera del turno actual')
            opciones={o.id:o for o in p.alternativas}
            if any(o not in opciones for o in respuesta.opciones) or (respuesta.texto_libre and not p.permite_texto_libre):
                raise ValueError('Alternativas o modalidad no autorizadas')
            texto=respuesta.texto_libre or ''
            if necesita_apoyo(texto):
                self._estado,self._reaccion,self._transicion='apoyo',APOYO,''
                return self._vista()
            validar_texto(texto)
            siguiente=self._banco.preguntas[self._indice+1] if self._indice<7 else None
            contexto={'historial':deepcopy(self._historial),'pregunta_actual':p.model_dump(),
                      'respuesta':respuesta.model_dump(exclude={'turno_id'}),
                      'siguiente':siguiente.model_dump() if siguiente else None}
            voz=self._entrevistador.conversar(contexto,
                autorizar_envio=self._usar_llm and (bool(texto) or self._llm_en_alternativas),
                prompt_sistema=prompt_sistema,etiquetas_contexto=self._etiquetas_banco)
            if voz['alerta_bienestar']:
                self._estado,self._reaccion,self._transicion='apoyo',APOYO,''
                return self._vista()
            self._historial.append({'pregunta_id':p.id,'opciones':list(respuesta.opciones),
                'alternativas_elegidas':[opciones[o].texto for o in respuesta.opciones],
                'texto_libre':texto,'etiquetas_interpretadas':list(dict.fromkeys([
                    *voz['etiquetas'],*(e for o in respuesta.opciones for e in opciones[o].etiquetas)]))})
            self._indice+=1
            self._estado='lista_para_orientar' if self._indice==8 else 'entrevistando'
            self._reaccion,self._transicion,self._redaccion=voz['frase'],voz['transicion'],voz['redaccion_id']
            return self._vista()

    def solicitud(self):
        """Puente canónico: no confía en etiquetas enviadas por el navegador."""
        with self._lock:
            if self._estado not in ('lista_para_orientar','aclarando','finalizada'):
                raise ValueError('La conversación no está lista para orientar')
            return Solicitud(escenarios=[{'id':r['pregunta_id'],'opciones':r['opciones'],
                'texto_libre':r['texto_libre'] or None} for r in self._historial])

    def orientar(self, flujo, *, diagnosticar=None, habilitar_aclaraciones=False, reinterpretar_texto=False):
        # A conserva los handlers; se reutilizan el grafo y el flujo de aclaraciones.
        with self._lock:
            if self._estado!='lista_para_orientar':
                raise ValueError('La orientación ya se inició o faltan respuestas')
            if flujo.analista.opciones!=self._banco.mapa_opciones():
                raise ValueError('El Analista y la conversación usan bancos distintos')
            if not self._usar_llm and (flujo.explicador.autorizar_envio or flujo.verificador.autorizar_envio):
                raise ValueError('El flujo local debe conservar deshabilitada la inferencia externa')
            if reinterpretar_texto and not self._usar_llm:
                raise ValueError('Reinterpretación externa no habilitada para esta conversación')
            solicitud=Solicitud(escenarios=[{'id':r['pregunta_id'],'opciones':r['opciones'],
                'texto_libre':(r['texto_libre'] or None) if reinterpretar_texto else None} for r in self._historial],
                intereses=[] if reinterpretar_texto else list(dict.fromkeys(
                    etiqueta for r in self._historial for etiqueta in r['etiquetas_interpretadas'])))
            resultado=flujo.orientar(solicitud)
            self._aclaracion=SesionAclaracion(flujo,resultado,diagnosticar=diagnosticar,
                habilitar=habilitar_aclaraciones,max_preguntas=self._limite)
            self._estado='aclarando' if self._aclaracion.estado_publico()['necesita_aclaracion'] else (
                'apoyo' if self._aclaracion.resultado_publico()['estado']=='apoyo' else 'finalizada')
            if self._estado=='apoyo':
                self._reaccion,self._transicion=APOYO,''
            return {'conversacion':self._vista(),'resultado':self._aclaracion.resultado_publico()}

    def aclarar(self, respuesta):
        with self._lock:
            if self._estado!='aclarando':
                raise ValueError('No hay una aclaración pendiente')
            estado=self._aclaracion.continuar(respuesta)
            self._estado='finalizada' if estado['finalizada'] else 'aclarando'
            self._reaccion=('Puedes conservar estas alternativas y explorarlas con calma.'
                if estado['motivo_fin'] in ('omitida','no_disponible') else
                'Gracias. Las alternativas se han revisado con tu respuesta.')
            return {'conversacion':self._vista(),'resultado':self._aclaracion.resultado_publico()}
