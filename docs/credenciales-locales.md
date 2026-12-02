# Credenciales locales y entrega de la integración

El único almacén de claves del proyecto debe ser `backend/.env`, ignorado por Git.
`backend/.env.example` se publica con claves vacías y sin aprobaciones externas.
No poner credenciales en `backend.py`, otros módulos, JSON, documentación, tests,
logs ni archivos de configuración de Studio. Los ejemplos de benchmark separados
son plantillas públicas vacías; no crear copias de claves en otros archivos.

## Variables admitidas y separación de proveedores

| Proveedor | Credencial local | Modelo local |
| --- | --- | --- |
| Groq, candidato inicial | `GROQ_API_KEY` | `GROQ_MODEL` |
| OpenRouter, alternativa configurable | `OPENROUTER_API_KEY` | `OPENROUTER_MODEL` |
| OpenAI, disponible sin consumo automático | `OPENAI_API_KEY` | `OPENAI_MODEL` |
| LangSmith | `LANGSMITH_API_KEY` | No aplica; tracing permanece `false`. |

`LLM_PROVIDER=groq` selecciona el candidato inicial. Se conservan los overrides
explícitos `LLM_MODEL` y `LLM_API_KEY`; sin ellos, cada destino usa su propia
variable. No se usa la clave de OpenAI como respaldo implícito de Groq/OpenRouter.
Para evitar errores, se recomienda dejar los overrides genéricos sin definir
cuando hay claves de varios proveedores.

La alternativa se mantiene deshabilitada (`LLM_FALLBACK_PROVIDER=`). Para una
prueba sintética expresamente autorizada se puede seleccionar `openrouter`, con
`OPENROUTER_MODEL` o `LLM_FALLBACK_MODEL` y su modelo en `LLM_APPROVED_MODELS`.
Ambos destinos se validan antes de crear transportes. No hay cambio de proveedor
ante errores permanentes ni ampliación del presupuesto global por usar alternativa.

El equipo que ejecuta benchmarks seleccionará modelos exactos, capacidades JSON,
cuotas y listas aprobadas. La presencia de una clave no prueba su validez remota
ni habilita inferencia. `LLM_EXTERNAL_APPROVED=false` y
`LLM_OPERATION_MODE=simulacion` son los predeterminados. No habilitar producción
para menores; mantener `LLM_STUDENT_PRODUCTION_APPROVED=false` y proveedores
elegibles `[]`. No ejecutar OpenAI facturable sin autorización explícita.

## Comprobación sin red ni impresión de valores

Desde la raíz del proyecto:

```powershell
$env:PYTHONPATH='backend'
.\.venv\Scripts\python.exe -m app.verificar_configuracion
.\.venv\Scripts\python.exe backend/scripts/auditar_secretos.py
git check-ignore backend/.env
git ls-files --error-unmatch backend/.env
```

La primera orden muestra solo presencia, estados de aprobación/modelo, trazas y
protección de estudiantes. No crea SDK, no valida credenciales con la API, no
exporta claves al entorno y reporta cero inferencias. Una configuración bloqueada
o incompleta se indica con `configuracion_externa_validada_sin_red=false`.
La última orden debe fallar porque el archivo real no está versionado.

El auditor verifica archivos locales (incluidos logs), índice completo y objetos
alcanzables por las referencias locales/remotas conocidas, además de configuración
y reflogs de Git. Para incluir novedades remotas, ejecutar antes `git fetch origin`.
Detecta formatos conocidos y copias exactas de credenciales de `.env`; solo informa
rutas/objetos y `[REDACTADO]`. Rechaza privados y CSV versionados o en el historial.
Termina con código cero únicamente si la revisión es satisfactoria. Es una
comprobación heurística: no analiza objetos Git inalcanzables, contenido cifrado o
comprimido ni dependencias de `.venv`/`node_modules`; no certifica ausencia universal
de secretos desconocidos. No imprime fragmentos de línea ni excepciones internas.

Si aparece una credencial en el índice o historial, detener la publicación,
revocarla/rotarla con su proveedor y comunicar el archivo y commit **sin su valor**.
Eliminar una línea del árbol no elimina su exposición histórica. No reescribir
el historial sin acuerdo del equipo. Repetir auditoría después de staging y commits.

## Ejecución del equipo

```powershell
$env:PYTHONPATH='backend'
$env:LANGSMITH_TRACING='false'
$env:LANGCHAIN_TRACING_V2='false'
.\.venv\Scripts\python.exe -m pytest backend/tests -q
.\.venv\Scripts\python.exe -m app.probar_integracion
.\.venv\Scripts\langgraph.exe dev --no-browser --port 2026
```

`app.probar_integracion` necesita los CSV originales locales autorizados en
`data/`; solo imprime conteos, sin crear clientes externos. Studio usa fixtures
independientes incluso si hay claves en `.env`. No introducir allí perfiles ni
datos/derivados del catálogo original. Detalles: [prompts-studio.md](prompts-studio.md).

Los handlers FastAPI y la conexión frontend se coordinan con sus responsables:
usar las proyecciones de [contrato-api-integracion.md](contrato-api-integracion.md),
sin devolver el estado interno del grafo. La [aclaración opcional propuesta](propuesta-aclaracion-opcional.md)
cuenta con un núcleo local de cero a tres preguntas deterministas. La conexión HTTP
está pendiente de A/C; conserva el MVP y el contrato vigente. El límite no secreto
`MAX_PREGUNTAS_ACLARACION=3` se carga al iniciar cada orientación. No se añade otro servidor HTTP.

La publicación de la rama de integración exige revisar el contenido y obtener
autorización explícita. Estas órdenes no hacen push ni habilitan llamadas reales.
