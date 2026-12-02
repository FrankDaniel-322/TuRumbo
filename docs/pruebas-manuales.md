# Pruebas manuales y cambio de modo

La base aprobada es `94bda77`. Estos comandos reutilizan el arranque existente;
no cambian el orquestador, archivos `.env` ni componentes visuales. Ejecutarlos
desde la raíz del checkout con sus dependencias instaladas.

## Instancia de integración disponible

La aplicación de integración utiliza `http://127.0.0.1:5175` y la API,
`http://127.0.0.1:8010`. Las comprobaciones de documentación no reinician estos
servicios ni interactúan con una entrevista abierta.

## Comprobar el modo activo sin consumir inferencia

```powershell
$api = 'http://127.0.0.1:8010'
Invoke-RestMethod "$api/api/salud"
$respuesta = Invoke-WebRequest "$api/api/conversaciones" -Method Post -UseBasicParsing
$estado = $respuesta.Content | ConvertFrom-Json
[pscustomobject]@{
    Modo = ($respuesta.Headers['X-TuRumbo-IA-Modo'] -join ',')
    OrigenInicial = ($respuesta.Headers['X-TuRumbo-IA-Origen'] -join ',')
    Preguntas = $estado.progreso.total
    Demostracion = $estado.banco.demostracion
}
```

El segundo comando crea una sesión de diagnóstico independiente, sin llamar a un
LLM ni alterar la entrevista abierta en otra sesión.

| Configuración | Modo HTTP | Preguntas | Demostración |
| --- | --- | --- | --- |
| Manantial local | `determinista` | 11 | `False` |
| Groq independiente | `externo_sintetico` | 8 | `True` |
| Demo independiente sin claves | `determinista` | 8 | `True` |

`OrigenInicial=determinista` es normal al crear una sesión, incluso con Groq.
Para confirmar la generación de una respuesta, inspeccionar en la pestaña Red del
navegador las cabeceras de `POST /respuestas` o `POST /orientar`:

- `llm`: se utilizó generación LLM.
- `llm_sanitizado`: generación LLM con ajuste local de redacción.
- `determinista`: respuesta local sin inferencia.
- `respaldo`: se activó la respuesta segura ante error o rechazo.

Las aclaraciones posteriores se resuelven localmente. Un resultado verificado
no demuestra, por sí solo, que cada texto provenga de un LLM.

## Cambiar entre los dos recorridos

Cambiar solo cuando hayas terminado la entrevista actual. Detener la API con
`Ctrl+C` en su terminal. La API pierde sus sesiones al reiniciar; abrir después
una entrevista nueva. Vite puede seguir en el mismo puerto y apuntando a 8010.

### Manantial local: 11 preguntas y cero llamadas LLM

```powershell
# Terminal de la API; CSV autorizados en data/
.\scripts\iniciar-producto.ps1 -Servicio backend -Modo determinista -PuertoApi 8010 -PuertoWeb 5175

# Alternativa: otro checkout autorizado llamado TuRumbo junto a este worktree
# .\scripts\iniciar-producto.ps1 -Servicio backend -Modo determinista -PuertoApi 8010 -PuertoWeb 5175 -DirectorioDatos ..\TuRumbo\data
```

### Groq: inferencia real con banco y catálogo sintéticos independientes

```powershell
# Terminal de la API; credenciales locales en backend/.env
.\scripts\iniciar-producto.ps1 -Servicio backend -Modo groq -PuertoApi 8010 -PuertoWeb 5175

# Alternativa: usar el almacén local de otro checkout, sin copiar las claves
# .\scripts\iniciar-producto.ps1 -Servicio backend -Modo groq -PuertoApi 8010 -PuertoWeb 5175 -ArchivoEnv ..\TuRumbo\backend\.env
```

Solo introducir las respuestas inventadas del guion independiente. Este comando
habilita Groq explícitamente para ese proceso y conserva deshabilitados los
estudiantes reales y el tracing. No ejecutar benchmarks ni reintentos manuales
en ráfaga para demostrar el modo; comprobar las cabeceras de una respuesta basta.

### Frontend: iniciar una vez si todavía no está activo

```powershell
.\scripts\iniciar-producto.ps1 -Servicio frontend -PuertoApi 8010 -PuertoWeb 5175
```

El script fija `VITE_API_BASE_URL=http://127.0.0.1:8010`, `VITE_USE_MOCKS=false`,
`VITE_HYBRID_FALLBACK=false` y `VITE_OFRECER_ACLARACION=true`. No iniciar otra
instancia de Vite del mismo checkout: mantener la existente o cerrarla desde su
terminal antes de volver a iniciarla.

## Si la API fue iniciada en segundo plano

Usar este procedimiento únicamente al decidir cambiar de modo; no ejecutarlo
durante una entrevista. Primero verificar que la terminal está en el checkout
correcto. El bloque solo detiene una API que utilice su propio Python y el puerto
8010; ante otra configuración, falla sin detener procesos.

```powershell
$raizProducto = (Get-Location).ProviderPath
$idsApi = @(Get-NetTCPConnection -State Listen -LocalPort 8010 -ErrorAction Stop |
    Select-Object -ExpandProperty OwningProcess -Unique)
if ($idsApi.Count -ne 1) { throw 'No hay una única API identificable en 8010.' }
$procesoApi = Get-CimInstance Win32_Process -Filter ("ProcessId=" + $idsApi[0])
$pythonEsperado = Join-Path $raizProducto '.venv\Scripts\python.exe'
$procesoPadre = Get-CimInstance Win32_Process -Filter ("ProcessId=" + $procesoApi.ParentProcessId)
$comandosPython = "$($procesoApi.CommandLine)`n$($procesoPadre.CommandLine)"
if ($comandosPython.IndexOf($pythonEsperado, [StringComparison]::OrdinalIgnoreCase) -lt 0 -or
    $procesoApi.CommandLine -notmatch 'uvicorn\s+app\.api_integracion:crear_api' -or
    $procesoApi.CommandLine -notmatch '--port\s+8010(?:\s|$)') {
    throw 'El proceso no corresponde a la API esperada; no se detuvo.'
}
Stop-Process -Id $idsApi[0]
```

Después ejecutar el comando del nuevo modo en esa terminal y volver a comprobar
las cabeceras. No utilizar un PID fijo ni detener servidores de otros checkouts.

## Problemas esperables

- Puerto ocupado: conservar el servicio existente o elegir otros puertos y
  utilizar los mismos argumentos en API y frontend.
- Manantial ausente: obtener los archivos con autorización o usar `-Modo sintetico`;
  no reemplazarlos por datos inventados presentados como Manantial.
- Groq sin credencial o configuración válida: el arranque falla; configurar el
  `.env` local sin imprimir sus valores. La demo `sintetico` no necesita claves.
- Cuota o transporte Groq: puede activarse respaldo; identificarlo correctamente.
- Sesión caducada o reiniciada: iniciar una nueva entrevista.

Para instalación y validación automatizada, consultar el [README](../README.md)
y la [guía de ejecución integrada](ejecucion-producto-integrado.md).
