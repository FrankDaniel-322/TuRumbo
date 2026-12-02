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


## Consolidación publicada en main

Integrados Mario (`4cc725d`, `7587032`), el cierre conversacional (`0412525`) y el desempate selectivo por preocupación (`17b2b41`, excluyendo `laboratorio.py` y derivados privados), más la alineación UI en `App.jsx`/`Pregunta.jsx`/`styles.css` (`eaa179a`).
Ramas completamente contenidas en `origin/main`: `feature/ai-agents`, `feature/frontend`, `feature/integracion-ia-backend` y `feature/integracion-final`.
Rama con trabajo excluido por privacidad (conservar hasta revisión): `feature/backend-data`. No se eliminan ramas automáticamente.
