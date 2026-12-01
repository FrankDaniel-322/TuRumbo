# Componente de orientación de IA

Implementación modular del Rol B para Python 3.11. El flujo se puede ejecutar
localmente con un catálogo y un Buscador ficticios independientes. La API de
producción, el Buscador real y el frontend corresponden a otras áreas y aún
no están integrados. Los contratos siguientes continúan como **propuesta**.

## Ejecución reproducible desde la raíz

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-lock.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest backend/tests -v
$env:PYTHONPATH='backend'
.\.venv\Scripts\python.exe -m app.demo
.\.venv\Scripts\python.exe -m app.demo --repeticiones 10
```

El lock registra el entorno completo validado en Windows/Python 3.11.9,
incluidas las herramientas de pruebas. Para actualizar dependencias, usa
`backend/requirements-dev.txt`, valida la suite y regenera el lock dentro de
un entorno limpio. No instales paquetes globalmente. Si el lanzador no detecta
Python 3.11, usa su ruta de instalación explícita para crear `.venv`.
El instalador oficial de Windows está en
[Python 3.11.9](https://www.python.org/downloads/release/python-3119/).

Las pruebas y la demo no necesitan los CSV originales. La demo imprime una
entrada ficticia, perfil, carrera `DEMO-A`, textos, verificación, llamadas y
tiempos. El puntaje del Buscador simulado es ficticio; nunca representa una
probabilidad de éxito. La salida no debe usarse como recomendación real.

## Arquitectura implementada

```mermaid
flowchart TD
    E[Solicitud Pydantic] --> G[Validación y guardrails locales]
    G -->|riesgo| A[Flujo de apoyo]
    G --> AN[Analista determinista]
    AN -->|texto libre| EN[Entrevistador y cliente LLM compartido]
    EN -->|alerta| A
    EN --> AN
    AN --> B[Buscador inyectado del Rol A]
    B --> D[Comparación por ID, campo y valor con catálogo]
    D --> EX[Explicador: LLM autorizado o plantillas]
    EX --> V[Reglas locales y Verificador de tono opcional]
    V -->|rechazo, hasta dos correcciones| EX
    V -->|aprobado| R[Composición con datos objetivos separados]
    V -->|límite agotado| P[Respaldo determinista y validación local]
    P --> R
```

El catálogo se recibe como un mapa `carrera_id -> datos_catalogo` y se copia al
crear el orquestador. Los datos del Buscador deben coincidir exactamente con la
fuente para esa carrera; intercambiar una cifra entre carreras provoca rechazo.
Backend debe proporcionar un catálogo confiable y validar cualquier campo
derivado. Esta comprobación no calcula puntajes ni reemplaza su algoritmo.

## Integración propuesta

Los modelos ejecutables están en `backend/app/modelos.py`. `Solicitud` acepta
escenarios, intereses, fortalezas, notas AD/A/B/C, presupuesto, ciudad y
preocupación. El Analista acepta opciones aprobadas como mapa
`(pregunta_id, opcion_id) -> etiquetas` y regiones como mapa ciudad-región.
Las `etiquetas_extra` del navegador se ignoran; no son evidencia confiable.

El vocabulario se inyecta mediante `Vocabulario(intereses, fortalezas,
alias_aprobados)`. Normaliza espacios, tildes y mayúsculas, elimina duplicados y
conserva originales/desconocidos. No incorpora el vocabulario restringido ni
puentes extraídos de los CSV. Ninguna asociación de consumo de videojuegos,
música o videos con una profesión se aplica automáticamente. Las equivalencias
semánticas requieren aprobación del Rol A; `varias cosas` queda sin inferencia.

Presupuesto ausente, `no-se` y `1500+` producen `None` (el último no tiene máximo
conocido). Los rangos cerrados conservan su límite superior. `adaptar_perfil_csv`
convierte columnas locales de perfiles al esquema sin llamar a un LLM.

`Orquestador.orientar` devuelve `estado=apoyo` y ninguna recomendación ante
riesgo, o `estado=completado` con perfil, caminos, textos y métricas. Entradas
inválidas y catálogo inconsistente producen `ValueError`; el adaptador HTTP del
Rol A debe traducirlos a errores controlados sin exponer entradas, causas del
SDK ni datos sensibles. `ErrorOrientacion` indica que el respaldo tampoco fue
verificable. El frontend debe ofrecer apoyo y detener la orientación ante una
alerta; ese flujo visual aún no está implementado aquí.

## LLM y límites

`LLMConfig.from_env()` lee `backend/.env` sin sobrescribir el entorno.
`LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL` tienen prioridad sobre `OPENAI_*`.
`LLM_TIMEOUT_SECONDS` limita cada intento, `LLM_MAX_ATTEMPTS` permite de uno a
tres y `LLM_MAX_OUTPUT_TOKENS` limita la salida (600 por defecto).
El SDK tiene sus reintentos internos desactivados. Se reintentan fallos de red,
timeout, HTTP 408, 429 y 5xx; errores permanentes se propagan inmediatamente.
JSON malformado o esquema inválido no se rescatan como contenido válido.

El orquestador fija un presupuesto compartido de 30 segundos y seis llamadas
reales al transporte, incluyendo reintentos y texto libre del Analista.
El Explicador tiene un intento inicial y hasta dos correcciones. Al agotar un
límite entrega plantillas verificadas. El timeout se reduce al tiempo restante.
Las dependencias síncronas inyectadas deben respetar sus tiempos: Python no
interrumpe una función arbitraria bloqueada y la librería HTTP puede añadir un
pequeño margen al timeout. Para un límite duro de servidor, el Rol A debe usar
cancelación/aislamiento adecuado en su capa de ejecución.

Los agentes reutilizan el cliente suministrado. Las métricas son acumuladas por
cliente (`calls`, `retries`, `errors`, `tokens`, `latency_seconds`) y por flujo
(llamadas y tiempos por componente con reloj de alta resolución). No se
registran claves ni conversaciones. Los tokens solo se suman cuando el
proveedor reporta `usage`; un cero no demuestra consumo nulo si falta ese campo.
No hay streaming: el tiempo hasta primer token no se mide y queda `null`.

El Explicador y Verificador no envían contenido a un modelo sin
`autorizar_envio=True`. El Entrevistador requiere que la integración le inyecte
un cliente aprobado; con fallos de disponibilidad devuelve una reacción neutral.
Sus alertas detectadas por modelo también detienen el flujo. No hay llamadas
automáticas al importar módulos ni se configura un proveedor de producción.

## Protección y límites de la validación

Las cifras permanecen fuera del texto generado y los IDs deben coincidir en
orden y cantidad. Las reglas bloquean cifras, ciertos patrones de presión,
sesgos, diagnósticos, datos privados e instrucciones maliciosas. No se almacenan
conversaciones. Estas reglas y una revisión LLM opcional reducen errores;
no garantizan detectar toda paráfrasis, sesgo, dato personal o riesgo emocional.
Hace falta revisión de UX/QA, pruebas lingüísticas adicionales y aprobación del
flujo de apoyo antes de exponerlo a estudiantes. El prototipo no sustituye
orientación profesional ni atención de salud mental.

## Prueba opcional de proveedor autorizado

La demo siempre utiliza un Buscador ficticio, incluso con un LLM real. Para
probar **solo esos datos independientes**, configura `backend/.env` localmente
y ejecuta:

```powershell
$env:PYTHONPATH='backend'
.\.venv\Scripts\python.exe -m app.demo --proveedor-real-autorizado
```

Este parámetro implica autorización para las llamadas configuradas, que pueden
tener costo en proveedores externos. No lo uses con un proveedor sin aprobar.
Consulta `proveedores-ia.md`. Los CSV originales nunca son parte de esta demo.
