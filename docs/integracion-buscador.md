# Contrato de integración: Backend & Data (Rol A) ↔ IA (Rol B)

En la rama de integración, la proyección HTTP vigente propuesta y los ajustes
de compatibilidad están en [contrato-api-integracion.md](contrato-api-integracion.md).
Ese documento precisa también `opcion_para_explorar`, los casos no evaluados y
el error 503 ante inconsistencias internas del catálogo.

**Estado:** Contrato de integración propuesto para conectar el `Buscador` real, el catálogo oficial y la API FastAPI del Rol A con el flujo **LangGraph** del Rol B.

> **Importante:** `BuscadorSimulado` y `CATALOGO_DEMO` en `backend/app/demo.py` (y `backend/app/studio.py`) son **exclusivamente simulados** para pruebas locales y visualización. No contienen datos reales ni representan el algoritmo de afinidad del Rol A.

---

## 1. Dependencias que el Rol A inyecta al `Orquestador`

Al instanciar `Orquestador` (`backend/app/orquestador.py`), el Rol A suministra:

1. **`analista`:** `Analista(vocabulario, entrevistador=entrevistador, opciones=OPCIONES_PREGUNTAS, regiones=MAPA_REGIONES)`
   - `vocabulario`: instancia de `Vocabulario(intereses, fortalezas, alias_aprobados)` (`backend/app/vocabulario.py`) construida con las etiquetas canónicas aprobadas del catálogo.
   - `opciones`: diccionario `(pregunta_id, opcion_id) -> list[str]` para las preguntas fijas `e1`–`e8`.
   - `regiones`: mapa `ciudad -> region` aprobado por Backend/Datos.
2. **`buscador`:** objeto que implementa el protocolo `Buscador` (`backend/app/agentes/interfaces.py`):
   - Método obligatorio: `buscar(perfil: Perfil) -> list[Carrera]`
   - Método asíncrono opcional: `abuscar(perfil: Perfil) -> list[Carrera]` (si no se define, el nodo LangGraph ejecuta `buscar` automáticamente vía `asyncio.to_thread` para no bloquear el event loop).
3. **`repositorio`:** objeto que implementa `RepositorioCatalogo` (`backend/app/conocimiento.py`):
   - `obtener(ids: list[str]) -> dict[str, dict]`: devuelve los campos objetivos de cada `carrera_id` solicitada.
   - Puede usarse `CatalogoCSV(ruta_csv, convertir)` (carga el CSV una sola vez en memoria al arrancar) o `CatalogoEnMemoria(datos)`.
4. **`explicador` y `verificador`:** `Explicador(llm, autorizar_envio=...)` y `Verificador(llm, autorizar_envio=...)`. Con `autorizar_envio=False` operan de forma 100% determinista sin llamar a modelos externos.

---

## 2. Formato de entrada y salida de los componentes

### Entrada de `Orquestador.orientar` / `await Orquestador.aorientar`
Objeto o `dict` validado por `Solicitud` (`backend/app/modelos.py`, `extra="forbid"`):
- `escenarios`: lista (máx. 8) de `Escenario(id="e1".."e8", opciones=[...], texto_libre=str|None, etiquetas_extra=[...])` *(las `etiquetas_extra` del navegador se ignoran por seguridad)*.
- `intereses`: `list[str]` (máx. 50)
- `fortalezas`: `list[str]` (máx. 50)
- `notas`: `dict[str, Literal["AD", "A", "B", "C"]]`
- `grado`, `presupuesto_rango` (`"0-300"`, `"300-600"`, `"600-1000"`, `"1000-1500"`, `"1500+"`, `"no-se"`), `presupuesto_mensual_soles` (`float >= 0`), `preferencia`, `ciudad`, `preocupacion` (máx. 1000 caracteres).

### Perfil recibido por `Buscador.buscar(perfil: Perfil)`
El nodo `analista` entrega `Perfil` (`backend/app/modelos.py`) con:
- `intereses`: lista normalizada y deduplicada dentro del vocabulario canónico (sin inferir consumo de `videojuegos`, `música` o `videos` como creación, y dejando `varias cosas` fuera).
- `fortalezas`: fortalezas normalizadas.
- `desconocidos`, `originales`, `evidencias`: trazabilidad de términos y origen.
- `notas`, `grado`, `presupuesto_max_soles` (`float | None`, `None` si no se conoce o es abierto), `preferencia`, `region`, `preocupacion`, `exploratorio` (`bool`).

### Salida esperada del `Buscador` (`list[Carrera]`)
Debe devolver **de 1 a 3** instancias `Carrera` (o dicts válidos) con:
- `carrera_id`: identificador único presente en `repositorio`.
- `ranking`: enteros consecutivos empezando en `1` (`[1]`, `[1, 2]` o `[1, 2, 3]`).
- `puntaje`: `float >= 0` (finito; puntaje interno de afinidad, nunca interpretado como probabilidad de éxito).
- `datos_catalogo`: `dict` con los datos objetivos exactos del catálogo (nombre, tipo, área, `duracion_anios`, `pension_mensual_min_soles_ref`, `pension_mensual_max_soles_ref`, `requisitos`, `cursos_relacionados`, `salidas_laborales`, etc.). **El nodo `buscador` y el nodo `resultado` ejecutan `verificar_datos()` comparando `c.datos_catalogo == repositorio.obtener(ids)[c.carrera_id]` campo por campo.** Cualquier discrepancia lanza `ValueError` y bloquea la respuesta.
- `evidencias`: `list[str]` con los motivos verificables del código (p. ej. intereses o cursos coincidentes) usados por `Explicador` para redactar `por_que_tu`.

### Entrada y salida de `Orquestador.reaccionar` / `await Orquestador.areaccionar`
- Entrada: `(pregunta_id: "e1".."e8", texto_libre: str [1..1000])`.
- Salida normal: `{"frase": str, "etiquetas": list[str], "alerta_bienestar": False}`.
- Salida ante riesgo emocional: `{"estado": "apoyo", "mensaje": APOYO, "verificado": False, "llamadas": int}` (desde el grafo en `reaccionar` / `areaccionar`, o `{"frase": APOYO, "etiquetas": [], "alerta_bienestar": True}` si se llama directamente a `Entrevistador.reaccionar`).

---

## 3. Manejo de errores en la capa HTTP FastAPI (Rol A)

| Excepción / Estado devuelto | Causa típica | Respuesta recomendada del adaptador HTTP |
| --- | --- | --- |
| `resultado["estado"] == "apoyo"` | Señal de riesgo emocional detectada por `guardrails`, `analista` o `entrevistador` | HTTP `200` entregando `mensaje` de apoyo; Frontend debe mostrar flujo de contención y detener orientación. |
| `ValidationError` / `ValueError` | Entrada inválida, texto con PII (`+51`, `@`, DNI, correo), prompt injection o `datos_catalogo` inconsistente | HTTP `400` o `422` con mensaje genérico controlado (nunca exponer entrada cruda ni trazas internas). |
| `ErrorOrientacion` | Tiempo global agotado, cancelación o fallo incluso del respaldo local | HTTP `503` con mensaje seguro de reintento. |
| Falla temporal de proveedor externo (`LLMUnavailableError` interno) | Timeout o HTTP 429/5xx del LLM | El grafo activa automáticamente `Explicador.respaldo` verificado en `orientar` o reacción `NEUTRAL` en `Entrevistador`. |

---

## 4. Ejemplo mínimo de invocación desde FastAPI (Rol A)

```python
from app.orquestador import Orquestador

orquestador = Orquestador(
    analista=analista_rol_a,
    buscador=buscador_rol_a,
    explicador=explicador,
    verificador=verificador,
    repositorio=catalogo_csv_rol_a,
)

# En ruta async def post_orientar(payload: dict):
resultado = await orquestador.aorientar(payload)

# En ruta async def post_reaccion(pregunta_id: str, texto_libre: str):
reaccion = await orquestador.areaccionar(pregunta_id, texto_libre)
```
