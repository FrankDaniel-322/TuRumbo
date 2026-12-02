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
- Banco de preguntas activo por defecto: `backend/fixtures/banco-turumbo.json` (**11 preguntas**: Bloque A fijo `a1`–`a5`, Bloque B adaptativo `b1_<area>`–`b2_<area>` según el área predominante y Bloque C `c1`–`c4` de notas, presupuesto, preferencia y preocupación). Para alternar con el banco demo de 8 preguntas (`e1`–`e8`) o uno personalizado validado por `banco.schema.json`, configura `TURUMBO_BANCO_PREGUNTAS`.
- Modos de IA configurables:
  - Por defecto (`TURUMBO_MODO_IA=determinista`): cero llamadas LLM externas ni locales.
  - Ollama local explícito (`TURUMBO_MODO_IA=ollama_local`, modelo por defecto `qwen3:4b-instruct-2507-q4_K_M` en `http://127.0.0.1:11434/v1`): inferencia local loopback con `LANGSMITH_TRACING=false` y respaldo determinista automático si Ollama no responde.
  - Nube sintética con Groq (`TURUMBO_MODO_IA=externo_sintetico`, exclusivamente sobre `banco-demo.json` y catálogo sintético sin Manantial CSV ni perfiles): asigna `openai/gpt-oss-120b` a Entrevistador/Analista y `qwen/qwen3.8-27b` a Explicador/Verificador, conservando `LLM_STUDENT_PRODUCTION_APPROVED=false` y `LANGSMITH_TRACING=false`.
  - Cabeceras HTTP informativas (no alteran el JSON): `X-TuRumbo-IA-Modo` (`determinista` / `ollama_local` / `externo_sintetico`) y `X-TuRumbo-IA-Origen` (`llm` / `llm_sanitizado` / `determinista` / `respaldo`).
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
| `POST /api/reaccion` | `{"pregunta_id": "a1".."a5" | "b1_..." | "c1".."c4" | "e1".."e8", "texto_libre": "..."}` | `estado: "reaccion"` o `estado: "apoyo"`. |
| `GET /api/demo/{perfil_id}` | `perfil_id` de `P01` a `P10` (perfiles ficticios Manantial). | Igual que `POST /api/orientar`. |
| `GET /api/tutor` | — | `{"perfiles": [{"perfil_id", "caminos": [{"ranking","carrera_id","nombre","tipo","opcion_para_explorar"}]}]}`: top 3 de P01–P10, sin datos personales. |

### 2. Endpoints de conversación adaptativa (`SesionConversacion` + `SesionAclaracion`)

| Método y ruta | Entrada | Respuesta 200 |
|---|---|---|
| `POST /api/conversaciones` | — | Inicia sesión con el banco activo (`banco-turumbo.json`, 11 preguntas adaptativas por defecto); devuelve `{"conversacion_id": str, "estado_conversacion": "entrevistando", "siguiente_pregunta": ..., "turno_id": str, "progreso": {"respondidas": 0, "total": 11}, "area_adaptativa": null, "banco": ...}`. |
| `GET /api/conversaciones/{conversacion_id}` | — | Estado público actual y pregunta activa de la sesión, más `resultado` (`null` mientras se entrevista; el resultado vigente tras orientar/aclarar). Base del botón **Continuar**. |
| `POST /api/conversaciones/{conversacion_id}/respuestas` | `{"turno_id": str, "pregunta_id": str, "opciones": ["A"], "texto_libre": "...", "notas": {"Matemática": "AD", "Inglés": "No sé"}, "omitir": false}`. | Vista actualizada (`reaccion_rumbo`, `duda_resuelta`, `transicion`, `ultima_intencion`, `esperando_respuesta_misma_pregunta`, `siguiente_pregunta`, `turno_id`, `progreso`, `area_adaptativa`, `estado_conversacion`). |
| `POST /api/conversaciones/{conversacion_id}/orientar` | Query opcional `?habilitar_aclaraciones=true` (default `true`). | Tras completar el cuestionario (`11` preguntas en `banco-turumbo.json` u `8` en `banco-demo.json`), devuelve `{"conversacion_id": str, "conversacion": <vista>, "resultado": <OrientacionPublica | ApoyoPublico>}`. |
| `POST /api/conversaciones/{conversacion_id}/aclaraciones` | `{"pregunta_id": "...", "opcion_id": "o1"}` u `{"pregunta_id": "...", "omitir": true}`. | Actualiza resultados con la aclaración o cierra si se omite: `{"conversacion_id": str, "conversacion": <vista>, "resultado": <OrientacionPublica>}`. |

### Cambios de contrato adaptativo para Frontend (`banco-turumbo.json`, 11 preguntas)

1. **IDs y navegación dinámica (`siguiente_pregunta.id`):** el frontend debe leer siempre `siguiente_pregunta.id` y `progreso.total` (`11`) sin asumir `e1..e8` fijos:
   - **Bloque A (`bloque: "A"`):** `a1`, `a2`, `a3`, `a4`, `a5` (opciones `"A"`..`"D"` más `permite_texto_libre: true`).
   - **Bloque B (`bloque: "B"`):** dos preguntas adaptativas del área predominante detectada (`area_adaptativa`), con IDs `b1_<slug>` y `b2_<slug>` (`arte_diseno`, `tecnologia`, `ingenieria`, `salud`, `negocios`, `sociales_comunicacion`, `industria`, `servicios`; opciones `"A"`..`"C"` y `permite_texto_libre: true`).
   - **Bloque C (`bloque: "C"`):** `c1` (`tipo_respuesta: "notas_cursos"`, incluye `cursos` y `escala`), `c2` presupuesto (`"A"`..`"E"`), `c3` preferencia (`"A"`..`"E"`) y `c4` preocupación (`"A"`..`"G"`).
2. **Captura de notas en `c1`:** enviar `notas` (`{"Matemática": "AD", "Inglés": "No sé", ...}`) o `omitir: true`. Las materias marcadas como `"No sé"` no penalizan al estudiante.
3. **Captura de presupuesto en `c2`:** la alternativa `"A"` (`S/ 0`) registra `presupuesto_mensual_soles: 0` (valor conocido); `"B"` (`0-500`) fija tope `500`, `"C"` (`500-1000`) fija tope `1000`, mientras `"D"` (`1000+`) y `"E"` (`no-se`) conservan el presupuesto máximo desconocido (`null`) sin inventar límite ni cero.
4. **Umbral de etiquetas:** mientras se coordina con el equipo si se exigen `2+` apariciones, se conserva el comportamiento vigente del motor (`1` aparición cuenta como interés).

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

- **Banco y presupuestos:**
  - En `POST /api/orientar` se aceptan `0`, `0-300`, `0-500`, `300-600`, `500-1000`, `600-1000`, `1000-1500`, `1000+`, `1500+`, `no-se` o `presupuesto_mensual_soles` numérico; si llegan ambos, prevalece el número. `0` es un valor conocido válido; `1000+`, `1500+` y `no-se` permanecen como límite superior desconocido (`null`).
  - El banco definitivo de 11 preguntas ya se sirve por defecto desde `backend/fixtures/banco-turumbo.json` (e intercambiable con `TURUMBO_BANCO_PREGUNTAS`).

## Alcance pendiente con Frontend / C / D

- **Empleabilidad e ingresos:** no se incluyen (no disponibles en fuentes autorizadas).
- **Costos totales estimados, niveles de empate, cobertura y avisos del Buscador:** se mantienen internos hasta acordar su presentación en UI.
- **Acuerdo pendiente de umbral de etiquetas y campo `atuendo`:** se mantiene el umbral vigente (`1` aparición) y `atuendo` permanece pendiente hasta subir los assets visuales de Rumbo.

## Botón "Continuar" (guía para el frontend)

El frontend guarda `conversacion_id` en `localStorage` al iniciar. Al abrir la app, si existe, muestra **Continuar** junto a **Iniciar** y llama a `GET /api/conversaciones/{id}`:

| Respuesta | Qué hacer |
|---|---|
| 200, `estado_conversacion: "entrevistando"` | Ir a la pregunta `siguiente_pregunta` con su `turno_id` (progreso en `progreso`). |
| 200, `"lista_para_orientar"` | Llamar a `POST .../orientar`. |
| 200, `"aclarando"` | Mostrar `resultado` y la aclaración pendiente (`aclaracion`). |
| 200, `"finalizada"` o `"apoyo"` | Mostrar `resultado` directamente. |
| 410 `SESION_CADUCADA` | Borrar el `conversacion_id` guardado y ocultar **Continuar**. |

Las conversaciones viven solo en memoria del backend (nunca en disco, por privacidad de los estudiantes) y se mantienen `TURUMBO_SESION_TTL_MIN` minutos sin actividad (120 por defecto). Si el backend se reinicia, la sesión se pierde y el GET devuelve 410.
