# TuRumbo

**Orientación vocacional conversacional, explicable y conectada con el contexto del estudiante.**

Elegir qué estudiar al terminar la secundaria implica comparar intereses, notas,
presupuesto y expectativas familiares con información que suele estar dispersa.
TuRumbo acompaña esa exploración mediante un chat con Rumbo, una mascota
interactiva, y presenta alternativas técnicas y universitarias con razones,
requisitos, duración, pensiones referenciales y una vista para conversar en familia.

## Producto implementado

El MVP integra **React/Vite + FastAPI + LangGraph** y un motor determinista de
recomendaciones. El frontend consume la API real, sigue preguntas e IDs dinámicos,
recoge alternativas o texto libre y permite omitir respuestas.

- Banco definitivo de **11 preguntas**: cinco base, dos adaptativas y cuatro de
  contexto académico, presupuesto, preferencia y preocupación.
- Hasta tres caminos verificados contra el catálogo; las alternativas sin
  evidencia suficiente se identifican como opciones para explorar.
- Entre cero y tres aclaraciones opcionales; cada respuesta válida actualiza el
  perfil y repite la búsqueda. El estudiante puede omitirlas.
- Manejo de dudas, cambios de opinión, estados de carga, errores y flujo de apoyo.
- Mascota, tarjetas comparables y vista para familia conectadas a respuestas reales.
- Panel de tutor conectado a `GET /api/tutor`, con carga, error, reintento y estado vacío.
  En el catálogo sintético permanece sin datos de Manantial ni fallback a mocks.

La versión consolidada en `main` integra el backend de IA conversacional, el motor determinista, el panel de tutor y el frontend en producción (`https://turumbo-edu.vercel.app` conectado a `https://turumbo.onrender.com`).

## Arquitectura realmente implementada

`SesionConversacion` conserva temporalmente el contexto entre peticiones y utiliza
el Entrevistador en cada turno. Al completar la entrevista llama al `Orquestador`
existente, cuyo único flujo de orientación es un **StateGraph de LangGraph**.
La reacción independiente de `/api/reaccion` también dispone de una ruta en ese grafo.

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

| Agente | Responsabilidad |
| --- | --- |
| Entrevistador | Reacciona, interpreta texto libre con vocabulario autorizado y mantiene la continuidad del diálogo. Conserva las preguntas e IDs canónicos. |
| Analista | Consolida respuestas, cambios de opinión y contexto en un perfil estructurado; valida y normaliza sin inventar información faltante. |
| Buscador | Consulta el catálogo y calcula el ranking mediante el motor determinista. El LLM no elige las carreras. |
| Explicador | Redacta razones por carrera usando hechos y evidencias trazables; dispone de una plantilla determinista. |
| Verificador | Contrasta IDs, cifras, evidencias, contradicciones y lenguaje. Las reglas locales siguen activas aunque se utilice revisión semántica LLM. |

El grounding separa hechos del catálogo, preferencias declaradas e inferencias.
Se permiten como máximo dos correcciones antes del respaldo, sujeto al presupuesto
de tiempo y llamadas. El respaldo se vuelve a verificar. La preocupación se usa
para explicaciones, apoyo y desempate final por costo o duración sin alterar puntajes.

Las sesiones HTTP son efímeras, acotadas por capacidad y caducidad. El grafo no
utiliza checkpoints persistentes. Las respuestas públicas excluyen el perfil
interno y las métricas de depuración.

## Stack tecnológico

| Área | Implementación |
| --- | --- |
| Interfaz | React, Vite, CSS y assets de Rumbo |
| API | Python 3.11, FastAPI, Pydantic, Uvicorn |
| Orquestación | LangGraph; prompts versionados en archivos `.txt` |
| Datos y ranking | Pandas, catálogo CSV autorizado y motor determinista |
| Inferencia | Cliente compatible con la API de OpenAI; Groq verificado sobre fixtures independientes; Ollama local disponible |
| Pruebas | pytest, pruebas HTTP, build/lint del frontend y recorridos reales de navegador |

LangGraph Studio permite visualizar los nodos y editar prompts experimentales con
`langgraph_nodes` y `langgraph_type: prompt`. Sus demos son sintéticas y simuladas;
guardar un prompt allí no cambia automáticamente los `.txt` de producción.
El trazado permanece deshabilitado con `LANGSMITH_TRACING=false`.

## Instalar desde un clon limpio

Entorno verificado: Python 3.11, Node 20.20.0 y npm 10.8.2. Desde PowerShell:

```powershell
# Mientras el PR siga en borrador, probar la rama integrada:
git clone --branch feature/integracion-final https://github.com/FrankDaniel-322/TuRumbo.git
Set-Location TuRumbo
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-lock.txt
Push-Location frontend
npm ci
Pop-Location
```

No se necesitan CSV privados ni claves para ejecutar la demo independiente.

## Ejecutar sin credenciales ni CSV

Abrir dos terminales en la raíz del repositorio:

```powershell
# Terminal 1: API con catálogo sintético y agentes deterministas
.\scripts\iniciar-producto.ps1 -Servicio backend -Modo sintetico
```

```powershell
# Terminal 2: React/Vite conectado a la API, sin mocks ni fallback híbrido
.\scripts\iniciar-producto.ps1 -Servicio frontend
```

Abrir [la aplicación](http://127.0.0.1:5173) y
[Swagger](http://127.0.0.1:8000/docs). La demo tiene ocho preguntas y carreras
ficticias `SYN-*`, identificadas como **catálogo sintético independiente**.
Utiliza el mismo grafo y Buscador; no representa recomendaciones de Manantial.

## Modos de ejecución y cambio de modo

| Valor de `-Modo` | Preguntas y catálogo | Inferencia |
| --- | --- | --- |
| `determinista` | 11 preguntas definitivas; Manantial local | Sin llamadas LLM |
| `sintetico` | Ocho preguntas y catálogo independientes | Sin llamadas LLM ni claves |
| `groq` | Ocho preguntas y catálogo independientes | Groq real, exclusivamente con respuestas inventadas |

Para Manantial, obtener los CSV autorizados según [data/README.md](data/README.md)
y colocarlos localmente en `data/`, sin añadirlos a Git:

```powershell
.\scripts\iniciar-producto.ps1 -Servicio backend -Modo determinista
```

Para Groq, crear `backend/.env` a partir de `backend/.env.example` y configurar la
credencial **solo con un editor local**. Con la autorización correspondiente:

```powershell
.\scripts\iniciar-producto.ps1 -Servicio backend -Modo groq
```

Ese comando configura Groq por agente, mantiene bloqueado el modo de estudiantes
reales y deshabilita las trazas. No habilita OpenAI; permite respaldo OpenRouter ERNIE gratuito si existe su clave.
Los modelos usados son `openai/gpt-oss-120b` para Entrevistador/Explicador y
`openai/gpt-oss-20b` para Analista/Verificador, servidos por Groq. El Analista
solo necesita interpretación LLM cuando el flujo requiere procesar texto libre;
la consolidación estructurada sigue en Python.

Para cambiar de modo, terminar la API con `Ctrl+C` en su terminal y ejecutar el
comando del nuevo modo **en el mismo puerto**. Vite puede permanecer abierto.
Iniciar una entrevista nueva: reiniciar la API elimina sus sesiones efímeras.
No detener procesos ajenos ni cambiar de modo durante una entrevista en curso.

La [guía de pruebas manuales y cambio de modo](docs/pruebas-manuales.md) incluye
los comandos del entorno aislado, la comprobación de cabeceras y el procedimiento
seguro si la API se inició en segundo plano. Los puertos son configurables mediante
`-PuertoApi` y `-PuertoWeb`; el script ajusta URL, CORS y las variables de Vite.

## Pruebas y evidencia

Resultados de la base funcional aprobada `94bda77`:

| Comprobación | Resultado |
| --- | --- |
| Suite con CSV autorizados disponibles localmente | 593 aprobadas, 10 omitidas |
| Suite sin archivos privados ni credenciales | 417 aprobadas, 186 omitidas por ausencia de datos locales |
| Frontend | Instalación, build y lint correctos |
| Dependencias Python | `pip check` correcto |
| HTTP | 26 comprobaciones; diez perfiles locales con datos exactos del catálogo |
| Aclaraciones | Tres respuestas consecutivas, sin repeticiones y con límite respetado |
| Navegador | Manantial local y Groq sintético completos, sin mocks; apoyo, recuperación de error, aclaraciones y vista familiar |

Regresión del cierre frontend `370359f`: **55 pruebas de API, tutor y arranque
aprobadas** con los CSV exclusivamente locales; build y lint correctos. En el
navegador se verificaron el tutor a 390 y 1280 px, carga/error/vacío/reintento,
los recorridos de 11 y ocho preguntas, bloqueo de doble envío y vista familiar.
La demo sintética mantuvo su etiqueta y no utilizó mocks. Estas comprobaciones
no consumieron inferencia externa. Véase el [informe de QA](docs/qa-cierre-frontend.md).

Son resultados funcionales del prototipo, no una medida de precisión vocacional
ni una garantía de latencia. Para repetir las comprobaciones sin proveedores:

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests -q
.\.venv\Scripts\python.exe -m pip check
Push-Location frontend
npm run build
npm run lint
Pop-Location
.\.venv\Scripts\python.exe backend/scripts/auditar_secretos.py
```

El [guion de demostración](docs/guion-demostracion.md) utiliza únicamente personas
e intereses inventados. La [validación integrada](docs/ejecucion-producto-integrado.md)
detalla el alcance de las comprobaciones.

## Datos, privacidad y límites

- Los dos CSV originales de Manantial y sus derivados restringidos no se
  redistribuyen. El catálogo local contiene 40 opciones y diez perfiles ficticios.
- Nunca enviar esos archivos, sus derivados restringidos, el banco definitivo ni
  datos de estudiantes a proveedores externos. Groq se reserva a fixtures
  independientes y respuestas inventadas; no anonimiza automáticamente texto libre.
- Las claves permanecen en un `.env` local ignorado. No se guardan en el frontend
  ni en variables `VITE_*`. Instalar dependencias no activa inferencia externa.
- Presupuesto cero es un dato conocido; información desconocida no equivale a
  afinidad cero. Los costos mostrados son referenciales, sin prometer asequibilidad.
- Las validaciones y el grounding reducen errores, pero no garantizan comprensión
  perfecta del lenguaje ni pertinencia vocacional. La herramienta orienta; la
  decisión se conversa con el estudiante, su familia y profesionales de apoyo.

## Limitaciones y alcance operativo

El producto integrado quedó consolidado y desplegado desde `main` sobre catálogo
sintético determinista en la nube. El laboratorio de desarrollo y las tablas/datos
derivados de Manantial no se incorporan sin permisos explícitos de redistribución.

Las cuotas y fallos del proveedor pueden activar respaldo determinista o retener
la entrada para reintento seguro. Las sesiones no sobreviven al reinicio del backend y el catálogo cubre únicamente
las fuentes autorizadas del reto. El uso externo con estudiantes reales no
está habilitado. El trabajo futuro contempla evaluar pertinencia con
acompañamiento educativo y ampliar fuentes solo con
verificación y permisos.

## Documentación técnica

- [Contrato HTTP y frontend](docs/api-rol-a.md)
- [Arquitectura de integración y ejecución](docs/ejecucion-producto-integrado.md)
- [Prompts configurables y Studio](docs/prompts-studio.md)
- [Grounding y laboratorio conversacional](docs/grounding-y-chat-interactivo.md)
- [Configuración y restricciones de proveedores](docs/proveedores-ia.md)

Proyecto de **HACK[CIS] UNI 2026**, track IA y Educación patrocinado por Manantial.
**Equipo: Debí tirar más tokens.**

## Despliegue definitivo

Render (`https://turumbo.onrender.com`) y Vercel (`https://turumbo-edu.vercel.app`) apuntan exclusivamente a `main`. Consultar [despliegue Linux](docs/despliegue.md).
La demo pública inicial utiliza `banco-evaluacion-sintetico.json` y catálogo `SYN`
independiente en modo determinista sin credenciales. Con `externo_sintetico` autorizado,
el modo Groq utiliza `openai/gpt-oss-120b` para Entrevistador/Explicador y `openai/gpt-oss-20b`
para Analista/Verificador con razonamiento bajo y respaldo ERNIE 5.5 Flash gratuito en OpenRouter.
Manantial y el banco oficial permanecen exclusivamente locales.

Regresión final integrada: **661 pruebas aprobadas y 10 omitidas** con CSV locales autorizados;
**482 aprobadas y 189 omitidas** en checkout limpio sin archivos privados. Build y lint del frontend
correctos, auditoría de secretos sin hallazgos y recorrido completo en navegador verificado
sobre Vercel y Render (salud, CORS, pausa por duda/incertidumbre, recuperación de sesión, orientación y vista familiar).
