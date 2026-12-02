param(
    [ValidateSet('backend', 'frontend')][string]$Servicio = 'backend',
    [ValidateSet('determinista', 'sintetico', 'groq')][string]$Modo = 'determinista',
    [int]$PuertoApi = 8000,
    [int]$PuertoWeb = 5173,
    [string]$DirectorioDatos = '',
    [string]$ArchivoEnv = '',
    [string]$Python = ''
)
$ErrorActionPreference = 'Stop'
$raizProducto = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $raizProducto
if ($Servicio -eq 'frontend') {
    $env:VITE_API_BASE_URL = "http://127.0.0.1:$PuertoApi"
    $env:VITE_USE_MOCKS = 'false'
    $env:VITE_HYBRID_FALLBACK = 'false'
    $env:VITE_OFRECER_ACLARACION = 'true'
    Set-Location -LiteralPath (Join-Path $raizProducto 'frontend')
    npm run dev -- --host 127.0.0.1 --port $PuertoWeb --strictPort
    exit $LASTEXITCODE
}
if (-not $Python) { $Python = Join-Path $raizProducto '.venv\Scripts\python.exe' }
if (-not (Test-Path -LiteralPath $Python)) { throw 'Instala el entorno Python o indica -Python con su ejecutable.' }
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:LANGSMITH_TRACING = 'false'
$env:LANGCHAIN_TRACING_V2 = 'false'
$env:TURUMBO_CORS_ORIGENES = "http://127.0.0.1:$PuertoWeb,http://localhost:$PuertoWeb"
$env:TURUMBO_DATOS_DIR = if ($DirectorioDatos) { $DirectorioDatos } else { Join-Path $raizProducto 'data' }
$env:TURUMBO_ENV_FILE = if ($ArchivoEnv) { $ArchivoEnv } else { Join-Path $raizProducto 'backend\.env' }
$env:TURUMBO_CATALOGO_SINTETICO = if ($Modo -eq 'sintetico') { 'true' } else { 'false' }
$env:TURUMBO_MODO_IA = if ($Modo -eq 'groq') { 'externo_sintetico' } else { 'determinista' }
$env:TURUMBO_BANCO_PREGUNTAS = Join-Path $raizProducto $(if ($Modo -eq 'determinista') { 'backend\fixtures\banco-turumbo.json' } else { 'backend\fixtures\banco-evaluacion-sintetico.json' })
$env:LLM_OPERATION_MODE = 'pruebas_sinteticas'
$env:LLM_STUDENT_PRODUCTION_APPROVED = 'false'
$env:LLM_EXTERNAL_APPROVED = if ($Modo -eq 'groq') { 'true' } else { 'false' }
if ($Modo -eq 'groq') {
    $env:LLM_PROVIDER = 'groq'
    $env:LLM_FALLBACK_PROVIDER = 'openrouter'
    $env:LLM_FALLBACK_MODEL = 'baidu/ernie-5.5-flash-preview:free'
    $env:LLM_MODEL_CAPABILITIES = '{"openai/gpt-oss-120b":{"reasoning_effort":"low"},"openai/gpt-oss-20b":{"reasoning_effort":"low"}}'
    $env:LLM_APPROVED_MODELS = '{"groq":["openai/gpt-oss-120b","openai/gpt-oss-20b"]}'
    $env:LLM_MAX_OUTPUT_TOKENS = '1500'
    foreach ($agente in 'ENTREVISTADOR','ANALISTA','EXPLICADOR','VERIFICADOR') {
        [Environment]::SetEnvironmentVariable("LLM_${agente}_PROVIDER", 'groq', 'Process')
        $modeloAgente = if ($agente -in 'ENTREVISTADOR','EXPLICADOR') { 'openai/gpt-oss-120b' } else { 'openai/gpt-oss-20b' }
        [Environment]::SetEnvironmentVariable("LLM_${agente}_MODEL", $modeloAgente, 'Process')
        [Environment]::SetEnvironmentVariable("LLM_${agente}_FALLBACK_PROVIDER", '', 'Process')
    }
}
& $Python -m uvicorn app.api_integracion:crear_api --factory --app-dir backend --host 127.0.0.1 --port $PuertoApi
exit $LASTEXITCODE
