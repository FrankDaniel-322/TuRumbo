# Integración de API de TuRumbo

La integración del frontend está concentrada en `src/services/`. No se realizan
llamadas directas a proveedores de modelos ni se guardan claves de API aquí.

## Modos de operación

### Modo mock

Se activa con `VITE_USE_MOCKS=true` o cuando no se configura
`VITE_API_BASE_URL`. El flujo usa fixtures locales para orientación, reacciones,
conversaciones, aclaraciones, perfiles de demostración y salud. Las orientaciones
quedan identificadas como simulación.

### Modo real (FastAPI)

Configura `VITE_API_BASE_URL=http://localhost:8000` y
`VITE_USE_MOCKS=false`. El alias legado `VITE_API_URL` se usa solo si la variable
base nueva está vacía. La URL base se normaliza sin barras finales.

Los endpoints v1 listos son:

- `POST /api/orientar`
- `POST /api/reaccion`

La aclaración opcional se solicita solo al configurar explícitamente
`VITE_OFRECER_ACLARACION=true`; por defecto permanece desactivada en modo real.
Este query parameter está pendiente de acuerdo A/C y el frontend no repite
automáticamente un `POST` ante errores.

### Modo híbrido

Con URL real y `VITE_HYBRID_FALLBACK=true` (valor predeterminado), el frontend
usa los fixtures únicamente si un endpoint pendiente responde `404`, `405` o
`501`. Configura `VITE_HYBRID_FALLBACK=false` para desactivar ese respaldo. El
resultado de fixture se marca como simulación; una respuesta real que use el
banco provisional de demo se identifica por separado y no como desconectada.

## Endpoints pendientes cubiertos por fixtures

El contrato publicado todavía deja estos endpoints propuestos, no desplegados:

- `GET /health`
- `GET /api/demo/{id}`
- `POST /api/orientar?ofrecer_aclaracion=true`
- `POST /api/orientaciones/{id}/aclaraciones`
- `POST /api/conversaciones`
- `POST /api/conversaciones/{id}/respuestas`

Sus fixtures cubren el ciclo de conversación demo de ocho preguntas, respuestas
de apoyo, orientaciones sintéticas, la secuencia de hasta tres aclaraciones y
sus cierres (`sin_ambiguedades`, `limite` y `omitida`). Los fixtures respetan la
marca `demostracion_independiente_v1`; no deben presentarse como datos reales.

El cliente central aplica timeouts según endpoint, deduplica solicitudes
idénticas en vuelo y nunca reintenta automáticamente peticiones `POST`. Las
solicitudes se normalizan antes de enviarse para retirar campos de interfaz y
valores que no pertenecen al contrato público.
