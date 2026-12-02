# TuRumbo

**Descubre lo que te mueve. Explora lo que podrías llegar a ser.**

Elegir qué estudiar a los 16 años no es sencillo. Los intereses personales, las expectativas familiares, el presupuesto y las oportunidades laborales pueden convertir esa decisión en una fuente de incertidumbre.

TuRumbo nace para acompañar ese momento. Es una plataforma de orientación vocacional que combina inteligencia artificial, análisis de datos y exploración interactiva para ayudar a los estudiantes a descubrir caminos profesionales que tengan sentido para ellos.

No busca decidir por el estudiante. Busca darle mejores herramientas para decidir.

---

## El problema

Al terminar la secundaria, muchos estudiantes toman una de las decisiones más importantes de su vida con información incompleta o difícil de comparar:

- Información vocacional dispersa entre distintas instituciones y fuentes.
- Incertidumbre sobre cómo se conectan sus intereses y habilidades cotidianas con carreras reales.
- Restricciones económicas que condicionan qué opciones son viables para su familia.
- Poca visibilidad sobre alternativas técnicas frente a carreras universitarias tradicionales.
- Expectativas familiares que muchas veces generan presión en lugar de diálogo informado.
- Pruebas vocacionales genéricas que entregan una lista de carreras sin explicar por qué fueron sugeridas.

---

## Nuestra propuesta

TuRumbo busca convertir una evaluación vocacional convencional en una experiencia guiada de descubrimiento. En lugar de un formulario rígido, el estudiante participa en una entrevista interactiva acompañada por una mascota que evoluciona según sus intereses.

A partir de sus respuestas, su contexto académico y sus preferencias, la plataforma presenta tres caminos profesionales personalizados —incluyendo tanto opciones técnicas como universitarias— junto con explicaciones claras de por qué cada alternativa encaja con su perfil y un resumen pensado para conversar en familia.

---

## Cómo funciona

1. **Explora situaciones cotidianas:** el estudiante responde a escenarios cercanos a su vida diaria en lugar de preguntas abstractas.
2. **Identifica intereses y fortalezas:** la experiencia interactiva recoge señales sobre lo que disfruta hacer y cómo resuelve problemas.
3. **Comparte contexto y preferencias:** incorpora información académica básica y prioridades prácticas, como presupuesto o duración esperada.
4. **Descubre tres caminos profesionales:** recibe tres rutas personalizadas adaptadas a su perfil.
5. **Comprende cada recomendación:** visualiza de forma transparente qué aspectos de su perfil respaldan cada opción sugerida.
6. **Compara alternativas concretas:** revisa requisitos de ingreso, duración, costos referenciales y salidas laborales.
7. **Conversa con su familia:** obtiene una síntesis clara para compartir y analizar la decisión en casa.

---

## Qué hace diferente a TuRumbo

- **Exploración situada:** parte de situaciones cotidianas comprensibles para un estudiante de secundaria.
- **Gamificación con propósito:** una mascota interactiva acompaña el recorrido y refleja la evolución de sus intereses.
- **Recomendaciones explicables:** cada sugerencia muestra su relación directa con las respuestas y preferencias del usuario.
- **Contexto real:** considera factores académicos y económicos al presentar opciones.
- **Rutas técnicas y universitarias:** valora ambos caminos formativos en igualdad de condiciones.
- **Participación familiar:** facilita el diálogo informado entre estudiantes y familias sin imponer una decisión.

---

## Arquitectura y tecnología

La arquitectura prevista para TuRumbo adopta un enfoque híbrido para equilibrar precisión, explicabilidad y control:

- **Motor determinista en código:** procesa los datos estructurados y calcula las afinidades mediante reglas y ponderaciones trazables.
- **Capa de inteligencia artificial:** un modelo de lenguaje (vía API compatible con OpenAI) interpreta respuestas abiertas y redacta explicaciones comprensibles para el estudiante.
- **Verificación de consistencia:** mecanismos de validación en el backend buscan reducir errores e inconsistencias entre los cálculos del motor y las explicaciones generadas.

```mermaid
flowchart LR
    U[Estudiante / Familia] --> FE[Frontend: React + Vite]
    FE --> API[Backend: Python 3.11 + FastAPI]
    API --> DATA[Datos CSV + Pandas]
    API --> REC[Motor de afinidad por reglas]
    REC --> LLM[LLM API compatible con OpenAI]
    LLM --> VER[Verificación de consistencia]
    VER --> API
```

*Nota: Esta arquitectura corresponde al diseño técnico previsto para el proyecto; la implementación funcional se encuentra en desarrollo.*

### Stack tecnológico previsto

- **Frontend:** React + Vite
- **Backend:** Python 3.11 + FastAPI
- **Procesamiento de datos:** Pandas
- **Inteligencia artificial:** LLM mediante API compatible con OpenAI (integrado en el backend)
- **Almacenamiento inicial:** Archivos CSV

---

## Datos y responsabilidad

Para el desarrollo y validación del prototipo en el marco del reto se contemplan:

- **40 carreras y programas técnicos** estructurados como catálogo de exploración.
- **10 perfiles ficticios de estudiantes** para pruebas y demostración.

Los costos educativos mostrados en la plataforma son estrictamente referenciales. **No se utilizan datos reales de menores de edad.**

TuRumbo es una herramienta de orientación y acompañamiento; no sustituye una evaluación vocacional profesional ni determina el futuro del estudiante. Cualquier incorporación de datos externos deberá provenir de fuentes verificables y contar con la autorización correspondiente.

---

## Ejecución local

La rama de integración incorpora el Buscador determinista y el catálogo CSV
local del Rol A al mismo grafo LangGraph. Con los CSV disponibles, ejecuta
`python -m app.probar_integracion` desde el entorno del proyecto con
`PYTHONPATH=backend`: procesa los diez perfiles localmente con explicaciones
deterministas y solo imprime conteos. Consulta el
[contrato público propuesto](docs/contrato-api-integracion.md). La capa HTTP en FastAPI
(`uvicorn app.main:app --app-dir backend --reload`, guía en [docs/api-rol-a.md](docs/api-rol-a.md))
ya está integrada con Swagger y CORS para Vite; la conexión en `frontend/` sigue pendiente de Rol C. Studio conserva sus demos sintéticas.

Las credenciales se centralizan en `backend/.env`, excluido de Git. Hay comandos
para comprobar su presencia y auditar archivos, índice e historial sin mostrar
valores ni llamar proveedores. Groq y OpenRouter disponen de selección separada
de claves; las llamadas externas siguen bloqueadas por defecto. Consulta
[configuración local y comprobaciones de entrega](docs/credenciales-locales.md).
El [ciclo opcional de aclaraciones](docs/propuesta-aclaracion-opcional.md) permite
de cero a tres preguntas deterministas, configurables con
`MAX_PREGUNTAS_ACLARACION=3`, con actualización del perfil y nueva búsqueda tras
cada respuesta válida. El núcleo local y su demo están implementados; el contexto
del Buscador y los handlers de continuación requieren coordinación A/C. El contrato
actual y el flujo sin aclaraciones se conservan.

El [chat vocacional](docs/chat-vocacional.md) integra ya el banco definitivo de **11 preguntas adaptativas** (`backend/fixtures/banco-turumbo.json`: Bloque A `a1`–`a5`, Bloque B adaptativo `b1_<area>`–`b2_<area>` según el área predominante del catálogo autorizado, y Bloque C `c1`–`c4` de notas, presupuesto, preferencia y preocupación), manteniendo además compatibilidad con el banco demo de ocho turnos (`backend/fixtures/banco-demo.json`).
La [evaluación por agente](docs/calidad-por-agente.md) separa calidad, seguridad,
latencia y consumo, con matriz observada y tres configuraciones candidatas.
El [laboratorio interactivo y grounding verificable](docs/grounding-y-chat-interactivo.md)
permite probar Rumbo por consola en modo simulado por defecto (`python -m app.chat_interactivo`),
con Ollama local o API autorizada, y auditar alucinaciones antes/después (`python -m app.evaluar_alucinaciones`).

El componente de IA está implementado sobre **LangGraph** (`StateGraph` sin persistencia de conversaciones) con Entrevistador, Analista, Explicador, Verificador, guardrails locales, límites de presupuesto y respuestas de respaldo deterministas. El servidor FastAPI (`backend/app/main.py`) usa por defecto inferencia determinista (`TURUMBO_MODO_IA=determinista`) y soporta de forma explícita inferencia local con Ollama en *loopback* (`qwen3:4b-instruct-2507-q4_K_M` con `TURUMBO_MODO_IA=ollama_local`, `LANGSMITH_TRACING=false`), manteniendo bloqueado el envío de datos de Manantial hacia proveedores externos (`groq`, `openrouter`, `openai`).

### Comandos reproducibles desde la raíz (PowerShell, Python 3.11)

```powershell
# 1. Instalar dependencias y ejecutar la suite completa de regresión
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-lock.txt
.\.venv\Scripts\python.exe -m pytest backend/tests -v

# 2. Verificar credenciales locales y auditar secretos (sin imprimir valores)
$env:PYTHONPATH='backend'
.\.venv\Scripts\python.exe -m app.verificar_configuracion
.\.venv\Scripts\python.exe backend/scripts/auditar_secretos.py

# 3. Levantar API HTTP en modo determinista (Swagger en http://127.0.0.1:8000/docs)
$env:LANGSMITH_TRACING='false'
$env:LANGCHAIN_TRACING_V2='false'
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --port 8000

# 4. Levantar API HTTP con banco definitivo de 11 preguntas en modo local Ollama (qwen3:4b-instruct-2507-q4_K_M en http://127.0.0.1:11434/v1)
$env:TURUMBO_MODO_IA='ollama_local'
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --port 8000

# 5. Levantar API HTTP con Groq sobre fixtures sintéticas autorizadas (banco-demo.json, sin Manantial CSV ni estudiantes)
$env:TURUMBO_MODO_IA='externo_sintetico'
$env:LLM_EXTERNAL_APPROVED='true'
$env:LLM_OPERATION_MODE='pruebas_sinteticas'
$env:LLM_STUDENT_PRODUCTION_APPROVED='false'
$env:LLM_PROVIDER='groq'
$env:GROQ_MODEL='openai/gpt-oss-120b'
$env:LLM_ENTREVISTADOR_MODEL='openai/gpt-oss-120b'
$env:LLM_ANALISTA_MODEL='openai/gpt-oss-20b'
$env:LLM_EXPLICADOR_MODEL='openai/gpt-oss-120b'
$env:LLM_VERIFICADOR_MODEL='openai/gpt-oss-20b'
$env:LLM_FALLBACK_PROVIDER='openrouter'
$env:OPENROUTER_MODEL='baidu/ernie-5.5-flash-preview:free'
$env:LLM_FALLBACK_MODEL='baidu/ernie-5.5-flash-preview:free'
$env:LLM_APPROVED_MODELS='{"groq":["openai/gpt-oss-120b","openai/gpt-oss-20b","qwen/qwen3.8-27b"],"openrouter":["baidu/ernie-5.5-flash-preview:free","recursive/flint-v1.0:free","nvidia/nemotron-3.5-super-vl:free","openrouter/free"]}'
$env:LLM_MODEL_CAPABILITIES='{"nvidia/nemotron-3.5-super-vl:free":{"supports_json_mode":false},"openai/gpt-oss-120b":{"reasoning_effort":"low"},"openai/gpt-oss-20b":{"reasoning_effort":"low"}}'
$env:LLM_MAX_ATTEMPTS='1'
$env:LLM_MAX_OUTPUT_TOKENS='1500'
$env:LLM_GLOBAL_MAX_CALLS='8'
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --port 8000

# 6. Ejecutar el laboratorio interactivo por consola (muestra perfil, banco, proveedor efectivo, modelo, origen, latencia y tokens)
$env:PYTHONPATH='backend'
# Modo simulado sin consumo externo:
.\.venv\Scripts\python.exe -m app.chat_interactivo --inspeccionar
# Modo local con banco definitivo (11 preguntas) y Ollama local:
# .\.venv\Scripts\python.exe -m app.chat_interactivo --modo modelo_local --banco backend/fixtures/banco-turumbo.json --inspeccionar
# Modo Groq principal + OpenRouter gratuito de respaldo (toma claves desde backend/.env en memoria, solo sobre banco-demo.json):
# .\.venv\Scripts\python.exe -m app.chat_interactivo --groq --autorizar-api-real --inspeccionar

# 7. Consultar Swagger / OpenAPI (con Uvicorn corriendo en puerto 8000)
Start-Process "http://127.0.0.1:8000/docs"

# 8. Frontend (Vite/React): aún pendiente de publicación en `frontend/` (actualmente solo contiene `.gitkeep`).
# Cuando esté disponible en `frontend/`:
# Set-Location frontend; npm install; npm run dev
```

Para inspección visual del grafo simulado en LangGraph Studio local (con trazado deshabilitado y datos sintéticos):

```powershell
.\.venv\Scripts\langgraph.exe dev --no-browser --port 2024
```

Consulta [guía API para frontend](docs/api-rol-a.md), [contrato público](docs/contrato-api-integracion.md), [ejecución e infraestructura de IA](docs/ejecucion-ia.md),
[edición individual de prompts en Studio](docs/prompts-studio.md),
[contrato de integración del Buscador](docs/integracion-buscador.md) y
[evaluación de proveedores](docs/proveedores-ia.md). Las credenciales para proveedores externos en `backend/.env` permanecen excluidas de Git y reservadas exclusivamente para pruebas sintéticas autorizadas (`LLM_EXTERNAL_APPROVED=false` por defecto; prohibido para estudiantes reales y para los CSV de Manantial en `data/`, detallados en [data/README.md](data/README.md)).

---

## Equipo y hackathon

Proyecto desarrollado en el marco de **HACK[CIS] UNI 2026**, en el track **IA & Educación** patrocinado por **Manantial**.

**Equipo:** Debí tirar más tokens
