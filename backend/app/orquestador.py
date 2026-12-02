"""Fachada compatible: toda ejecución usa el mismo grafo LangGraph."""
import asyncio
import math
import os
from langsmith import tracing_context
from app.conocimiento import CatalogoEnMemoria
from app.workflows.estado import Contexto
from app.workflows.grafo import crear_grafo
from app.workflows.nodos import ErrorOrientacion


class Orquestador:
    def __init__(
        self,
        analista,
        buscador,
        explicador,
        verificador,
        catalogo=None,
        *,
        segundos=None,
        max_llamadas=None,
        entrevistador=None,
        repositorio=None,
        concurrencia=16,
        permitir_prompts_experimentales=False,
    ):
        segundos = float(os.environ.get('LLM_GLOBAL_TIMEOUT_SECONDS', '30')) if segundos is None else segundos
        max_llamadas = int(os.environ.get('LLM_GLOBAL_MAX_CALLS', '6')) if max_llamadas is None else max_llamadas
        if not math.isfinite(segundos) or segundos <= 0 or max_llamadas < 0 or concurrencia < 1:
            raise ValueError('Presupuesto o concurrencia inválidos')
        self.analista, self.buscador = analista, buscador
        self.explicador, self.verificador = explicador, verificador
        self.entrevistador = entrevistador or getattr(analista, 'entrevistador', None)
        self.segundos, self.max_llamadas = segundos, max_llamadas
        self.permitir_prompts_experimentales = permitir_prompts_experimentales
        self.repositorio = repositorio or CatalogoEnMemoria(catalogo or {})
        self._admision = asyncio.Semaphore(concurrencia)
        self.grafo = crear_grafo(self)

    @property
    def catalogo(self):
        if not isinstance(self.repositorio, CatalogoEnMemoria):
            raise AttributeError("Usa repositorio.obtener(ids) para fuentes externas")
        return self.repositorio.snapshot()

    @catalogo.setter
    def catalogo(self, valor):
        self.repositorio = CatalogoEnMemoria(valor)

    def _invocar(self, payload: dict) -> dict:
        with tracing_context(enabled=False):
            return self.grafo.invoke(payload, config={'recursion_limit': 32})['resultado']

    async def _ainvocar(self, payload: dict) -> dict:
        contexto = Contexto()
        try:
            with tracing_context(enabled=False):
                async with asyncio.timeout(self.segundos + 0.1):
                    async with self._admision:
                        estado = await self.grafo.ainvoke(
                            payload, config={'recursion_limit': 32}, context=contexto
                        )
                        return estado['resultado']
        except TimeoutError as exc:
            contexto.cancelacion.set()
            raise ErrorOrientacion('Tiempo global agotado') from exc
        except asyncio.CancelledError:
            contexto.cancelacion.set()
            raise

    def orientar(self, entrada):
        return self._invocar({'entrada': entrada, 'tipo': 'orientacion'})

    def reaccionar(self, pregunta_id, texto_libre):
        return self._invocar({'entrada': {'pregunta_id': pregunta_id, 'texto_libre': texto_libre}, 'tipo': 'reaccion'})

    async def aorientar(self, entrada):
        return await self._ainvocar({'entrada': entrada, 'tipo': 'orientacion'})

    async def areaccionar(self, pregunta_id, texto_libre):
        return await self._ainvocar(
            {'entrada': {'pregunta_id': pregunta_id, 'texto_libre': texto_libre}, 'tipo': 'reaccion'}
        )
