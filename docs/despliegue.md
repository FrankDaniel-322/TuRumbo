# Despliegue desde main



Render (`https://turumbo.onrender.com`) y Vercel (`https://turumbo-edu.vercel.app`) apuntan exclusivamente a `main` y se encuentran validados con despliegue automático tras la consolidación.



## Render



Importar `render.yaml` desde la raíz. Python 3.11, arranque Linux, puerto `$PORT`,

un worker y `/api/salud`. El modo inicial es sintético determinista sin credenciales.

Configurar `TURUMBO_CORS_ORIGENES` con el origen HTTPS exacto de Vercel, sin barra final.

No cargar CSV, banco oficial, datos de estudiantes ni derivados en el servicio.



Para Groq autorizado cambiar `TURUMBO_MODO_IA=externo_sintetico` y configurar

`GROQ_API_KEY` y `OPENROUTER_API_KEY` exclusivamente como secretos de Render.

No fijar overrides antiguos de modelos. El arranque usa banco-evaluacion-sintetico,

catálogo SYN y alias independientes: Entrevistador/Explicador GPT-OSS 120B,

Analista/Verificador 20B, razonamiento bajo y respaldo ERNIE 5.5 Flash gratuito.

Nunca habilitar estudiantes reales ni tracing. Sin claves, conservar determinista.



## Vercel



Importar el mismo repositorio, Production Branch `main`, Root Directory `frontend`.

Instalación `npm ci`, build `npm run build`, salida `dist`; vercel.json conserva SPA.

Configurar `VITE_API_BASE_URL=https://<api>.onrender.com`, `VITE_USE_MOCKS=false`,

`VITE_HYBRID_FALLBACK=false`. Ninguna credencial puede ser VITE_*.

Cambiar variables requiere reconstruir frontend. Restringir despliegues de otras

ramas desde ajustes del proyecto; vercel.json no sustituye Production Branch.



## Arranque en frío y sesiones



Render Free duerme tras 15 minutos inactivo y puede tardar alrededor de un minuto

en despertar. Frontend espera hasta 90 segundos en conversación y salud. No reintentar

POST automáticamente: un timeout no garantiza que el servidor no lo procesó.

Usar Continuar para recuperar estado; ante 410 iniciar entrevista nueva. Las sesiones

viven solo en memoria y desaparecen en reinicios, despliegues y suspensión; localStorage

solo conserva el identificador de continuidad. No hay persistencia externa.



Antes de la demostración abrir `/api/salud`, esperar respuesta y luego iniciar un

caso inventado. Si el proveedor agota cuota, identificar respaldo determinista.

Verificar CORS, salud, entrevista, reformulación sin cambiar ID, orientación y 410.

No declarar desplegado hasta comprobar ambos dominios reales tras el merge.



Fuentes: [Render Free](https://render.com/docs/free),

[Vite en Vercel](https://vercel.com/docs/frameworks/frontend/vite).


## Fase 1: Catálogo oficial de Manantial vía Render Secret Files

Para evaluar remotamente sobre las 40 carreras (`C01`–`C40`) y 10 perfiles ficticios (`P01`–`P10`) sin subir los CSV a GitHub ni publicarlos como archivos estáticos:

1. En Render Dashboard (`turumbo`), sección **Environment -> Secret Files**, subir ambos archivos exactamente con estos nombres (Render los monta en `/etc/secrets/`):
   - `/etc/secrets/manantial-carreras.csv` (contenido local de `data/manantial-carreras.csv`)
   - `/etc/secrets/manantial-perfiles.csv` (contenido local de `data/manantial-perfiles.csv`)
2. En **Environment Variables**, fijar:
   - `TURUMBO_DATOS_DIR=/etc/secrets`
   - `TURUMBO_CATALOGO_SINTETICO=false`
   - `TURUMBO_MODO_IA=determinista`
   - Conservar `TURUMBO_CORS_ORIGENES=https://turumbo-edu.vercel.app`, `PYTHON_VERSION=3.11.11`, `PORT`, `LANGSMITH_TRACING=false`.
3. Guardar y esperar el redeploy automático; comprobar en `GET /api/salud` las cabeceras `X-TuRumbo-IA-Modo: determinista` y `X-TuRumbo-Catalogo: manantial`, más `GET /api/tutor` (10 perfiles) y `GET /api/demo/P01` (carreras `C*` reales). No existe ninguna ruta HTTP para descargar los CSV.

## Fase 2: Modo híbrido controlado para jurado (`hibrido_jurado`)

Solo cuando la organización autorice inferencia externa acotada para demostración ante jurado sobre texto libre de entrevista (Bloques A/B):

- El proveedor externo (`Entrevistador` / interpretación de texto libre en `Analista`, Groq `openai/gpt-oss-120b`/`20b` con respaldo OpenRouter `baidu/ernie-5.5-flash-preview:free`) **únicamente** recibe el turno y respuestas ficticias de entrevista de Bloques A/B.
- El catálogo completo, `P01`–`P10`, notas, presupuestos, ranking (`Buscador`), explicaciones y verificación (`Explicador` / `Verificador` con `autorizar_envio=False`) permanecen 100 % dentro del backend.
- Requiere habilitar explícitamente en Render:
  - `TURUMBO_MODO_IA=hibrido_jurado`
  - `TURUMBO_CATALOGO_SINTETICO=false`
  - `TURUMBO_DATOS_DIR=/etc/secrets`
  - `LLM_EXTERNAL_APPROVED=true`
  - `LLM_OPERATION_MODE=demo_controlada`
  - `TURUMBO_HIBRIDO_CAMPOS_AUTORIZADOS=solo_entrevista_ficticia`
  - `LLM_STUDENT_PRODUCTION_APPROVED=false`
  - `LANGSMITH_TRACING=false`
  - `GROQ_API_KEY=<secreto>`, `OPENROUTER_API_KEY=<secreto opcional de respaldo>`
  - `TURUMBO_JURADO_ACCESS_TOKEN=<token secreto mínimo 16 caracteres>`
  - Opcionales de cuota: `TURUMBO_JURADO_RPM=20`, `TURUMBO_JURADO_MAX_GLOBAL_CALLS=120`, `TURUMBO_JURADO_MAX_SESSION_CALLS=10`.
- Las solicitudes sin cabecera `X-TuRumbo-Jurado-Token` válida o con cuota agotada degradan automáticamente a ejecución determinista local sin perder respuestas válidas. Si falta cualquier variable obligatoria al iniciar, la API falla en cerrado.

## Fase 2B: Demostración abierta sin contraseña (`hibrido_demo_abierto`)

Cuando la organización autorice expresamente habilitar la demostración conversacional directa con Groq/OpenRouter desde la interfaz pública sin exigir contraseña al jurado (mismo aislamiento estricto de Bloques A/B ficticios y Manantial 100 % local):

- **Frontend / Vercel:** no requiere ningún cambio de código ni variables nuevas (`VITE_*` sin credenciales).
- **Render Environment Variables** (conservando los Secret Files `/etc/secrets/manantial-carreras.csv` y `/etc/secrets/manantial-perfiles.csv`):
  - `TURUMBO_MODO_IA=hibrido_demo_abierto`
  - `TURUMBO_DEMO_SIN_TOKEN_AUTORIZADA=true`
  - `TURUMBO_CATALOGO_SINTETICO=false`
  - `TURUMBO_DATOS_DIR=/etc/secrets`
  - `LLM_EXTERNAL_APPROVED=true`
  - `LLM_OPERATION_MODE=demo_controlada`
  - `TURUMBO_HIBRIDO_CAMPOS_AUTORIZADOS=solo_entrevista_ficticia`
  - `LLM_STUDENT_PRODUCTION_APPROVED=false`
  - `LANGSMITH_TRACING=false`
  - `TURUMBO_CORS_ORIGENES=https://turumbo-edu.vercel.app`
  - `GROQ_API_KEY=<secreto>`, `OPENROUTER_API_KEY=<secreto opcional de respaldo>`
  - Cuotas recomendadas: `TURUMBO_JURADO_RPM=20`, `TURUMBO_JURADO_MAX_GLOBAL_CALLS=120`, `TURUMBO_JURADO_MAX_SESSION_CALLS=10`.
- **Controles y rollback inmediato:** conserva límites por IP (`X-Forwarded-For`/`CF-Connecting-IP`), tope por sesión y presupuesto global, con respaldo OpenRouter ERNIE 5.5 Flash y degradación determinista automática al agotar cuota. Para revertir al modo 100 % determinista en Render basta cambiar `TURUMBO_MODO_IA=determinista` y retirar `TURUMBO_DEMO_SIN_TOKEN_AUTORIZADA`.

## Consolidación publicada en main

Integrados Mario (`4cc725d`, `7587032`), el cierre conversacional (`0412525`) y el desempate selectivo por preocupación (`17b2b41`, excluyendo `laboratorio.py` y derivados privados), más la alineación UI en `App.jsx`/`Pregunta.jsx`/`styles.css` (`eaa179a`).
Ramas completamente contenidas en `origin/main`: `feature/ai-agents`, `feature/frontend`, `feature/integracion-ia-backend` y `feature/integracion-final`.
Rama con trabajo excluido por privacidad (conservar hasta revisión): `feature/backend-data`. No se eliminan ramas automáticamente.
