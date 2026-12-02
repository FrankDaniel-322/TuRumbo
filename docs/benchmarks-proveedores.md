# Benchmarks sintéticos de Groq y OpenRouter

Para comparar calidad por Entrevistador, Analista, Explicador, Verificador y
aclaraciones, usar [calidad-por-agente.md](calidad-por-agente.md). Esta prueba de
conectividad no sustituye esa evaluación ni selecciona un modelo por calidad humana.

El ejecutable `app.benchmark_proveedores` utiliza únicamente la fixture independiente
de `app.demo`. No acepta entradas, rutas de catálogos ni perfiles por argumento.
No importa el cargador de CSV. La integración con estudiantes conserva su fábrica
local y no habilita proveedores externos.

## Comprobación sin credenciales

Desde la raíz del repositorio, en PowerShell:

```powershell
$env:PYTHONPATH = 'backend'
.\.venv\Scripts\python.exe -m app.benchmark_proveedores --repeticiones 3
```

Este modo no carga archivos de entorno ni crea clientes reales. Debe devolver
`modo: simulado`, tres generaciones aprobadas y seis llamadas **simuladas**.
La latencia simulada solo comprueba el ejecutable; no mide un proveedor real.

## Preparar una ejecución real futura

Centraliza todas las credenciales en `backend/.env`, a partir de
`backend/.env.example`, conservando cualquier configuración privada anterior.
Las plantillas `backend/benchmarks/groq.env.example` y
`backend/benchmarks/openrouter.env.example` son referencias de parámetros sin claves:
no crear copias de credenciales en `.local/` ni en otros archivos.
Edita únicamente el archivo local con tu editor, sin mostrarlo en terminal.

Configura allí:

- `GROQ_API_KEY` y `OPENROUTER_API_KEY`: cada credencial privada en su variable.
- `LLM_PROVIDER`: `groq` inicialmente; `openrouter` para evaluar la alternativa
  por separado. La herramienta de benchmark desactiva fallback para medir cada destino.
- `GROQ_MODEL` y `OPENROUTER_MODEL`: identificadores exactos aprobados por el
  equipo. Inclúyelos en `LLM_APPROVED_MODELS`, mapa de proveedor a lista de modelos.
  Deja `LLM_MODEL` y `LLM_API_KEY` genéricos sin definir para no cruzar destinos.
- `LLM_SUPPORTS_JSON_MODE`: `true` únicamente si el modelo admite `json_object`;
  usa `false` en caso contrario. La validación JSON y las defensas locales continúan.
- `LLM_EXTERNAL_APPROVED=true`: solo después de autorizar el consumo de esa API
  para estas fixtures sintéticas y revisar la cuota/presupuesto correspondiente.

Mantén `LLM_OPERATION_MODE=pruebas_sinteticas`,
`LLM_STUDENT_PRODUCTION_APPROVED=false`, `LLM_STUDENT_ELIGIBLE_PROVIDERS=[]`,
`LLM_FALLBACK_PROVIDER=` y ambas variables de tracing en `false`.
La herramienta impone además esos límites de estudiantes/fallback y desactiva
tracing al ejecutar. No habilites depuración del SDK ni registros de HTTP.

Para ejecutar **cuando las credenciales y la autorización estén configuradas**:

```powershell
$env:PYTHONPATH = 'backend'
.\.venv\Scripts\python.exe -m app.benchmark_proveedores --config backend/.env --real-autorizado --repeticiones 1
```

Para la otra medición, el responsable cambia solo `LLM_PROVIDER` a `openrouter`
en el mismo archivo y usa una terminal nueva. No dupliques el benchmark que ya
esté ejecutando otro integrante ni sus consumos de cuota. OpenAI no se ejecuta
desde esta herramienta; su consumo exige autorización explícita separada.

Usa terminales nuevas sin variables `LLM_*` heredadas al cambiar de proveedor:
las variables ya definidas tienen prioridad sobre el archivo (`override=False`).
No imprimas el entorno para comprobarlo. Sin `--real-autorizado`, indicar
`--config` se rechaza **antes** de abrir el archivo. No se carga automáticamente
`backend/.env` si no lo indicas con `--config`. La autorización CLI no reemplaza la lista de modelos ni el flag
de aprobación de la configuración.

## Interpretar la salida

Solo se imprimen el modo, repeticiones, generaciones aprobadas sin respaldo,
respaldos, errores controlados, P50/P95 y métricas numéricas del cliente
(llamadas, reintentos, errores, tokens y tiempo). Un respaldo verificado no cuenta
como generación aprobada del modelo. Los mensajes del SDK, prompts, respuestas,
claves y cabeceras no se imprimen. Un error de configuración termina con código
uno y un mensaje genérico. Las repeticiones están limitadas a diez; comienza con
una. No hay medición de tiempo al primer token ni cálculo de costo monetario.

La ejecución real no forma parte de esta validación: se han probado transportes
simulados. No añadas los CSV, sus derivados, estudiantes ni salidas reales a esta
fixture o a Studio. Los ocho ejemplos del contrato también son independientes.

Los endpoints se contrastaron con las guías oficiales de
[compatibilidad de Groq](https://console.groq.com/docs/openai) y
[OpenRouter](https://openrouter.ai/docs/quickstart). Esto comprueba la configuración
del protocolo; la disponibilidad y las condiciones de un modelo concreto deben
revisarse antes de autorizarlo.

---

## Verificación en vivo con Groq (`externo_sintetico`, exclusivamente con fixtures sintéticas)

### Disponibilidad, cuota y compatibilidad medidas (`https://api.groq.com/openai/v1`)
- **`openai/gpt-oss-120b`:** activo (`ctx=131072`), cuota gratuita `1,000` RPD y `8,000` TPM. Requiere `max_tokens >= 600` porque consume tokens de razonamiento (`~42–51` *reasoning tokens* por respuesta breve) y soporta `json_object` y `json_schema` estricto (`435.0–517.6 ms` en prueba mínima; `1.55–2.52 s` en conversación real).
- **`openai/gpt-oss-20b`:** activo (`ctx=131072`), cuota gratuita `1,000` RPD y `8,000` TPM. Consume tokens de razonamiento (`~44` en prueba mínima) y soporta `json_schema` estricto (`332.9 ms`).
- **`qwen/qwen3.8-27b`:** activo (`ctx=131072`), cuota gratuita `1,000` RPD y `8,000` TPM. Sin sobrecarga de tokens de razonamiento (`321.8–342.8 ms` en prueba mínima) y soporta `json_object` y `json_schema` estricto.

### Configuración por agente y recorrido HTTP real (`banco-demo.json` + catálogo sintético)
- **Entrevistador:** `openai/gpt-oss-120b`
- **Analista:** `openai/gpt-oss-120b`
- **Explicador:** `qwen/qwen3.8-27b`
- **Verificador:** `qwen/qwen3.8-27b` + validación estructural local
- **Buscador:** determinista sobre catálogo sintético (sin Manantial CSV ni perfiles reales)

Mediciones reales sobre Uvicorn (`TURUMBO_MODO_IA=externo_sintetico`, `LLM_EXTERNAL_APPROVED=true`, `LANGSMITH_TRACING=false`):
- `POST /api/reaccion`: HTTP `200`, `1545.8 ms`, `X-TuRumbo-IA-Origen: llm` (`etiquetas: ['crear prototipos']`).
- `POST /api/conversaciones/{id}/respuestas` (`e1` duda `"a que te refieres con ensayo?"`): HTTP `200`, `2226.5 ms`, `X-TuRumbo-IA-Origen: llm`, conserva `e1` y aclara la duda.
- `POST /api/conversaciones/{id}/respuestas` (`e1` texto libre): HTTP `200`, `2523.2 ms`, `X-TuRumbo-IA-Origen: llm`, avanza a `e2`.
- `POST /api/conversaciones/{id}/orientar`: HTTP `200`, `3655.9 ms`, `X-TuRumbo-IA-Origen: llm`, 3 caminos verificados y ciclo de aclaración (`200`).
- `POST /api/orientar` directo con texto libre (`Analista` 120B + `Explicador`/`Verificador` Qwen3.8): HTTP `200`, `4053.8 ms`, `X-TuRumbo-IA-Origen: llm`, respetando abstención en alternativa exploratoria.
- `/api/demo/P01` permanece bloqueado (`HTTP 503`, `demo_disponible: false`) y el banco definitivo (`demostracion: false`) rechaza arrancar en `externo_sintetico`.

> **Nota de cuota gratuita (`8,000 TPM`):** un turno completo de `Explicador` (`~2,336` tokens) + `Verificador` (`~2,950` tokens) consume ~`5,286` tokens; en ráfagas continuas conviene espaciar turnos complejos unos segundos o conservar `Verificador` estructural local para evitar HTTP `429`.

### Comando PowerShell reproducible para levantar FastAPI con Groq (solo fixtures sintéticas)

```powershell
$env:PYTHONPATH='backend'
$env:LANGSMITH_TRACING='false'
$env:LANGCHAIN_TRACING_V2='false'
$env:TURUMBO_MODO_IA='externo_sintetico'
$env:LLM_EXTERNAL_APPROVED='true'
$env:LLM_OPERATION_MODE='pruebas_sinteticas'
$env:LLM_STUDENT_PRODUCTION_APPROVED='false'
$env:LLM_PROVIDER='groq'
$env:GROQ_MODEL='openai/gpt-oss-120b'
$env:LLM_ENTREVISTADOR_MODEL='openai/gpt-oss-120b'
$env:LLM_ANALISTA_MODEL='openai/gpt-oss-120b'
$env:LLM_EXPLICADOR_MODEL='qwen/qwen3.8-27b'
$env:LLM_VERIFICADOR_MODEL='qwen/qwen3.8-27b'
$env:LLM_APPROVED_MODELS='{"groq":["openai/gpt-oss-120b","openai/gpt-oss-20b","qwen/qwen3.8-27b"]}'
$env:LLM_MAX_OUTPUT_TOKENS='900'
$env:LLM_GLOBAL_MAX_CALLS='6'
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --port 8000
```
