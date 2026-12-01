"""Servidor local de carga ficticia. No es la API de producción del Rol A."""
import asyncio
import os
from types import SimpleNamespace
from fastapi import FastAPI, HTTPException
from app.agentes.entrevistador import Entrevistador
from app.demo import construir_demo
from app.llm import LLMClient, LLMConfig
from app.orquestador import ErrorOrientacion
from app.studio import TransporteEscenario

DEMORA_MS = max(0.0, float(os.environ.get('LOADTEST_LLM_DELAY_MS', '0')))


class TransporteAsyncCarga:
    def __init__(self, demora_ms: float):
        self._base = TransporteEscenario('aprobacion')
        self._demora = demora_ms / 1000.0
        self.chat = SimpleNamespace(completions=self)

    async def create(self, **kwargs):
        if self._demora > 0:
            await asyncio.sleep(self._demora)
        return self._base.create(**kwargs)


app = FastAPI(title='Carga simulada de TuRumbo')
if DEMORA_MS > 0:
    _async_t = TransporteAsyncCarga(DEMORA_MS)
    _llm = LLMClient(LLMConfig('simulado-async', 'sin-clave-real'), transport=_async_t._base, async_transport=_async_t)
    flujo, _ = construir_demo(_llm)
    flujo.entrevistador = Entrevistador(_llm, {'crear prototipos'})
else:
    from app.studio import crear_demo
    flujo = crear_demo()


@app.get('/health')
def health():
    return {
        'modo': 'inferencia_simulada_con_demora' if DEMORA_MS > 0 else 'procesamiento_local_sin_demora',
        'demora_ms': DEMORA_MS,
    }


@app.post('/demo/reaccion')
async def reaccionar():
    try:
        return await flujo.areaccionar('e1', 'Me interesa crear prototipos')
    except ErrorOrientacion:
        raise HTTPException(503, 'Tiempo de ejecución agotado') from None


@app.post('/demo/orientar')
async def orientar():
    # Entrada fijada e independiente: no recibe perfiles ni texto del cliente.
    try:
        return await flujo.aorientar({'intereses': ['crear prototipos']})
    except ErrorOrientacion:
        raise HTTPException(503, 'Tiempo de ejecución agotado') from None
