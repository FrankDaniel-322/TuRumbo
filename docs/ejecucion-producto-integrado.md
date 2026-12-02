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
# .\scripts\iniciar-producto.ps1 -Servicio backend -Modo determinista -DirectorioDatos D:\PROJECTS\TuRumbo\data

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
# .\scripts\iniciar-producto.ps1 -Servicio backend -Modo groq -ArchivoEnv D:\PROJECTS\TuRumbo\backend\.env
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
.\scripts\iniciar-producto.ps1 -Servicio backend -PuertoApi 8010 -PuertoWeb 5175 -DirectorioDatos D:\PROJECTS\TuRumbo\data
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
