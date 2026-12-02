"""Arranque integrado con fuentes locales externas al checkout y fixtures independientes."""
from __future__ import annotations

import os
from pathlib import Path

from app.agentes.analista import Analista
from app.agentes.buscador import Buscador
from app.agentes.entrevistador import Entrevistador
from app.agentes.explicador import Explicador
from app.agentes.verificador import Verificador
from app.chat_interactivo import crear_catalogo_laboratorio, crear_catalogo_evaluacion_sintetico, ALIAS_EVALUACION_SINTETICA
from app.dialogo import BancoPreguntas
from app.integracion import InterpreteLocal, crear_orientacion_externa_sintetica, crear_orientacion_local
from app.main import RUTA_BANCO_DEMO, RUTA_BANCO_POR_DEFECTO, _cargar_perfiles, crear_app
from app.orquestador import Orquestador
from app.proveedores import combinar_entorno_externo_seguro, configurar_groq_openrouter_sintetico
from app.vocabulario import Vocabulario


def crear_api():
    """Fábrica Uvicorn; reutiliza el grafo, los agentes y los handlers existentes.

    TURUMBO_DATOS_DIR permite leer CSV autorizados sin copiarlos a un worktree.
    TURUMBO_ENV_FILE permite utilizar el .env local sin duplicar credenciales.
    TURUMBO_CATALOGO_SINTETICO=true ofrece una demo determinista sin claves/CSV.
    La nube siempre usa banco y catálogo sintéticos independientes.
    """
    os.environ['LANGSMITH_TRACING'] = 'false'
    os.environ['LANGCHAIN_TRACING_V2'] = 'false'
    modo = os.getenv('TURUMBO_MODO_IA', 'determinista').strip().lower()
    sintetico = modo == 'externo_sintetico' or os.getenv('TURUMBO_CATALOGO_SINTETICO', 'false').lower() == 'true'
    predeterminado = (Path(__file__).resolve().parents[1] / 'fixtures/banco-evaluacion-sintetico.json') if sintetico else RUTA_BANCO_POR_DEFECTO
    banco = BancoPreguntas.cargar(Path(os.getenv('TURUMBO_BANCO_PREGUNTAS') or predeterminado))
    if sintetico:
        if not banco.demostracion:
            raise ValueError('El catálogo sintético requiere el banco independiente de demostración')
        catalogo = crear_catalogo_evaluacion_sintetico()
        etiquetas = {t.strip() for d in catalogo.snapshot().values()
                     for t in str(d.get('intereses_afines', '')).split(';') if t.strip()}
        etiquetas.update(t for p in banco.todas_las_preguntas() for o in p.alternativas for t in o.etiquetas)
        vocab = Vocabulario(etiquetas, alias_aprobados={k: [x for x in v if x in etiquetas] for k, v in ALIAS_EVALUACION_SINTETICA.items() if any(x in etiquetas for x in v)})
        if modo == 'externo_sintetico':
            ruta_env = Path(os.getenv('TURUMBO_ENV_FILE') or Path(__file__).resolve().parents[1] / '.env')
            valores = combinar_entorno_externo_seguro(ruta_env)
            for agente in ('ENTREVISTADOR', 'ANALISTA', 'EXPLICADOR', 'VERIFICADOR'):
                valores[f'LLM_{agente}_PROVIDER'] = 'groq'
                valores[f'LLM_{agente}_MODEL'] = 'openai/gpt-oss-120b' if agente in ('ENTREVISTADOR', 'EXPLICADOR') else 'openai/gpt-oss-20b'
                valores[f'LLM_{agente}_FALLBACK_PROVIDER'] = ''
            valores['LLM_PROVIDER'] = 'groq'
            valores['LLM_MODEL'] = 'openai/gpt-oss-120b'
            valores['LLM_FALLBACK_PROVIDER'] = 'openrouter' if valores.get('OPENROUTER_API_KEY') else ''
            valores['LLM_FALLBACK_MODEL'] = 'baidu/ernie-5.5-flash-preview:free'
            valores['OPENROUTER_MODEL'] = valores['LLM_FALLBACK_MODEL']
            valores['LLM_MODEL_CAPABILITIES'] = '{"openai/gpt-oss-120b":{"reasoning_effort":"low"},"openai/gpt-oss-20b":{"reasoning_effort":"low"}}'
            valores = configurar_groq_openrouter_sintetico(valores, autorizar=True)
            flujo = crear_orientacion_externa_sintetica(
                catalogo, vocabulario=vocab, opciones=banco.mapa_opciones(), env=valores,
                global_timeout_seconds=float(valores.get('LLM_GLOBAL_TIMEOUT_SECONDS', '30')),
                max_llamadas=int(valores.get('LLM_GLOBAL_MAX_CALLS', '6')),
            )
        elif modo == 'determinista':
            entrevistador = Entrevistador(InterpreteLocal(), vocab.intereses, vocabulario=vocab)
            flujo = Orquestador(
                Analista(vocab, entrevistador, opciones=banco.mapa_opciones()), Buscador(catalogo),
                Explicador(), Verificador(), repositorio=catalogo, entrevistador=entrevistador,
            )
        else:
            raise ValueError('La demo independiente admite determinista o externo_sintetico')
        return crear_app(flujo, perfiles={}, banco=banco, modo_ia=modo)
    datos = Path(os.getenv('TURUMBO_DATOS_DIR') or Path(__file__).resolve().parents[2] / 'data')
    flujo = crear_orientacion_local(
        ruta=datos / 'manantial-carreras.csv', opciones=banco.mapa_opciones(), modo_ia=modo,
        modelo_local=os.getenv('TURUMBO_OLLAMA_MODELO') or None,
    )
    return crear_app(flujo, perfiles=_cargar_perfiles(datos / 'manantial-perfiles.csv'), banco=banco, modo_ia=modo)
