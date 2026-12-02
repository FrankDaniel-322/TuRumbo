# Benchmarks sintéticos de Groq y OpenRouter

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

Las plantillas `backend/benchmarks/groq.env.example` y
`backend/benchmarks/openrouter.env.example` contienen claves vacías y autorización
externa desactivada. Copia una a `.local/groq.env` o `.local/openrouter.env` si ese
archivo todavía no existe; conserva cualquier configuración privada anterior.
Edita el archivo con tu editor local, sin mostrarlo en terminal ni compartirlo.

Configura allí:

- `LLM_API_KEY`: credencial privada del proveedor correspondiente.
- `LLM_MODEL`: identificador exacto aprobado por el equipo; reemplaza también
  `MODELO_VALIDADO_POR_EL_EQUIPO` en la lista `LLM_APPROVED_MODELS`.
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
.\.venv\Scripts\python.exe -m app.benchmark_proveedores --config .local/groq.env --real-autorizado --repeticiones 1
# En otra terminal nueva, para el otro proveedor:
.\.venv\Scripts\python.exe -m app.benchmark_proveedores --config .local/openrouter.env --real-autorizado --repeticiones 1
```

Usa terminales nuevas sin variables `LLM_*` heredadas al cambiar de proveedor:
las variables ya definidas tienen prioridad sobre el archivo (`override=False`).
No imprimas el entorno para comprobarlo. Sin `--real-autorizado`, indicar
`--config` se rechaza **antes** de abrir el archivo. No se carga automáticamente
`backend/.env`. La autorización CLI no reemplaza la lista de modelos ni el flag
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
