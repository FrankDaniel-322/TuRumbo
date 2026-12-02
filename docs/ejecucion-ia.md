# Componente de orientación de IA

Implementación modular del módulo de inteligencia artificial para Python 3.11. El flujo utiliza **LangGraph** (`StateGraph` sin checkpoints ni persistencia de conversaciones) detrás de la fachada compatible `Orquestador`. Se puede ejecutar localmente con un catálogo y un `Buscador` ficticios independientes (`BuscadorSimulado`). La API de producción, el `Buscador` real y el frontend corresponden a otras áreas y aún no están integrados.

## Ejecución reproducible desde la raíz

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-lock.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest backend/tests -v
$env:PYTHONPATH='backend'
.\.venv\Scripts\python.exe -m app.demo
.\.venv\Scripts\python.exe -m app.demo --repeticiones 10
```

El archivo `backend/requirements-lock.txt` registra el entorno completo validado en Windows con Python 3.11.9, incluyendo `langgraph`, `langgraph-cli`, `locust` y `pytest`. Para actualizar dependencias, modifica `backend/requirements.txt` o `backend/requirements-dev.txt`, valida la suite y regenera el lock.

Las pruebas y la demo no necesitan los CSV originales. El puntaje de `BuscadorSimulado` es ficticio; nunca representa una probabilidad de éxito.

## Arquitectura implementada en LangGraph

Todo el flujo (`orientar`, `aorientar`, `reaccionar` y `areaccionar`) se ejecuta sobre un único `StateGraph` compilado con `checkpointer=False` y `tracing_context(enabled=False)` (`backend/app/workflows/grafo.py` y `nodos.py`):

- Los nodos con E/S de modelos o dependencias externas soportan ejecución síncrona y asíncrona real mediante `RunnableCallable` (`invoke` y `ainvoke` sin bloquear el event loop con `AsyncOpenAI` y `asyncio.to_thread` para buscadores síncronos inyectados).
- El estado (`Estado` en `backend/app/workflows/estado.py`) es efímero por petición; no almacena historial ni perfiles entre ejecuciones.

Diagrama generado directamente desde `crear_demo().grafo.get_graph().draw_mermaid()`:

```mermaid
---
config:
  flowchart:
    curve: linear
---
graph TD;
	__start__([<p>__start__</p>]):::first
	validacion(validacion)
	guardrails(guardrails)
	enrutamiento(enrutamiento)
	entrevistador(entrevistador)
	analista(analista)
	buscador(buscador)
	explicador(explicador)
	verificador(verificador)
	correccion(correccion)
	respaldo(respaldo)
	resultado(resultado)
	apoyo(apoyo)
	__end__([<p>__end__</p>]):::last
	__start__ --> validacion;
	analista -.-> apoyo;
	analista -.-> buscador;
	buscador --> explicador;
	correccion --> explicador;
	enrutamiento -.-> analista;
	enrutamiento -.-> entrevistador;
	entrevistador -.-> apoyo;
	entrevistador -.-> resultado;
	explicador --> verificador;
	guardrails -.-> apoyo;
	guardrails -.-> enrutamiento;
	respaldo --> resultado;
	validacion --> guardrails;
	verificador -.-> correccion;
	verificador -.-> respaldo;
	verificador -.-> resultado;
	apoyo --> __end__;
	resultado --> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc
```

## LangSmith Studio (visualización local con datos sintéticos)

Para editar individualmente los prompts desde el engranaje de cada nodo,
consulta [prompts configurables en Studio](prompts-studio.md). Las ediciones
experimentales se aplican por contexto y no modifican los `.txt` de producción.

El archivo `langgraph.json` en la raíz expone tres grafos ficticios definidos en `backend/app/studio.py` (`orientacion_demo`, `correccion_demo`, `respaldo_demo`) con `LANGSMITH_TRACING=false`, `LANGCHAIN_TRACING_V2=false` y `disable_persistence: true`. Esta configuración pertenece únicamente al servidor local de demostración y no debe confundirse con la configuración de producción.

1. **Iniciar el servidor local:**
   ```powershell
   .\.venv\Scripts\langgraph.exe dev --no-browser --port 2024
   ```
   Endpoints locales verificables sin credenciales externas: `GET http://127.0.0.1:2024/ok`, `GET http://127.0.0.1:2024/info` y `POST http://127.0.0.1:2024/assistants/search`.
2. **Abrir Studio:** ingresar en el navegador a `https://smith.langchain.com/studio/?baseUrl=http://127.0.0.1:2024` *(requiere iniciar sesión con una cuenta de LangSmith en el navegador; las trazas permanecen deshabilitadas por `LANGSMITH_TRACING=false`)*.
3. **Cargar el grafo:** seleccionar `orientacion_demo`, `correccion_demo` o `respaldo_demo` en el selector de asistentes de Studio.
4. **Ejecutar una orientación normal (`orientacion_demo`):**
   ```powershell
   Invoke-RestMethod -Method Post -Uri http://127.0.0.1:2024/runs/wait -ContentType "application/json" -Body '{"assistant_id":"orientacion_demo","input":{"entrada":{"intereses":["crear prototipos"]},"tipo":"orientacion"}}'
   ```
5. **Observar una corrección (`correccion_demo`):** cambiar `"assistant_id"` a `"correccion_demo"` para observar un rechazo inicial de `verificador` → nodo `correccion` → aprobación en segunda pasada.
6. **Observar el respaldo (`respaldo_demo`):** cambiar `"assistant_id"` a `"respaldo_demo"` para observar 2 correcciones seguidas del nodo `respaldo` determinista.
7. **Exportar diagrama Mermaid desde el grafo real:**
   ```powershell
   $env:PYTHONPATH='backend'
   .\.venv\Scripts\python.exe -c "from app.studio import crear_demo; print(crear_demo().grafo.get_graph().draw_mermaid())"
   ```

## LLM, límites y concurrencia

- `LLMConfig.from_env()` carga `backend/.env` sin sobrescribir variables ya definidas en el entorno. Soporta `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL` (con prioridad sobre `OPENAI_*`), `LLM_TIMEOUT_SECONDS` (20 s), `LLM_MAX_ATTEMPTS` (1 a 3), `LLM_MAX_OUTPUT_TOKENS` (600 por defecto) y `LLM_SUPPORTS_JSON_MODE` (`true` por defecto).
- `LLMClient` expone `chat_json` (síncrono) y `achat_json` (`AsyncOpenAI` reutilizable, con semáforo de concurrencia por bucle `asyncio` y respeto de `Retry-After` en HTTP 429).
- El SDK tiene `max_retries=0`. Se reintentan fallos de red, timeout, HTTP 408, 429 y 5xx; errores 4xx permanentes (400, 401, 403, 404, 422) se propagan de inmediato sin cambiar a otro proveedor.
- El grafo fija un presupuesto compartido de 30 s (`LLM_GLOBAL_TIMEOUT_SECONDS`) y 6 llamadas (`LLM_GLOBAL_MAX_CALLS`), con semáforo de admisión (`concurrencia=16`) en `Orquestador.aorientar` y `areaccionar`, más cancelación cooperativa mediante `Contexto`.

## Protección y límites de validación

- **Pre-filtros locales (`app/seguridad.py`):** detectan señales de riesgo emocional, correos, números telefónicos (incluidos formatos `+51`), identificadores de 8–12 dígitos, handles (`@usuario`) y patrones de inyección de instrucciones en español e inglés antes de contactar a un modelo.
- **Verificación de salida (`app/agentes/verificador.py`):** bloquea cambios de `carrera_id`, dígitos (`\d`), cifras escritas en palabras asociadas a montos o duración (`cinco mil soles`, `cinco años`), afirmaciones de afinidad sin evidencia, diagnósticos, promesas garantizadas y sesgos de género o socioeconómicos.
- **Limitación expresa:** estas reglas deterministas y una revisión LLM opcional reducen errores, pero **no garantizan** detectar toda paráfrasis, dato personal o riesgo emocional. El sistema orienta y no sustituye evaluación vocacional ni atención profesional.

## Pruebas de carga locales (datos y proveedor simulados)

El módulo `backend/loadtest/` permite medir rendimiento local sin consumir créditos reales:

```powershell
# Procesamiento local sin demora de red LLM (0 ms)
.\.venv\Scripts\python.exe backend/loadtest/ejecutar.py --demora-ms 0 --usuarios 10 50 100 400 --duracion 10s

# Inferencia simulada con demora controlada de 150 ms por llamada LLM
.\.venv\Scripts\python.exe backend/loadtest/ejecutar.py --demora-ms 150 --usuarios 10 50 100 400 --duracion 10s
```

Estas pruebas evalúan el servidor ASGI, LangGraph y las colas de admisión locales; **no** demuestran capacidad ante cuotas RPM/TPM o latencia variable de proveedores externos reales.

## Prueba opcional contra proveedor autorizado

La demo siempre utiliza `BuscadorSimulado`, incluso al conectarse a un LLM externo. Para probar **solo con datos sintéticos independientes**, configura `backend/.env` localmente (sin subirlo a Git) con `LLM_EXTERNAL_APPROVED=true`, `LLM_OPERATION_MODE=pruebas_sinteticas`, proveedor y modelo permitidos, y ejecuta:

```powershell
$env:PYTHONPATH='backend'
.\.venv\Scripts\python.exe -m app.demo --repeticiones 10 --proveedor-real-autorizado
```

No uses este parámetro sin aprobación previa ni envíes los CSV originales o datos reales de estudiantes. Consulta [evaluación de proveedores](proveedores-ia.md) e [integración con el Buscador](integracion-buscador.md).
