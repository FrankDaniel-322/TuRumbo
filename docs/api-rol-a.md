# API HTTP de TuRumbo: guía para Frontend

Implementación: `backend/app/main.py`. Pruebas: `backend/tests/test_api.py`.
Sigue `docs/contrato-api-integracion.md` (propuesta v1 de B), que está en la rama de integración.

## Cómo levantarla

Desde la raíz del repo, con los CSV autorizados copiados en `data/`:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload
```

- API: `http://localhost:8000`
- Swagger, con ejemplos para probar: `http://localhost:8000/docs`
- Necesita `app.contrato_publico` y `app.integracion`, que están en `feature/integracion-ia-backend`. Funciona una vez que esa rama se integre con `feature/backend-data`.
- Sin los CSV, la API arranca igual pero responde 503.

## CORS

Por defecto acepta `http://localhost:5173` y `http://127.0.0.1:5173` (Vite).

Para otro origen se usa la variable `TURUMBO_CORS_ORIGENES`, con orígenes separados por coma:

```powershell
$env:TURUMBO_CORS_ORIGENES = "https://turumbo.example,http://localhost:5173"
```

## Endpoints

| Método y ruta | Entrada | Respuesta 200 |
|---|---|---|
| `POST /api/orientar` | `Solicitud`: escenarios, intereses, fortalezas, notas, grado, ciudad, preferencia, presupuesto, preocupación. Todos opcionales. | `estado: "orientacion"` o `estado: "apoyo"` |
| `POST /api/reaccion` | `{"pregunta_id": "e1".."e8", "texto_libre": "..."}` | `estado: "reaccion"` o `estado: "apoyo"` |
| `GET /api/demo/{id}` | `id` de `P01` a `P10` (perfiles ficticios) | Igual que `/api/orientar` |
| `GET /api/salud` | — | `{"estado": "ok", "orientacion_disponible": bool, "demo_disponible": bool}` |

Los campos exactos de cada respuesta están en el contrato y en Swagger.

### Cómo tratar cada respuesta en el frontend

- **`estado: "orientacion"`:**
  - Mostrar los `caminos` (de 1 a 3) en el orden de `ranking`.
  - Si `opcion_para_explorar` es `true`, mostrar el camino como alternativa para explorar, no como afín.
- **`estado: "apoyo"`:** cortar la entrevista o los resultados y mostrar la pantalla de apoyo con `mensaje`. Llega con HTTP 200 y no trae carreras.
- **HTTP 422 `ENTRADA_INVALIDA`:** pedir que el estudiante revise lo que escribió. Pasa cuando:
  - los campos o valores no son válidos;
  - el texto incluye datos personales (correo, teléfono, documento, redes);
  - hay opciones que no existen.
- **HTTP 503 `ORIENTACION_NO_DISPONIBLE`:** decir "intenta nuevamente". Es un problema del servicio, no del estudiante.

Los errores siempre tienen la forma `{"estado": "error", "codigo": "...", "mensaje": "..."}`. Nunca repiten lo que envió el estudiante.

### Presupuesto

- Enviar **uno** de estos dos campos:
  - `presupuesto_rango`: `0-300`, `300-600`, `600-1000`, `1000-1500`, `1500+` o `no-se`;
  - `presupuesto_mensual_soles`: un número.
- Si llegan los dos, gana el número.
- `0` es un dato válido, no significa "no sé".

## Qué no incluye todavía (decisiones del equipo)

- **Empleabilidad e ingresos:** no se incluyen. No hay confirmación del mentor para usar fuentes externas, así que se tratan como no disponibles y no hay campo en la respuesta.
- **Costos totales estimados, niveles de empate, cobertura y avisos del Buscador:** existen en el backend (`buscar_con_pregunta`, ver `docs/cambios-buscador-rol-a.md`), pero no se exponen hasta acordar con Frontend cómo mostrarlos.
- **Aclaración opcional después de los resultados** (`docs/propuesta-aclaracion-opcional.md`): no está implementada. Falta acordar con Frontend:
  - las rutas y nombres;
  - la activación explícita (`?ofrecer_aclaracion=true`);
  - el manejo de sesiones (caducidad, límite de sesiones concurrentes);
  - los códigos 409 y 410.
- **Campo `atuendo` para la mascota:** pendiente de que se suban los PNG, para usar los nombres exactos de los archivos.
