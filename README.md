<div align="center">

<img src="frontend/src/assets/TuRumbo.png" alt="TuRumbo — Encuentra tu camino" width="760" />

# TuRumbo — Encuentra tu camino

**Orientación vocacional conversacional con IA agéntica, explicable y conectada con el contexto académico y económico de cada estudiante.**

[![HACK[CIS] UNI 2026](https://img.shields.io/badge/HACK%5BCIS%5D%20UNI%202026-IA%20%26%20Educaci%C3%B3n%20%C2%B7%20Manantial-FF6B1A?style=for-the-badge)](https://turumbo-edu.vercel.app)
[![Demo en vivo](https://img.shields.io/badge/Probar%20en%20vivo-turumbo--edu.vercel.app-43289F?style=for-the-badge)](https://turumbo-edu.vercel.app)
[![Python 3.11](https://img.shields.io/badge/Python-3.11-1E1B4B?style=flat-square&logo=python&logoColor=white)](backend/requirements-lock.txt)
[![React + Vite](https://img.shields.io/badge/React%20%2B%20Vite-Frontend-43289F?style=flat-square&logo=react&logoColor=white)](frontend/package.json)
[![LangGraph + Groq](https://img.shields.io/badge/LangGraph%20%2B%20Groq-GPT--OSS%20120B%2F20B-FF6B1A?style=flat-square)](docs/proveedores-ia.md)

**Equipo: Debí tirar más tokens** · **Track IA y Educación — Manantial**

### [Probar TuRumbo directamente en la web: https://turumbo-edu.vercel.app](https://turumbo-edu.vercel.app)

*No necesitas instalar dependencias, descargar datasets ni configurar API keys para evaluar la aplicación.*

</div>

---

> ### AVISO DE ACTUALIZACIÓN POSTERIOR AL CIERRE — AUTORIZADA POR LA ORGANIZACIÓN
>
> - **Fecha:** 2 de diciembre de 2026.
> - **Commit original entregado:** `43d5a909a370c33f0c1add804a1cbcc105eff371`.
> - **Alcance exacto:** la arquitectura multiagente en LangGraph y el backend híbrido (`hibrido_jurado`) ya formaban parte del sistema entregado antes del cierre (`43d5a90`). Con autorización expresa de la organización, este único commit posterior al cierre incorpora el modo **`hibrido_demo_abierto`** para que el jurado pueda conversar directamente con la IA generativa desde la interfaz web sin requerir contraseña.
> - **Integridad y límites conservados:** se mantienen sin cambios el frontend de `43d5a90`, el banco oficial de 11 preguntas, las recomendaciones fundamentadas exclusivamente en el catálogo Manantial, el respaldo determinista automático y los controles de consumo y seguridad (límites por IP, límite por sesión, presupuesto global, filtrado estricto de entrevista y bloqueo de inferencia externa para estudiantes reales). No se amplía el alcance funcional original del producto.
> - **Estado de despliegue:** en producción (`https://turumbo-edu.vercel.app` ↔ `https://turumbo.onrender.com`) la entrega base `43d5a90` ya opera con Manantial en modo `determinista`; tras publicar este parche validado localmente, la activación de `hibrido_demo_abierto` en Render se realiza únicamente configurando las variables autorizadas documentadas en la sección de despliegue.

---

## El problema que resolvemos

Al terminar 4.° y 5.° de secundaria en el Perú, decidir qué estudiar suele ser un proceso abrumador y poco acompañado:

- **Incertidumbre vocacional:** muchos adolescentes aún exploran qué les atrae y no traducen fácilmente sus intereses cotidianos en opciones formativas reales.
- **Información fragmentada:** requisitos de ingreso, duración, cursos relacionados y pensiones referenciales están dispersos y resultan difíciles de comparar en igualdad de condiciones.
- **Desconocimiento de rutas técnicas vs. universitarias:** los programas técnicos de menor duración o alternativas públicas suelen quedar invisibilizados frente a opciones universitarias tradicionales.
- **Restricciones económicas:** elegir sin considerar el presupuesto mensual del hogar genera frustración o abandono temprano.
- **Brecha con la familia:** madres, padres y tutores necesitan claridad para conversar en casa sin presionar ni decidir desde información incompleta.

## Nuestra solución: TuRumbo

**TuRumbo** transforma un formulario frío en una **entrevista vocacional conversacional guiada por Rumbo**, una mascota interactiva que escucha al estudiante en **11 pasos adaptativos** (`5` escenarios base, `2` preguntas de profundización según su área predominante y `4` preguntas sobre notas por curso, presupuesto mensual, preferencia de ruta y preocupación principal).

A partir de esa conversación, TuRumbo cruza intereses, fortalezas, realidad académica y contexto económico contra el catálogo autorizado de **Manantial (`40` carreras y programas técnicos)** para entregar hasta **tres caminos verificables**, con razones personalizadas, ficha comparativa completa y una **Vista para familia** lista para compartir por WhatsApp.

**TuRumbo no impone una carrera ni promete admisión o asequibilidad:** ofrece información clara y trazable para que el estudiante y su familia decidan con criterio.

## ¿Qué nos diferencia?

- **Arquitectura agéntica con LangGraph:** orquesta validación de seguridad, conversación, consolidación de perfil, búsqueda determinista, explicación y verificación dentro de un único grafo sin estado persistente oculto.
- **Comprensión natural en español juvenil (GPT-OSS + Groq):** en el modo híbrido autorizado, `openai/gpt-oss-120b` y `openai/gpt-oss-20b` interpretan frases cotidianas, jerga escolar y respuestas abiertas de los Bloques A y B, con respaldo automático en **OpenRouter** (`baidu/ernie-5.5-flash-preview:free`).
- **Entrevista adaptativa y continuidad real:** las preguntas 6 y 7 (Bloque B) se seleccionan dinámicamente según el área predominante del estudiante, manteniendo memoria del diálogo entre turnos.
- **Manejo de dudas y cambios de opinión:** si el estudiante pregunta qué significa una opción, Rumbo aclara y reformula sin repetir literalmente el texto ni perder el turno; si corrige o retira un interés, el perfil elimina ese rastro y respeta las negaciones explícitas (por ejemplo, *"todavía no sé programar"* nunca se convierte en habilidad atribuida).
- **Separación estricta entre IA generativa y ranking determinista:** el LLM **nunca** elige carreras ni calcula puntajes; el catálogo oficial de Manantial y el motor de afinidad (`Buscador`) permanecen 100 % en el backend.
- **Explicabilidad verificable:** cada recomendación muestra *por qué encaja contigo*, siguiente paso concreto, duración, requisitos, pensión referencial y salidas laborales comprobadas por el `Verificador`.
- **Contexto económico, notas y preocupación:** `presupuesto = 0` se reconoce como dato conocido (priorizando alternativas públicas/gratuitas) y la preocupación principal (`c4`) desempata costos o duración sin distorsionar intereses.
- **Familia y tutor en el mismo flujo:** genera un resumen familiar estructurado de 5 apartados compartible por WhatsApp y un **Panel del tutor** para revisar 10 perfiles ficticios de referencia.
- **Respaldo determinista y recuperación ante fallos:** si el proveedor externo falla o agota cuota, TuRumbo retiene de forma segura el borrador abierto del estudiante (*Reintentar envío*) o conmuta a respuestas deterministas locales sin cortar el recorrido.

---

## Conoce TuRumbo

> **Nota sobre las capturas:** en cumplimiento estricto de las restricciones de redistribución de Manantial, las imágenes almacenadas en `docs/images/` fueron capturadas ejecutando la aplicación real sobre el **catálogo sintético independiente autorizado (`SYN-*`)** con inferencia Groq real. Por la misma razón no se incluyen capturas estáticas del **Panel del tutor (`P01–P10`)** ni de los registros originales de Manantial (`C01–C40`), los cuales operan protegidos mediante Secret Files en el servidor y pueden explorarse directamente en la aplicación pública.

<table>
  <tr>
    <td width="50%">
      <img src="docs/images/01-pantalla-principal.png" alt="Pantalla principal de TuRumbo" />
      <p align="center"><strong>1. Pantalla principal</strong><br />Identidad visual de TuRumbo con acceso directo a la entrevista, botón de apoyo emocional (Línea 113) y Panel del tutor.</p>
    </td>
    <td width="50%">
      <img src="docs/images/02-entrevista-rumbo.png" alt="Entrevista conversacional con Rumbo aclarando dudas" />
      <p align="center"><strong>2. Entrevista con Rumbo y reformulación abierta</strong><br />Ante una duda del estudiante, Rumbo explica el escenario con ejemplos claros y reformula la pregunta sin avanzar a la fuerza.</p>
    </td>
  </tr>
  <tr>
    <td width="50%">
      <img src="docs/images/03-respuesta-natural.png" alt="Interpretación de respuesta natural y continuidad" />
      <p align="center"><strong>3. Comprensión de respuesta natural y continuidad</strong><br />Groq interpreta hobbies expresados con palabras propias, reacciona con contexto y avanza conservando únicamente intereses validados.</p>
    </td>
    <td width="50%">
      <img src="docs/images/04-recomendaciones-carreras.png" alt="Resultados comparativos de orientación vocacional" />
      <p align="center"><strong>4. Resultados y comparación de alternativas</strong><br />Presenta hasta tres opciones verificadas lado a lado con fundamento trazable, duración, pensión referencial, requisitos y salidas laborales.</p>
    </td>
  </tr>
  <tr>
    <td colspan="2" align="center">
      <img src="docs/images/05-vista-familia.png" alt="Vista para familia y botón compartir por WhatsApp" width="680" />
      <p align="center"><strong>5. Vista para familia y botón Compartir por WhatsApp</strong><br />Sintetiza intereses, opciones sugeridas, consideración económica y pautas de conversación en casa sin tecnicismos.</p>
    </td>
  </tr>
</table>

### [Evalúa la versión pública con Manantial en vivo: https://turumbo-edu.vercel.app](https://turumbo-edu.vercel.app)

---

## Impacto educativo y escalabilidad

- **A quién beneficia:** estudiantes de 4.° y 5.° de secundaria que inician su exploración vocacional, familias que requieren información comprensible sobre inversión y duración, y tutores escolares que acompañan decisiones grupales.
- **Adopción en instituciones educativas:** la interfaz `RepositorioCatalogo` y `Buscador` permite reemplazar o ampliar fuentes CSV estructuradas sin reescribir la capa conversacional ni perder trazabilidad.
- **Separación entre evidencia verificada e impacto esperado:**
  - *Comprobado en el prototipo:* flujo completo de 11 preguntas, continuidad conversacional con Groq y respaldo determinista, control de riesgo (`Línea 113`), bloqueo de datos personales y recomendaciones consistentes sobre `40` opciones y `10` perfiles ficticios.
  - *Impacto esperado a futuro:* mejorar la claridad con que estudiantes y familias comparan opciones técnicas y universitarias, sujeto a validación pedagógica longitudinal en colegios.

---

## Arquitectura y funcionamiento técnico

`SesionConversacion` mantiene en memoria efímera el turno activo de la entrevista. Cuando la entrada requiere reacción o al concluir los 11 pasos, invoca el `Orquestador`, cuyo flujo de ejecución es un único **`StateGraph` de LangGraph** sin checkpoints persistentes.

```mermaid
flowchart TD
    inicio([Inicio]) --> validacion
    validacion --> guardrails
    guardrails -->|Riesgo| apoyo
    guardrails -->|Continuar| enrutamiento
    enrutamiento -->|Reacción| entrevistador
    enrutamiento -->|Orientación| analista
    entrevistador -->|Riesgo| apoyo
    entrevistador -->|Respuesta| resultado
    analista -->|Riesgo| apoyo
    analista -->|Perfil validado| buscador
    buscador --> explicador
    explicador --> verificador
    verificador -->|Aprobado dentro del plazo| resultado
    verificador -->|Presupuesto disponible y menos de dos correcciones| correccion
    correccion --> explicador
    verificador -->|Límite alcanzado o presupuesto agotado| respaldo
    respaldo --> resultado
    resultado --> fin([Fin])
    apoyo --> fin
```

### Agentes y aislamiento de inferencia en el modo híbrido

| Agente | Responsabilidad | Inferencia en `hibrido_demo_abierto` |
| --- | --- | --- |
| **Entrevistador** | Reacciona a texto libre de Bloques A/B, resuelve dudas, reformula y captura cambios de opinión dentro del vocabulario autorizado. | **Externa acotada** (`openai/gpt-oss-120b` en Groq; respaldo OpenRouter) recibiendo únicamente contexto filtrado de entrevista ficticia. |
| **Analista** | Consolida escenarios, retiros de opinión y Bloque C (notas, presupuesto, preferencia y preocupación) en un `Perfil` normalizado. | **Determinista** para opciones, retiros y Bloque C; **externa acotada** (`openai/gpt-oss-20b`) solo si `/api/orientar` recibe texto libre autorizado. |
| **Buscador** | Consulta el catálogo autorizado y calcula afinidad, cobertura y desempate por preocupación (`c4`). | **100 % local y determinista** en backend (el LLM nunca selecciona carreras). |
| **Explicador** | Genera *por qué encaja contigo*, siguiente paso y la síntesis familiar en 5 apartados. | **100 % local** en modo híbrido (`autorizar_envio=False`); plantillas auditadas sin cifras inventadas. |
| **Verificador** | Comprueba consistencia de IDs, cifras, prohibición de habilidades inventadas, intereses retirados y lenguaje seguro. | **100 % local** en modo híbrido (`autorizar_envio=False`). |

### Grounding, seguridad y manejo de errores

- **Filtrado estricto hacia proveedores externos (`_filtrar_contexto_entrevista_hibrida`):** solo viajan los campos mínimos de entrevista de Bloques A y B. El catálogo completo de Manantial (`C01–C40`), los perfiles `P01–P10`, las notas escolares, el presupuesto, el ranking y las explicaciones nunca salen del backend.
- **Compuertas fail-closed del modo abierto (`hibrido_demo_abierto`):** exige autorización expresa simultánea (`TURUMBO_DEMO_SIN_TOKEN_AUTORIZADA=true`, `LLM_EXTERNAL_APPROVED=true`, `TURUMBO_HIBRIDO_CAMPOS_AUTORIZADOS=solo_entrevista_ficticia`, `LLM_STUDENT_PRODUCTION_APPROVED=false`, `LANGSMITH_TRACING=false`). Sin estas variables, el servicio falla en cerrado y no habilita inferencia externa para estudiantes reales.
- **Protección transparente sin contraseña (`_ControlAccesoHibrido`):** aplica límites de frecuencia por IP (`TURUMBO_JURADO_RPM`, respetando `CF-Connecting-IP` / `X-Forwarded-For`), tope por sesión (`TURUMBO_JURADO_MAX_SESSION_CALLS`) y presupuesto global (`TURUMBO_JURADO_MAX_GLOBAL_CALLS`), con degradación silenciosa a modo determinista local al agotarse.
- **Guardrails de bienestar y PII:** bloqueo de datos personales (correos, teléfonos `+51`, `@handles`, documentos, intentos de inyección) con HTTP `422`, y detección inmediata de señales de riesgo con derivación prioritaria a **Línea 113** (`estado: apoyo`, HTTP `200`).
- **Tolerancia a fallos de proveedor:** ante caída de Groq, conmuta a OpenRouter (`baidu/ernie-5.5-flash-preview:free`); si ambos fallan en entrada libre, conserva el texto en `entrada_retenida` con botón **Reintentar envío** o avanza con respaldo determinista sin perder opciones marcadas.

### Stack tecnológico y arquitectura de despliegue

| Capa | Tecnología y función | Alojamiento |
| --- | --- | --- |
| **Frontend** | React 19, Vite 8, CSS responsivo, animaciones de Rumbo | **Vercel** (`https://turumbo-edu.vercel.app`, rama `main`, raíz `frontend/`) |
| **Backend API** | Python 3.11, FastAPI, Pydantic, Pandas, Uvicorn | **Render** (`https://turumbo.onrender.com`, rama `main`) |
| **Orquestación IA** | LangGraph (`StateGraph`), cliente OpenAI compatible (Groq / OpenRouter / Ollama) | Backend en Render |
| **Datos protegidos** | `manantial-carreras.csv` (`C01–C40`) y `manantial-perfiles.csv` (`P01–P10`) | **Render Secret Files** en `/etc/secrets` (`HTTP 404` en rutas estáticas) |

---

## Evidencia técnica

Resultados verificados directamente sobre la preparación final en `D:\PROJECTS\TuRumbo-DemoDay`:

| Comprobación | Resultado observado | Alcance |
| --- | --- | --- |
| **Regresión completa con CSV locales de Manantial** | **`666 passed, 10 skipped`** (`61.89 s`, `0` fallos) | Suite integral backend; las `10` omitidas corresponden únicamente a perfiles sin preguntas en `test_aclaraciones_reales.py`. |
| **Frontend lint y build** | **`eslint` 0 errores · `vite build` 52 módulos (`429 ms`)** | Sin cambios respecto a `43d5a90`; sin secretos en bundle ni variables `VITE_*`. |
| **Dependencias y auditoría de secretos** | **`pip check` limpio · `auditar_secretos.py` satisfactorio** | `227` archivos locales y `1025` objetos alcanzables auditados sin hallazgos; `git diff --check` limpio. |
| **Entrevista E2E de 11 preguntas con Groq real en navegador (`hibrido_demo_abierto`)** | **`0` errores de consola · `0` HTTP `4xx/5xx`** | Validado inicio sin contraseña, duda + reformulación (`a1`), continuidad (`a2`), fallo real HTTP `400` de Groq con retención `entrada_retenida` + `Reintentar envío` y cambio de opinión (`a3`), texto libre + opción (`a4`), Bloque B (`b1_salud`, `b2_salud`) y Bloque C (`c1..c4`) locales, recomendaciones reales de Manantial y `Vista para familia`. |
| **Trazabilidad en registros y cabeceras HTTP** | **`X-TuRumbo-IA-Modo: hibrido_demo_abierto` · `X-TuRumbo-IA-Origen: llm` / `respaldo` / `determinista`** | Confirmado en cabeceras HTTP y log de backend (`tokens=1706..1998` en Groq durante `a1..a4` y `tokens=0` en `a5`, Bloques B/C y `orientar`). |

> **Aclaración metodológica:** estas pruebas validan el funcionamiento técnico, la integridad de contratos, el grounding estructural y los controles de seguridad del prototipo. No constituyen una validación clínica o estadística de precisión vocacional ni garantizan latencias de proveedores gratuitos externos. Asimismo, la activación remota en Render de `hibrido_demo_abierto` se verifica después de configurar sus variables tras el push de este cambio.

---

## Instalación y ejecución local

**Requisitos verificados:** Python `3.11`, Node `20.20.0`, npm `10.8.2`.

### 1. Clonar e instalar desde `main`

```powershell
git clone --branch main https://github.com/FrankDaniel-322/TuRumbo.git
Set-Location TuRumbo
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-lock.txt
Push-Location frontend
npm ci
Pop-Location
```

### 2. Modos de ejecución disponibles

| Modo (`TURUMBO_MODO_IA` / `-Modo`) | Banco y catálogo | Uso de IA externa | Requisitos locales |
| --- | --- | --- | --- |
| `sintetico` | `8` preguntas y carreras `SYN-*` | Sin llamadas LLM | Ninguno (ideal sin CSV ni API keys) |
| `determinista` | `11` preguntas definitivas + Manantial | Sin llamadas LLM | CSV autorizados en `data/` (ver [data/README.md](data/README.md)) |
| `groq` (`externo_sintetico`) | `8` preguntas y catálogo `SYN-*` | Groq `120B/20B` + OpenRouter | `backend/.env` con `GROQ_API_KEY` |
| `hibrido_demo_abierto` | `11` preguntas + Manantial local | Groq `120B/20B` solo en Bloques A/B | CSV en `data/`, `backend/.env` y autorización expresa |
| `hibrido_jurado` | `11` preguntas + Manantial local | Groq `120B/20B` con cabecera `X-TuRumbo-Jurado-Token` | Igual al anterior + token `>= 16` caracteres |

### 3. Comandos rápidos (PowerShell)

**Demo independiente sin credenciales ni CSV:**
```powershell
# Terminal 1
.\scripts\iniciar-producto.ps1 -Servicio backend -Modo sintetico
# Terminal 2
.\scripts\iniciar-producto.ps1 -Servicio frontend
```

**Manantial determinista local (`11` preguntas) o modo híbrido abierto (`hibrido_demo_abierto`):**
```powershell
# Opción A: Manantial determinista local mediante script
.\scripts\iniciar-producto.ps1 -Servicio backend -Modo determinista

# Opción B: Modo híbrido abierto local con Groq + Manantial (Terminal 1)
Push-Location backend
$env:TURUMBO_DATOS_DIR = (Resolve-Path ..\data)
$env:TURUMBO_CATALOGO_SINTETICO = 'false'
$env:TURUMBO_MODO_IA = 'hibrido_demo_abierto'
$env:TURUMBO_DEMO_SIN_TOKEN_AUTORIZADA = 'true'
$env:LLM_EXTERNAL_APPROVED = 'true'
$env:LLM_OPERATION_MODE = 'demo_controlada'
$env:TURUMBO_HIBRIDO_CAMPOS_AUTORIZADOS = 'solo_entrevista_ficticia'
$env:LLM_STUDENT_PRODUCTION_APPROVED = 'false'
$env:LANGSMITH_TRACING = 'false'
..\.venv\Scripts\python.exe -m uvicorn app.api_integracion:crear_api --factory --host 127.0.0.1 --port 8000
Pop-Location
```

**Pruebas y verificación local:**
```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests -q
.\.venv\Scripts\python.exe -m pip check
Push-Location frontend; npm run lint; npm run build; Pop-Location
.\.venv\Scripts\python.exe backend/scripts/auditar_secretos.py
```

### Documentación adicional

- [Despliegue en Render y Vercel](docs/despliegue.md) · [Contrato HTTP y frontend](docs/api-rol-a.md)
- [Arquitectura de integración](docs/ejecucion-producto-integrado.md) · [Proveedores y restricciones IA](docs/proveedores-ia.md)
- [Grounding y laboratorio conversacional](docs/grounding-y-chat-interactivo.md) · [Pesos del puntaje](docs/pesos-del-puntaje.md)
- [Prompts configurables en Studio](docs/prompts-studio.md) · [Informe de QA frontend](docs/qa-cierre-frontend.md)

---

## Equipo y trabajo futuro

**Equipo: Debí tirar más tokens** — **HACK[CIS] UNI 2026** (Track IA y Educación, patrocinado por **Manantial**):

- **Frank Daniel Chuctaya Quispe** — Arquitectura agéntica en LangGraph, calidad conversacional, grounding, integración de proveedores (Groq / OpenRouter), despliegue e integración final.
- **David Adrian Lucano Nieves** — Motor determinista de afinidad (`Buscador`), desempate por preocupación, endpoints de API, aclaraciones opcionales y pruebas de integridad sobre el catálogo.
- **Mario Alca** — Desarrollo frontend en React + Vite, interfaz conversacional, animaciones dinámicas de la mascota Rumbo, panel de tutor y diseño responsivo.
- **Producto, UX/UI y QA** — Diseño de la experiencia vocacional, guion educativo, validación cualitativa de interacciones y aseguramiento de calidad.

### Trabajo futuro (no incluido en el MVP actual)

- Validación pedagógica longitudinal en campo junto a orientadores educativos y estudiantes reales (habilitando inferencia externa solo tras aprobación y privacidad institucional).
- Incorporación verificada de nuevas instituciones, becas vigentes y mallas curriculares bajo convenios explícitos de redistribución.
- Analítica agregada anónima para tutores escolares y mejora continua de accesibilidad web.
