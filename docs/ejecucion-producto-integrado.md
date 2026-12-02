# Ejecutar y verificar la integración del producto

La rama `feature/integracion-final` une los commits publicados del backend y del
frontend. La integración es provisional mientras sus ramas de origen sigan en
trabajo. No implica una fusión a `main`.

## Instalación desde un checkout limpio (PowerShell, Python 3.11 y Node)

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-lock.txt
Push-Location frontend
npm ci
npm run build
npm run lint
Pop-Location
.\.venv\Scripts\python.exe -m pytest backend/tests -q
```

Las comprobaciones que requieren CSV autorizados se omiten cuando no están
presentes. Las pruebas sintéticas no necesitan claves privadas ni hacen llamadas
reales a proveedores. No es necesario crear un `.env` para ellas.

## Dos terminales para iniciar el producto

Desde la raíz del checkout, iniciar primero el backend y después Vite. El script
no modifica archivos `.env`, no descarga modelos, no inicia servicios cloud y no
mata procesos. Usar `Ctrl+C` para detener cada terminal.

### Catálogo Manantial: 11 preguntas, ejecución determinista local

Colocar los CSV autorizados en `data/` o indicar una carpeta local externa al
checkout. Nunca copiarlos al historial de Git.

```powershell
# Terminal 1 (8000 por defecto)
.\scripts\iniciar-producto.ps1 -Servicio backend -Modo determinista
# Worktree sin duplicar los CSV:
# .\scripts\iniciar-producto.ps1 -Servicio backend -Modo determinista -DirectorioDatos ..\TuRumbo\data

# Terminal 2 (5173 por defecto)
.\scripts\iniciar-producto.ps1 -Servicio frontend
```

### Demo independiente sin CSV ni credenciales

```powershell
# Terminal 1: catálogo y preguntas sintéticos; no hay inferencia LLM
.\scripts\iniciar-producto.ps1 -Servicio backend -Modo sintetico
# Terminal 2
.\scripts\iniciar-producto.ps1 -Servicio frontend
```

Esta demo utiliza el mismo Buscador y grafo, con agentes deterministas. Sus
carreras `LAB-*` son ficticias e independientes; no son recomendaciones de
Manantial. No utiliza los mocks del frontend.

### Groq: exclusivamente banco y catálogo sintéticos independientes

Las credenciales permanecen en `backend/.env`, ignorado por Git. Puede indicarse
un `.env` externo al worktree sin copiarlo. `-Modo groq` habilita explícitamente
llamadas a Groq en ese proceso y mantiene bloqueados estudiantes reales y tracing.
Utilizar exclusivamente respuestas inventadas e independientes en este recorrido.

```powershell
# Terminal 1
.\scripts\iniciar-producto.ps1 -Servicio backend -Modo groq
# O conservar el almacén local original:
# .\scripts\iniciar-producto.ps1 -Servicio backend -Modo groq -ArchivoEnv ..\TuRumbo\backend\.env
# Terminal 2
.\scripts\iniciar-producto.ps1 -Servicio frontend
```

Entrevistador/Analista utilizan `openai/gpt-oss-120b`; Explicador/Verificador,
`qwen/qwen3.8-27b`, mediante Groq. El Buscador sigue siendo determinista. No se
habilitan OpenAI ni OpenRouter en estos comandos. Respetar las cuotas de la cuenta;
si el proveedor rechaza una llamada, comprobar el origen de respaldo.

No transmitir el banco definitivo, CSV, sus derivados restringidos ni entradas de
estudiantes a Groq. El servidor rechaza combinar un banco definitivo con este modo.

## Puertos y diagnóstico

```powershell
# Ejemplo aislado; usar los mismos parámetros en ambas terminales
.\scripts\iniciar-producto.ps1 -Servicio backend -PuertoApi 8010 -PuertoWeb 5175 -DirectorioDatos ..\TuRumbo\data
.\scripts\iniciar-producto.ps1 -Servicio frontend -PuertoApi 8010 -PuertoWeb 5175
Invoke-RestMethod http://127.0.0.1:8010/api/salud
```

La URL de la app es `http://127.0.0.1:5175` en ese ejemplo; Swagger está en
`http://127.0.0.1:8010/docs`. El script ajusta CORS a ambos nombres locales y fija
`VITE_API_BASE_URL`, `VITE_USE_MOCKS=false`, `VITE_HYBRID_FALLBACK=false` y
`VITE_OFRECER_ACLARACION=true` en el proceso de Vite. Un puerto ocupado produce
un error; elegir otro, sin detener servicios ajenos.

La fábrica `app.api_integracion:crear_api` reutiliza los handlers de `app.main`,
`SesionConversacion`, `SesionAclaracion` y el `Orquestador` LangGraph existente.
Las rutas y validadores conservan su contrato; no hay otro orquestador.

Cabeceras `X-TuRumbo-IA-Modo` y `X-TuRumbo-IA-Origen` identifican ejecución
`determinista`, `llm`, `llm_sanitizado` o `respaldo`. Un resultado verificado no
implica que todas sus frases hayan sido redactadas por un LLM. `/api/tutor` está
disponible con los perfiles locales; se deshabilita en la demo independiente.

## Verificación de entrega

- El frontend debe seguir `siguiente_pregunta.id` y `progreso.total` del servidor.
- Las notas y omisiones se envían al turno de la sesión; no se inventan notas.
- Tras `lista_para_orientar`, llamar al endpoint `/api/conversaciones/{id}/orientar`.
- Las aclaraciones de una sesión usan `/api/conversaciones/{id}/aclaraciones`.
- Diferenciar catálogo sintético, mocks offline y catálogo Manantial en la interfaz.
- Verificar errores 409/410/422/503 y evitar reintentos automáticos de POST.
- Ejecutar `backend/scripts/auditar_secretos.py` antes de publicar cada avance.

## Resultado de la validación integrada

Bases de la validación inicial (resultados históricos de `94bda77`):

- Backend: `9336cccf98c57040d48f38f4fcfa66004dd6e777`.
- Frontend: `e363d5f9f37b80245dfcde0503c4c90b80f79db1`.
- Entorno comprobado: Python 3.11, Node 20.20.0, npm 10.8.2.

Comprobaciones aprobadas:

- `npm ci`, `npm run build`, `npm run lint` y `pip check`.
- Suite sin archivos privados en el worktree: **417 aprobadas, 186 omitidas**.
- Suite leyendo los CSV autorizados desde su carpeta local original, sin copiarlos:
  **593 aprobadas, 10 omitidas**. Las omisiones corresponden a casos locales sin
  la ambigüedad que requiere su prueba. Se añadieron cuatro regresiones de arranque.
- **26 comprobaciones HTTP locales**: salud, CORS, 11 preguntas, bloque B dinámico,
  notas, presupuesto cero, orientación, omisión de aclaración, 409/410/422, apoyo,
  panel de tutor y exactitud contra el catálogo para los diez perfiles locales.
- Respuestas válidas a **tres aclaraciones consecutivas**, con límite respetado,
  sin preguntas repetidas y resultados verificados.
- Navegador, recorrido A: 11 preguntas del banco definitivo, duda conceptual sin
  avanzar, notas y “No sé”, presupuesto cero, preferencia y orientación final.
  Error 422 seguro, recuperación de sesión y apoyo comprobados en otra sesión.
- Navegador, recorrido B: banco independiente de ocho preguntas, texto inventado,
  cambio de opinión, omisiones, orientación final, aclaración respondida y otra
  omitida, y vista para familia. Se utilizó Groq real y ningún mock del frontend.
- Una orientación HTTP sintética observada respondió `origen: llm`, verificada,
  con tres caminos `LAB-*`, en aproximadamente 2.8 segundos. Es una observación
  funcional individual; no representa un benchmark ni una garantía de latencia.
- Sin errores de consola observados en los recorridos positivos A y B.

En A, todos los agentes operan en modo determinista. En B, el Entrevistador
interpreta y redacta con Groq; Analista consolida el perfil, Buscador calcula el
ranking, y Explicador/Verificador utilizan los clientes configurados. Las
omisiones, validaciones, aclaraciones y plantillas de respaldo siguen siendo
locales. La suite conserva los escenarios de correcciones limitadas, rechazo de
alucinaciones y respaldo. No se creó un nuevo orquestador.

El frontend muestra explícitamente “Catálogo sintético independiente” para los
resultados `LAB-*`. No se publican salidas de los perfiles de Manantial ni CSV.

### Límites y pendientes del equipo

- La pantalla del tutor de `370359f` ya consume `/api/tutor`: carga, error,
  reintento, vacío y diez perfiles locales verificados. En modo sintético muestra
  indisponibilidad sin reemplazarlos por datos de Manantial ni mocks.
- La actualización del frontend conserva el backend `9336ccc`. Las mejoras
  conversacionales posteriores y el laboratorio de desarrollo requieren una
  sincronización independiente. Consultar el [QA del cierre](qa-cierre-frontend.md).
- Juan debe completar la revisión visual y UX de la entrega.
- La cuota Groq puede producir respaldos durante ráfagas; no habilitar estudiantes
  reales ni sustituir el banco sintético por el definitivo en ese modo.
- La comprobación del navegador sobre Ollama no forma parte de estos dos recorridos.
- La integración corresponde a los SHA indicados. Si los integrantes siguen
  publicando cambios, volver a sincronizar y verificar antes de fusionar a `main`.

## Entrega y prueba personal

La base funcional `94bda77` fue aprobada. Consultar la [guía de cambio de modo](pruebas-manuales.md) para probar la aplicación sin interrumpir una sesión activa y el [guion técnico](guion-demostracion.md) para una demostración breve con personas inventadas. Las siguientes incorporaciones de frontend se sincronizarán y verificarán antes del merge definitivo.
