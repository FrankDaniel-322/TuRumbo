"""Nodos pequeños que reutilizan agentes, validaciones y presupuestos existentes."""
import asyncio
import time
from langgraph._internal._runnable import RunnableCallable
from langgraph.runtime import Runtime
from langsmith import tracing_context
from pydantic import BaseModel, ConfigDict, Field
from app.llm import LLMError, PresupuestoLLM, presupuesto_llm
from app.modelos import PATRON_ID_PREGUNTA, Solicitud, Perfil, Carrera, Textos
from app.agentes.entrevistador import APOYO
from app.agentes.explicador import Explicador
from app.agentes.verificador import Verificador, verificar_datos
from app.seguridad import necesita_apoyo, validar_texto
from .estado import Estado, Contexto


class ErrorOrientacion(Exception):
    """No fue posible producir una respuesta segura."""


class ReaccionEntrada(BaseModel):
    model_config = ConfigDict(extra='forbid')
    pregunta_id: str = Field(pattern=PATRON_ID_PREGUNTA)
    texto_libre: str = Field(min_length=1, max_length=1000)


def textos_entrada(valor):
    if isinstance(valor, str):
        yield valor
    elif isinstance(valor, dict):
        for clave, item in valor.items():
            yield str(clave)
            yield from textos_entrada(item)
    elif isinstance(valor, list):
        for item in valor:
            yield from textos_entrada(item)


def opciones_prompt(prompt):
    return {'prompt_sistema': prompt} if prompt is not None else {}


class Nodos:
    def __init__(self, dependencias):
        self.d = dependencias

    def _iniciar_nodo(self, state: Estado, runtime: Runtime[Contexto]):
        inicio = time.perf_counter()
        contexto = Contexto.model_validate(runtime.context or {})
        if contexto.tiene_cambios() and not self.d.permitir_prompts_experimentales:
            raise ValueError('La edición experimental de prompts está deshabilitada en este flujo')
        if contexto.cancelacion.is_set():
            raise ErrorOrientacion('Solicitud cancelada')
        presupuesto = PresupuestoLLM(
            state.get('segundos', self.d.segundos),
            state.get('max_llamadas', self.d.max_llamadas),
            state.get('llamadas', 0),
            state.get('inicio', inicio),
            contexto.cancelacion,
        )
        return inicio, contexto, presupuesto

    @staticmethod
    def _cerrar_nodo(state: Estado, nombre: str, inicio: float, contexto: Contexto, presupuesto: PresupuestoLLM, cambios: dict):
        if contexto.cancelacion.is_set():
            raise ErrorOrientacion('Solicitud cancelada')
        latencias = {**state.get('latencias', {}), nombre: time.perf_counter() - inicio}
        if nombre in state.get('latencias', {}):
            latencias[nombre] += state['latencias'][nombre]
        return {
            **cambios,
            'llamadas': presupuesto.llamadas,
            'latencias': latencias,
            'nodos': state.get('nodos', []) + [nombre],
        }

    def _opciones_nodo(self, nombre, contexto):
        if self.d.permitir_prompts_experimentales and nombre in ('entrevistador', 'analista', 'explicador', 'verificador'):
            return {'prompt_sistema': contexto.para_nodo(nombre)}
        return {}

    def envolver(self, nombre):
        funcion_sync = getattr(self, nombre)
        funcion_async = getattr(self, f'a{nombre}', None)

        def ejecutar_sync(state: Estado, runtime: Runtime[Contexto]):
            inicio, contexto, presupuesto = self._iniciar_nodo(state, runtime)
            with tracing_context(enabled=False), presupuesto_llm(presupuesto=presupuesto):
                cambios = funcion_sync(state, **self._opciones_nodo(nombre, contexto))
            return self._cerrar_nodo(state, nombre, inicio, contexto, presupuesto, cambios)

        async def ejecutar_async(state: Estado, runtime: Runtime[Contexto]):
            inicio, contexto, presupuesto = self._iniciar_nodo(state, runtime)
            with tracing_context(enabled=False), presupuesto_llm(presupuesto=presupuesto):
                opciones = self._opciones_nodo(nombre, contexto)
                cambios = await funcion_async(state, **opciones) if funcion_async is not None else funcion_sync(state, **opciones)
            return self._cerrar_nodo(state, nombre, inicio, contexto, presupuesto, cambios)

        return RunnableCallable(ejecutar_sync, ejecutar_async)

    def validacion(self, s):
        tipo = s.get('tipo', 'orientacion')
        if tipo not in ('orientacion', 'reaccion'):
            raise ValueError('Tipo de solicitud no permitido')
        esquema = Solicitud if tipo == 'orientacion' else ReaccionEntrada
        valor = esquema.model_validate(s['entrada']).model_dump()
        return {
            'tipo': tipo,
            'validada': valor,
            'inicio': time.perf_counter(),
            'segundos': self.d.segundos,
            'max_llamadas': self.d.max_llamadas,
            'correcciones': 0,
            'errores': [],
            'bienestar': False,
            'respaldo': False,
        }

    def guardrails(self, s):
        textos = list(textos_entrada(s['validada']))
        if any(necesita_apoyo(t) for t in textos):
            return {'bienestar': True}
        for texto in textos:
            validar_texto(texto)
        return {}

    def enrutamiento(self, s):
        return {}

    def _verificar_entrevistador(self):
        if self.d.entrevistador is None:
            raise ValueError('Falta configurar el Entrevistador')

    def entrevistador(self, s, *, prompt_sistema=None):
        self._verificar_entrevistador()
        r = self.d.entrevistador.reaccionar(**s['validada'], **opciones_prompt(prompt_sistema))
        return {'reaccion': r, 'bienestar': r['alerta_bienestar']}

    async def aentrevistador(self, s, *, prompt_sistema=None):
        self._verificar_entrevistador()
        if hasattr(self.d.entrevistador, 'areaccionar'):
            r = await self.d.entrevistador.areaccionar(**s['validada'], **opciones_prompt(prompt_sistema))
        else:
            r = await asyncio.to_thread(self.d.entrevistador.reaccionar, **s['validada'], **opciones_prompt(prompt_sistema))
        return {'reaccion': r, 'bienestar': r['alerta_bienestar']}

    def analista(self, s, *, prompt_sistema=None):
        perfil = self.d.analista.analizar(s['validada'], **opciones_prompt(prompt_sistema))
        return {'perfil': perfil.model_dump(), 'bienestar': perfil.alerta_bienestar}

    async def aanalista(self, s, *, prompt_sistema=None):
        if hasattr(self.d.analista, 'aanalizar'):
            perfil = await self.d.analista.aanalizar(s['validada'], **opciones_prompt(prompt_sistema))
        else:
            perfil = await asyncio.to_thread(self.d.analista.analizar, s['validada'], **opciones_prompt(prompt_sistema))
        return {'perfil': perfil.model_dump(), 'bienestar': perfil.alerta_bienestar}

    def _validar_carreras(self, encontradas) -> dict:
        carreras = [Carrera.model_validate(c) for c in encontradas]
        verificar_datos(carreras, self.d.repositorio.obtener([c.carrera_id for c in carreras]))
        return {'carreras': [c.model_dump() for c in carreras]}

    def buscador(self, s):
        perfil = Perfil.model_validate(s['perfil'])
        return self._validar_carreras(self.d.buscador.buscar(perfil))

    async def abuscar(self, s):
        perfil = Perfil.model_validate(s['perfil'])
        if hasattr(self.d.buscador, 'abuscar'):
            encontradas = await self.d.buscador.abuscar(perfil)
        else:
            encontradas = await asyncio.to_thread(self.d.buscador.buscar, perfil)
        return self._validar_carreras(encontradas)

    abuscador = abuscar

    def disponible(self, s):
        return time.perf_counter() - s['inicio'] < s['segundos'] and s['llamadas'] < s['max_llamadas']

    @staticmethod
    def _args_explicador(s):
        return (
            Perfil.model_validate(s['perfil']),
            [Carrera.model_validate(c) for c in s['carreras']],
            s['errores'],
        )

    def explicador(self, s, *, prompt_sistema=None):
        if not self.disponible(s):
            return {'errores': ['Presupuesto agotado']}
        try:
            t = self.d.explicador.explicar(*self._args_explicador(s), **opciones_prompt(prompt_sistema))
            return {'textos': t.model_dump(), 'errores': []}
        except (LLMError, ValueError):
            return {'errores': ['Genera una explicación sin afirmaciones no verificables']}

    async def aexplicador(self, s, *, prompt_sistema=None):
        if not self.disponible(s):
            return {'errores': ['Presupuesto agotado']}
        try:
            args = self._args_explicador(s)
            if hasattr(self.d.explicador, 'aexplicar'):
                t = await self.d.explicador.aexplicar(*args, **opciones_prompt(prompt_sistema))
            else:
                t = await asyncio.to_thread(self.d.explicador.explicar, *args, **opciones_prompt(prompt_sistema))
            return {'textos': t.model_dump(), 'errores': []}
        except (LLMError, ValueError):
            return {'errores': ['Genera una explicación sin afirmaciones no verificables']}

    @staticmethod
    def _args_verificador(s):
        return (
            Perfil.model_validate(s['perfil']),
            [Carrera.model_validate(c) for c in s['carreras']],
            Textos.model_validate(s['textos']),
        )

    def verificador(self, s, *, prompt_sistema=None):
        if s['errores']:
            return {'revision': {'aprobado': False}}
        try:
            r = self.d.verificador.verificar(*self._args_verificador(s), **opciones_prompt(prompt_sistema))
            return {'revision': r.model_dump(), 'errores': r.correcciones or r.errores}
        except (LLMError, ValueError):
            return {'revision': {'aprobado': False}, 'errores': ['No se pudo verificar el texto']}

    async def averificador(self, s, *, prompt_sistema=None):
        if s['errores']:
            return {'revision': {'aprobado': False}}
        try:
            args = self._args_verificador(s)
            if hasattr(self.d.verificador, 'averificar'):
                r = await self.d.verificador.averificar(*args, **opciones_prompt(prompt_sistema))
            else:
                r = await asyncio.to_thread(self.d.verificador.verificar, *args, **opciones_prompt(prompt_sistema))
            return {'revision': r.model_dump(), 'errores': r.correcciones or r.errores}
        except (LLMError, ValueError):
            return {'revision': {'aprobado': False}, 'errores': ['No se pudo verificar el texto']}

    def correccion(self, s):
        return {'correcciones': s['correcciones'] + 1}

    def respaldo(self, s):
        perfil = Perfil.model_validate(s['perfil'])
        carreras = [Carrera.model_validate(c) for c in s['carreras']]
        t = Explicador.respaldo(perfil, carreras)
        revision = Verificador().verificar(perfil, carreras, t)
        if not revision.aprobado:
            raise ErrorOrientacion('No se pudo verificar una respuesta segura')
        return {'textos': t.model_dump(), 'revision': revision.model_dump(), 'respaldo': True}

    def apoyo(self, s):
        return {
            'resultado': {
                'estado': 'apoyo',
                'mensaje': APOYO,
                'verificado': False,
                'llamadas': s['llamadas'],
            }
        }

    def resultado(self, s):
        if s['tipo'] == 'reaccion':
            return {'resultado': s['reaccion']}
        carreras = [Carrera.model_validate(c) for c in s['carreras']]
        verificar_datos(carreras, self.d.repositorio.obtener([c.carrera_id for c in carreras]))
        return {
            'resultado': {
                'estado': 'completado',
                'perfil': s['perfil'],
                'caminos': s['carreras'],
                'textos': s['textos'],
                'verificado': s['revision']['aprobado'],
                'respaldo': s['respaldo'],
                'correcciones': s['correcciones'],
                'llamadas': s['llamadas'],
                'latencia_componentes': s['latencias'],
                'latencia_total': time.perf_counter() - s['inicio'],
            }
        }
