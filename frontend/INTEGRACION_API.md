# Integración de API de TuRumbo

La integración HTTP vive en `src/services/`; los componentes no llaman a la API
directamente ni guardan credenciales. El recorrido conversacional sigue el
contrato de `origin/feature/integracion-ia-backend`.

## Modo real

Configura el entorno local con:

```env
VITE_API_BASE_URL=http://127.0.0.1:8000
VITE_USE_MOCKS=false
VITE_HYBRID_FALLBACK=false
```

La comprobación de salud usa `GET /api/salud`. La entrevista inicia mediante
`POST /api/conversaciones`; el backend decide el banco y la siguiente pregunta.
Cada turno se envía a `POST /api/conversaciones/{id}/respuestas`, incluyendo
`turno_id`, `pregunta_id` y las opciones, texto libre, notas o la marca de
omisión que correspondan.

La UI usa `siguiente_pregunta`, `turno_id`, `progreso.total` y
`estado_conversacion` recibidos del servidor. Si
`esperando_respuesta_misma_pregunta` es `true`, conserva la pregunta activa y
espera una respuesta nueva. Al recibir `lista_para_orientar`, llama a
`POST /api/conversaciones/{id}/orientar`. Las respuestas de aclaración se envían
a `POST /api/conversaciones/{id}/aclaraciones`.

El identificador de conversación se conserva en `localStorage` como
`turumbo_conversacion_id`. Desde la bienvenida, **Continuar progreso** consulta
`GET /api/conversaciones/{id}`: retoma `siguiente_pregunta` y `turno_id`, orienta
automáticamente si el estado es `lista_para_orientar`, o recupera `resultado` y
la `aclaracion` pendiente si ya se generaron recomendaciones. Un `410` elimina
el identificador guardado e informa que la sesión expiró.

Las recomendaciones, explicaciones y aclaraciones se muestran solo si vienen
en la respuesta real. La interfaz no calcula porcentajes de compatibilidad ni
añade instituciones, salarios o costos que el servicio no haya devuelto.

## Errores y tiempos de espera

- `409`: consulta `GET /api/conversaciones/{id}` para sincronizar el turno.
- `410`: la sesión expiró; se puede iniciar una nueva conversación.
- `422`: permite revisar y corregir la respuesta sin avanzar el turno.
- `503` o timeout: informa que el servicio no está disponible y permite reintentar.

Los `POST` no se reintentan automáticamente. Se deduplican solo mientras la
misma operación sigue en vuelo.

## Modo de desarrollo con mocks

Los fixtures locales se usan únicamente al configurar explícitamente
`VITE_USE_MOCKS=true`. Las respuestas quedan marcadas como simulación. El modo
híbrido no está habilitado por defecto; no se cambia a un cuestionario local
cuando falla la API real.
