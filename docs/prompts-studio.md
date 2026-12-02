# Visualizar agentes y editar prompts en Studio

Los tres grafos de demostración de `langgraph.json` exponen cuatro campos de
contexto. Cada campo tiene los metadatos oficiales `langgraph_nodes` y
`langgraph_type: "prompt"`. El esquema utiliza `context_schema` de LangGraph;
no usa el parámetro obsoleto `config_schema`.

| Nodo | Campo editable | Cuándo se usa |
| --- | --- | --- |
| `entrevistador` | `entrevistador_prompt` | Reacción independiente, con `tipo: reaccion` |
| `analista` | `analista_prompt` | Interpretación de `escenarios[].texto_libre`, mediante el Entrevistador interno |
| `explicador` | `explicador_prompt` | Generación de explicaciones, después del Buscador |
| `verificador` | `verificador_prompt` | Revisión lingüística del modelo, después de aprobar las reglas locales |

Los archivos `backend/app/prompts/{nodo}.txt` siguen siendo las instrucciones
predeterminadas versionadas. Una edición en Studio se guarda en el contexto de
un asistente experimental y se aplica a sus ejecuciones; no escribe esos archivos
ni modifica los agentes compartidos. El Analista sigue normalizando datos
estructurados en Python. Sin texto libre, editar su prompt no añade llamadas LLM.

## Iniciar el servidor desde PowerShell

Desde la raíz del repositorio, con el entorno del proyecto instalado:

```powershell
$env:PYTHONUTF8 = '1'
$env:LANGSMITH_TRACING = 'false'
$env:LANGCHAIN_TRACING_V2 = 'false'
.\.venv\Scripts\langgraph.exe dev --no-browser --port 2024
```

Mantén esa terminal abierta. En otra terminal puedes comprobar:

```powershell
Invoke-RestMethod http://127.0.0.1:2024/ok
(Invoke-RestMethod http://127.0.0.1:2024/info).flags.langsmith
```

La segunda comprobación debe devolver `False`. Si el puerto está ocupado, usa
`--port 2025` y cambia el puerto en las URLs y comandos siguientes.

Abre [Studio conectado al servidor local](https://smith.langchain.com/studio/?baseUrl=http://127.0.0.1:2024).
Si tu sesión de navegador lo requiere, inicia sesión en LangSmith. No hace falta
activar las trazas para editar los campos y ejecutar esta demo local. El aviso
«Not seeing LangSmith runs?» puede aparecer al no haber una clave de trazado:
no añadas una clave ni actives tracing para eliminarlo.

## Visualizar y editar cada nodo

1. Selecciona `orientacion_demo` y la vista **Graph**.
2. Si los nodos quedan tapados, pulsa **Collapse input editor** y **Fit graph to view**.
3. Pulsa el engranaje junto a `entrevistador`, `analista`, `explicador` o
   `verificador`. Se abre **Configuration** con el único prompt asociado a ese nodo.
4. Edita el texto; conserva el formato JSON esperado. En el Entrevistador,
   `{{ETIQUETAS}}` se sustituye con el vocabulario permitido al ejecutar.
5. Pulsa **Save**. Al partir del asistente base, la interfaz comprobada crea un
   asistente experimental con otro `assistantId` en la URL. Si ya estás editando
   un asistente personalizado, se guarda una nueva versión de ese asistente.
6. Conserva seleccionado ese asistente para probar la edición. **View full
   assistant settings** permite revisar los cuatro campos juntos.
7. Para volver a las instrucciones de Git, selecciona otra vez el asistente base
   `orientacion_demo` y abre **New Thread**, o restaura los textos predeterminados
   en tu asistente experimental. Comprueba el asistente seleccionado: no dependas
   del reinicio del servidor para restaurar sus instrucciones.

No uses **Deploy**, **Run experiment**, **Add to Dataset** ni el Playground de
trazas para esta prueba. La edición directa del nodo y los runs locales bastan.
Los asistentes modificados de este servidor son exclusivamente sintéticos.

## Probar los prompts desde la interfaz

Expande **Input**, pulsa **View Raw** y pega el JSON completo correspondiente.
Comprueba que el editor contiene el JSON antes de pulsar **Submit**.

Para probar el Entrevistador independiente:

```json
{"tipo":"reaccion","entrada":{"pregunta_id":"e1","texto_libre":"Me gusta crear prototipos"}}
```

El recorrido debe terminar en `entrevistador → resultado` con una llamada simulada.
Para probar el Analista y después el Explicador y el Verificador:

```json
{"tipo":"orientacion","entrada":{"escenarios":[{"id":"e1","texto_libre":"Me gusta crear prototipos"}]}}
```

Abre `resultado` en el panel de ejecución: debe mostrar `estado: completado`,
`verificado: true` y tres llamadas simuladas. Si usas solo
`{"tipo":"orientacion","entrada":{"intereses":["crear prototipos"]}}`,
se ejecutan dos llamadas porque no hace falta interpretar texto libre.

Selecciona `correccion_demo` para observar una corrección y `respaldo_demo` para
observar dos correcciones y la plantilla de respaldo. Repite las ediciones en
el asistente de ese grafo: las configuraciones de asistentes no se comparten
automáticamente entre grafos.

**La demo usa respuestas prefijadas.** Las ediciones llegan al mensaje del
transporte, pero no demuestran un cambio semántico en las respuestas de un LLM
real. Las pruebas automatizadas capturan el mensaje enviado por cada nodo para
comprobar ese uso efectivo, sin proveedor externo ni credenciales.

## Aislamiento de producción y seguridad

- La fachada `Orquestador` tiene `permitir_prompts_experimentales=False` por
  defecto. Un contexto con prompts cambiados se rechaza antes de llamar al LLM.
  Solo las fábricas de Studio habilitan esta opción explícitamente.
- Las modificaciones se pasan como argumentos por ejecución, en ambas rutas,
  síncrona y asíncrona; no se asignan a los atributos de los agentes.
- Los guardrails, vocabulario, validación JSON/Pydantic, correspondencia de
  cifras/IDs, presupuestos y límite de correcciones siguen activos. El prompt del
  Verificador no se consulta si las reglas locales ya han rechazado el texto.
- El flujo de apoyo y las plantillas de respaldo no son editables en Studio.
- El evento de cancelación es un atributo privado de contexto: no aparece como
  campo configurable ni se serializa en el esquema de Studio.
- Las trazas permanecen desactivadas y el grafo de aplicación continúa sin
  checkpoints. No introduzcas datos de estudiantes ni contenido de los CSV.

Promover una edición a producción exige cambiar el `.txt` correspondiente en
Git, revisar el cambio y ejecutar la suite. Guardar en Studio no hace esa promoción.

## Verificación reproducible

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests/test_prompts_studio.py -v
.\.venv\Scripts\python.exe -m pytest backend/tests -v
```

Las 23 pruebas específicas de prompts conservan las 99 originales y forman parte
de la suite ampliada de integración. El prompt predeterminado del Explicador
incluye ahora categorías locales de preocupación y la bandera de exploración;
sus ediciones experimentales siguen sujetas a las mismas defensas.
Se verificaron además los esquemas y asistentes mediante la API local y la
interfaz web: apertura de los cuatro editores, guardado de una edición sintética
del Analista y orientación completa desde Studio con tres llamadas simuladas.

Para preparar benchmarks independientes de Groq/OpenRouter, consulta
[benchmarks-proveedores.md](benchmarks-proveedores.md). Studio permanece simulado
aunque configures credenciales para ese ejecutable separado.

Referencias oficiales: [edición directa de prompts](https://docs.langchain.com/langsmith/observability-studio)
y [configuración de asistentes mediante contexto](https://docs.langchain.com/langsmith/configuration-cloud).
