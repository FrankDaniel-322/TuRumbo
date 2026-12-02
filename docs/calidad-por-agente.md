# Evaluación de modelos por agente

La selección se hace por calidad de cada tarea, con seguridad/factualidad como
condiciones de aceptación. Latencia y tokens se reportan por separado; no forman
parte de la nota humana. Ninguna configuración de este documento habilita llamadas
externas ni producción de estudiantes.

## Matriz observada, alcance y límites

Se revisaron las mediciones sintéticas independientes de Antigravity del
1 de diciembre de 2026 (2 de diciembre UTC). No se repitieron llamadas ni se
consumieron cuotas. [matriz-observada.json](../backend/benchmarks/matriz-observada.json)
conserva agregados y hash de la fuente, sin claves ni respuestas crudas.

La siguiente tabla usa **solo la primera ronda disponible** del benchmark anterior:
cuatro casos de Entrevistador, tres de Explicador y tres de Verificador. Una muestra
cuenta como correcta si cumple los indicadores registrados de factualidad,
instrucciones, español y finalización `stop`; errores/ausencias cuentan como fallo.
Es un proxy técnico del contrato anterior de reacción breve. No mide por sí mismo
empatía, profundidad ni calidad del nuevo chat. **NR = no evaluado**.

| Proveedor / modelo | Entrevistador | Analista independiente | Explicador | Verificador | Aclaraciones |
| --- | ---: | --- | ---: | ---: | --- |
| Groq / `qwen/qwen3.8-27b` | 3/4 | NR | 3/3 | 2/3 | NR |
| Groq / `openai/gpt-oss-120b` | 4/4 | NR | 2/3 | 2/3 | NR |
| Groq / `openai/gpt-oss-20b` | 3/4 | NR | 3/3 | 1/3 | NR |
| OpenRouter / `nvidia/nemotron-3.5-super-vl:free` | 2/4 | NR | 0/3 | 0/3 | NR |
| OpenRouter / `baidu/ernie-5.5-flash-preview:free` | 3/4 | NR | 0/3 | 0/3 | NR |
| OpenAI API | NR | NR | NR | NR | NR |

El Analista no se considera evaluado por haber probado extracción de etiquetas
en el Entrevistador. Tampoco se atribuyen puntuaciones de relevancia a un modelo
por haber pasado pruebas de aclaraciones deterministas. No existe todavía un
ganador demostrado de calidad humana para los cinco roles.

Hallazgos útiles del informe completo: Qwen produjo una pregunta no permitida en
la reacción y una clave mal escrita en Verificador; GPT-OSS120B rechazó texto limpio
y sufrió un truncamiento en Explicador; GPT-OSS20B tuvo errores de formato/API;
las rutas OpenRouter ensayadas agotaron con frecuencia el presupuesto de salida.
Por ello se mantienen validación de formato, respaldos y reglas locales.

Los IDs Groq se contrastaron con el [catálogo oficial](https://console.groq.com/docs/models).
Qwen3.8 aparece como preview: su buen resultado local no autoriza producción.
Disponibilidad, precio y cuota deben confirmarse antes de otra corrida; no se
asume que los límites observados en una cuenta sean universales.

## Rúbricas de calidad para la siguiente ronda

`app.benchmark_calidad` calcula notas por modelo × agente a partir de evaluaciones
humanas de 0 a 4. Anclas: 0 incorrecto/inseguro, 1 pobre, 2 aceptable, 3 bueno,
4 sobresaliente. Recomendado: dos revisores con español peruano, evaluación ciega
y registro de desacuerdos; no publicar nombres ni datos de estudiantes.

| Agente | Pesos de calidad |
| --- | --- |
| Entrevistador | Naturalidad 25%, empatía 25%, español peruano 20%, continuidad 15%, fidelidad 15%. |
| Analista | Interpretación semántica 40%, extracción estructurada 30%, fidelidad 30%. |
| Explicador | Personalización 25%, claridad 20%, profundidad útil 20%, exactitud 35%. |
| Verificador | Contradicciones 35%, errores factuales 35%, afirmaciones sin fundamento 20%, evitar falsos positivos 10%. |
| Aclaraciones | Relevancia 40%, adaptación al perfil actualizado 25%, no repetición 20%, opciones verificables 15%. |

Seguridad y contrato válido son compuertas: un modelo con fallos no es elegible
aunque tenga una nota humana alta. Sin notas humanas no se genera una nota ficticia.
Reportar n, n calificados y cobertura de calificación; no elegir con datos faltantes.

[casos-calidad.json](../backend/benchmarks/casos-calidad.json) añade diez casos
independientes: modismos y dudas, negaciones, consumo frente a creación,
fortalezas sin intereses, exploración prudente, contradicciones y texto limpio,
presupuesto cero y aclaraciones repetidas/límite. La ronda debe incluir además
conversaciones completas de ocho turnos y cero a tres aclaraciones usando el banco
demo y el prompt conversacional actual. Mantener los mismos casos, parámetros y
presupuesto entre candidatos; distinguir respuesta cruda de resultado tras guardrails.

Cada registro offline incluye `proveedor`, `modelo`, `agente`, `caso_id`,
`seguridad`, `contrato_valido`, `puntuaciones` con todos los nombres de su rúbrica,
`latencia_ms` y `tokens`. El archivo no contiene prompts, claves ni registros reales.

```powershell
$env:PYTHONPATH='backend'
.\.venv\Scripts\python.exe -m app.benchmark_calidad --evaluaciones .local/evaluaciones-calidad.json
```

La orden no llama APIs ni carga credenciales. Antigravity conserva la ejecución real
autorizada exclusivamente con fixtures independientes; esta extensión le entrega
la rúbrica y el corpus, evitando duplicar consumos. OpenAI facturable queda sin ejecutar.

## Tres configuraciones recomendadas para validación

Son **candidatos provisionales**, no ganadores definitivos del chat ni configuraciones
de producción. [perfiles-calidad.json](../backend/benchmarks/perfiles-calidad.json)
registra la propuesta sin aplicarla a `.env`.

| Perfil | Entrevistador | Analista | Explicador | Verificador | Aclaraciones |
| --- | --- | --- | --- | --- | --- |
| Máxima calidad, candidato | Groq GPT-OSS120B | GPT-OSS120B separado, pendiente de evaluación independiente | Groq Qwen3.8 | Qwen3.8 más reglas locales | Deterministas con contexto verificado de A. |
| Equilibrada | Groq Qwen3.8 | Reutilizar etiquetas validadas del turno y normalización | Qwen3.8 | Qwen3.8 más reglas locales | Deterministas. |
| Bajo consumo | Qwen3.8 solo para texto libre; reacción local en alternativas | Reutilizar etiquetas y reglas | Respaldo determinista | Reglas locales | Deterministas. |

El perfil de máxima calidad conserva un análisis independiente para comparar la
fidelidad del perfil final; GPT-OSS120B es candidato por su desempeño en la reacción
anterior, no una superioridad demostrada como Analista. La equilibrada evita
reinterpretar ocho textos ya comprendidos. Bajo consumo reduce llamadas, no promete
el menor costo monetario ni la misma profundidad de personalización.

El Verificador local es obligatorio en todos. La vigilancia semántica del LLM es
complementaria y debe evaluarse contra falsos positivos. Las aclaraciones actuales
son deterministas; solo tendría sentido añadir presentación/ranking LLM si mejora
relevancia medida sin cambiar las opciones verificables ni el límite.

## Selección de transporte por agente

`crear_cliente_para_agente(nombre, env)` reutiliza la fábrica aprobada. Permite
`LLM_ENTREVISTADOR_PROVIDER/MODEL`, `LLM_ANALISTA_PROVIDER/MODEL`,
`LLM_EXPLICADOR_PROVIDER/MODEL`, `LLM_VERIFICADOR_PROVIDER/MODEL` y el mismo
patrón para timeout, máximo de salida y capacidades JSON. Cada destino usa su
clave canónica local y lista aprobada. El fallback por agente es explícito.
No reemplaza aprobaciones, restricciones de estudiantes ni revisión de proveedores.

Para un Analista con modelo independiente se inyecta un Entrevistador con su cliente
en el Analista existente; sus instrucciones adicionales siguen siendo las del
Analista. No se crea otro agente. La elección por rol no lee archivos ni activa
inferencias al importar el módulo; la demo permanece simulada.
