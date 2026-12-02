# API HTTP de TuRumbo: guía para Frontend

Implementación: `backend/app/main.py`. Pruebas: `backend/tests/test_api.py` y `backend/tests/test_api_integracion_completa.py`.
Sigue `docs/contrato-api-integracion.md`, `docs/chat-vocacional.md` y `docs/propuesta-aclaracion-opcional.md`.

## Cómo levantarla

Desde la raíz del repo (`D:\PROJECTS\TuRumbo`), con los CSV autorizados en `data/`:

```powershell
$env:LANGSMITH_TRACING='false'
$env:LANGCHAIN_TRACING_V2='false'
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload --port 8000
```

- API: `http://127.0.0.1:8000` (o `http://localhost:8000`)
- Swagger UI con ejemplos ejecutables: `http://127.0.0.1:8000/docs`
- Esquema OpenAPI JSON: `http://127.0.0.1:8000/openapi.json`
- Banco de preguntas activo por defecto: `backend/fixtures/banco-demo.json` (alternativas `"crear"`, `"explorar"`, `"no_se"` en `e1`–`e8`). Para usar el banco definitivo sin tocar código, configura `TURUMBO_BANCO_PREGUNTAS` apuntando al nuevo JSON validado por `banco.schema.json`.
- Sin los CSV en `data/`, la API arranca igual pero los endpoints de orientación responden HTTP `503`.

## CORS (consumo desde Vite)

Por defecto acepta `http://localhost:5173` y `http://127.0.0.1:5173` (métodos `GET`, `POST`, `OPTIONS`; cabeceras `Content-Type`, `Accept`).

Para habilitar otro origen adicional se usa la variable `TURUMBO_CORS_ORIGENES`, separada por comas:

```powershell
$env:TURUMBO_CORS_ORIGENES = "http://localhost:5173,http://127.0.0.1:5173"
```

## Endpoints efectivamente implementados

### 1. Endpoints v1 y diagnóstico

| Método y ruta | Entrada | Respuesta 200 |
|---|---|---|
| `GET /api/salud` | — | `{"estado": "ok", "orientacion_disponible": bool, "demo_disponible": bool}` |
| `POST /api/orientar` | `Solicitud`: escenarios, intereses, fortalezas, notas, grado, ciudad, preferencia, presupuesto, preocupación. Todos opcionales. | `estado: "orientacion"` o `estado: "apoyo"` (v1 sin cambios). |
| `POST /api/orientar?ofrecer_aclaracion=true` | Igual que `POST /api/orientar`. | `{"resultado": <OrientacionPublica>, "aclaracion": <estado>, "continuacion_id": str | null}` (si es riesgo, devuelve `ApoyoPublico`). |
| `POST /api/orientaciones/{continuacion_id}/aclaraciones` | `{"pregunta_id": "...", "opcion_id": "o1"}` u `{"pregunta_id": "...", "omitir": true}`. | `{"continuacion_id": str, "resultado": <OrientacionPublica>, "aclaracion": <estado>}`. |
| `POST /api/reaccion` | `{"pregunta_id": "e1".."e8", "texto_libre": "..."}` | `estado: "reaccion"` o `estado: "apoyo"`. |
| `GET /api/demo/{perfil_id}` | `perfil_id` de `P01` a `P10` (perfiles ficticios Manantial). | Igual que `POST /api/orientar`. |
| `GET /api/tutor` | — | `{"perfiles": [{"perfil_id", "caminos": [{"ranking","carrera_id","nombre","tipo","opcion_para_explorar"}]}]}`: top 3 de P01–P10, sin datos personales. |

### 2. Endpoints de conversación adaptativa (`SesionConversacion` + `SesionAclaracion`)

| Método y ruta | Entrada | Respuesta 200 |
|---|---|---|
| `POST /api/conversaciones` | — | Inicia sesión con el banco activo (`banco-demo.json` por defecto); devuelve `{"conversacion_id": str, "estado_conversacion": "entrevistando", "siguiente_pregunta": ..., "turno_id": str, "progreso": {"respondidas": 0, "total": 8}, "banco": ...}`. |
| `GET /api/conversaciones/{conversacion_id}` | — | Estado público actual y pregunta activa de la sesión. |
| `POST /api/conversaciones/{conversacion_id}/respuestas` | `{"turno_id": str, "pregunta_id": "e1".."e8", "opciones": ["crear"], "texto_libre": "...", "omitir": false}`. | Vista actualizada (`reaccion_rumbo`, `duda_resuelta`, `transicion`, `ultima_intencion`, `esperando_respuesta_misma_pregunta`, `siguiente_pregunta`, `turno_id`, `progreso`, `estado_conversacion`). |
| `POST /api/conversaciones/{conversacion_id}/orientar` | Query opcional `?habilitar_aclaraciones=true` (default `true`). | Tras completar `e8`, devuelve `{"conversacion_id": str, "conversacion": <vista>, "resultado": <OrientacionPublica | ApoyoPublico>}`. |
| `POST /api/conversaciones/{conversacion_id}/aclaraciones` | `{"pregunta_id": "...", "opcion_id": "o1"}` u `{"pregunta_id": "...", "omitir": true}`. | Actualiza resultados con la aclaración o cierra si se omite: `{"conversacion_id": str, "conversacion": <vista>, "resultado": <OrientacionPublica>}`. |

### Ejemplo rápido desde Vite (`fetch`)

```javascript
const inicio = await fetch("http://localhost:8000/api/conversaciones", { method: "POST" }).then(r => r.json());
const siguiente = await fetch(`http://localhost:8000/api/conversaciones/${inicio.conversacion_id}/respuestas`, {
  method: "POST",
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify({
    turno_id: inicio.turno_id,
    pregunta_id: inicio.siguiente_pregunta.id,
    opciones: [inicio.siguiente_pregunta.alternativas[0].id]
  })
}).then(r => r.json());
```

### Cómo tratar cada estado y error en el frontend

- **`estado: "orientacion"`:** mostrar `caminos` (1 a 3) en orden de `ranking`; si `opcion_para_explorar` es `true`, presentarlo como exploración y no como afinidad directa.
- **`estado: "apoyo"` / `estado_conversacion: "apoyo"`:** interrumpir la entrevista o resultados y mostrar pantalla de apoyo con `mensaje` / `reaccion_rumbo` (llega con HTTP 200 sin carreras).
- **HTTP 409 `CONFLICTO_ESTADO`:** reenviar turno antiguo o ejecutar acción en estado incorrecto (por ejemplo orientar antes de `e8`). Resincronizar llamando a `GET /api/conversaciones/{id}`.
- **HTTP 410 `SESION_CADUCADA`:** la sesión expiró en memoria o fue purgada; iniciar un nuevo recorrido con `POST /api/conversaciones`.
- **HTTP 422 `ENTRADA_INVALIDA`:** esquema inválido, datos personales o opciones inexistentes; pedir revisión al estudiante sin asumir detalles internos.
- **HTTP 503 `ORIENTACION_NO_DISPONIBLE`:** servicio/catálogo no disponible; permitir reintento.

Los errores tienen la forma `{"estado": "error", "codigo": "...", "mensaje": "..."}` y nunca repiten la entrada enviada.

### Presupuesto

- Enviar `presupuesto_rango` (`0-300`, `300-600`, `600-1000`, `1000-1500`, `1500+`, `no-se`) o `presupuesto_mensual_soles` numérico; si llegan ambos, prevalece el número. `0` es un valor conocido válido.

## Alcance pendiente con Frontend / C / D

- **Empleabilidad e ingresos:** no se incluyen (no disponibles en fuentes autorizadas).
- **Costos totales estimados, niveles de empate, cobertura y avisos del Buscador:** se mantienen internos hasta acordar su presentación en UI.
- **Banco definitivo de preguntas C/D y campo `atuendo`:** la API ya permite intercambiar el archivo JSON mediante `TURUMBO_BANCO_PREGUNTAS`; `atuendo` permanece pendiente hasta subir los assets finales de Rumbo.
