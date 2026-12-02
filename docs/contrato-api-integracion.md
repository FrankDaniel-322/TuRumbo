# Contrato público de integración A–B–C: propuesta v1

Estado: propuesta ejecutable en `feature/integracion-ia-backend`, pendiente de
revisión conjunta por A y C. No declara endpoints HTTP desplegados ni cambia las
ramas originales. Los modelos internos siguen en `modelos.py` y la proyección
pública, validada con Pydantic, en `contrato_publico.py`.

## POST /api/orientar

Entrada: objeto `Solicitud`. Todos los campos son opcionales: `escenarios`
(hasta once elementos: IDs `a1`–`a5`, `b1_<area>`/`b2_<area>`, `c1`–`c4`, y compatible con legado `e1`–`e8`, opciones y texto libre hasta 1000 caracteres), `intereses`,
`fortalezas`, `notas` (curso → AD/A/B/C), `grado`, `ciudad`, `preferencia`,
`presupuesto_rango`, `presupuesto_mensual_soles`, `preocupacion`.
Los campos desconocidos se rechazan. Las opciones fijas deben venir del
diccionario acordado con Frontend (`banco.mapa_opciones()`); no se adivinan y `etiquetas_extra` se ignora.
La fábrica acepta ese diccionario por inyección. Los alias de intereses no
se completan sin aprobación; consumo de medios no implica creación. Mientras no exista otro acuerdo, cada etiqueta declarada una o más veces cuenta como interés en el motor.

El presupuesto es el **máximo mensual educativo declarado**, nunca ingresos
familiares. `0` es válido y conocido; omitido o `null` significa desconocido.
Rangos cerrados: `0` (`0`), `0-300` (`300`), `0-500` (`500`), `300-600` (`600`), `500-1000` (`1000`), `600-1000` (`1000`), `1000-1500` (`1500`). `no-se`, `1000+` y `1500+` producen máximo desconocido (`None`): no se inventa
un tope ni se asigna cero. En esta versión el valor numérico explícito tiene
prioridad sobre el rango, incluso si es cero. Frontend debe enviar uno de los
dos para evitar ambigüedad. La asequibilidad es un criterio de orientación,
no un filtro que elimine carreras automáticamente.

Respuesta HTTP 200 normal:

- `estado`: `orientacion`.
- `caminos`: de una a tres opciones; cada una contiene `carrera_id`, `ranking`,
  `nombre`, `tipo`, `area`, `duracion_anios`, `pension_mensual_min_soles_ref`,
  `pension_mensual_max_soles_ref`, `requisitos`, `salidas_laborales`,
  `opcion_para_explorar`, `por_que_tu`, `siguiente_paso`.
- `respuesta_preocupacion`: texto prudente; no influye en la puntuación.
- `familia`: síntesis para conversar y explorar sin imponer una elección.
- `verificado`: `true`; nunca se entrega un resultado no verificado como normal.

`opcion_para_explorar: true` exige lenguaje de exploración sin afirmar afinidad.
Con `false`, una evidencia de fortalezas puede sustentar la explicación aunque
no haya intereses coincidentes. No implica una garantía de éxito ni una elección
recomendada de manera definitiva. C debe conservar la bandera al presentar el texto.

Los datos objetivos se copian del catálogo y se comprueban por ID/campo/valor
en el grafo. Los montos son soles mensuales **referenciales**, no cotizaciones.
No se exponen puntajes, criterios internos, perfil, originales, desconocidos,
notas, preocupación cruda ni métricas de ejecución. No se incluyen costos
totales estimados hasta acordar su presentación y supuesto de meses pagados.

## POST /api/reaccion

Entrada: `ReaccionSolicitud`, con `pregunta_id` (`a1`–`a5`, `b1_<area>`, `b2_<area>`, `c1`–`c4` o `e1`–`e8`) y `texto_libre` de 1–1000
caracteres. Respuesta normal HTTP 200: `estado: reaccion`, `frase`, `etiquetas`
validadas y `alerta_bienestar: false`.

El modo `determinista` por defecto devuelve una frase neutral sin inferencia externa; el modo explícito `TURUMBO_MODO_IA=ollama_local` ejecuta inferencia real en loopback sobre `qwen3:4b-instruct-2507-q4_K_M` con respaldo determinista ante error de transporte, informando el origen en `X-TuRumbo-IA-Modo` y `X-TuRumbo-IA-Origen`. Los proveedores externos solo se habilitan sobre fixtures sintéticas autorizadas sin CSV de Manantial.

## Apoyo y errores para ambos endpoints

HTTP 200 ante riesgo: `{ "estado": "apoyo", "mensaje": "..." }`. C debe
interrumpir el cuestionario/recomendaciones y mostrar apoyo. No se incluyen
carreras, perfil ni estadísticas en esa respuesta. La preocupación también
pasa por guardrails para detectar riesgo antes de buscar, pero no se usa
para puntuar o filtrar carreras.

HTTP 422: `{ "estado": "error", "codigo": "ENTRADA_INVALIDA", "mensaje": "..." }`.
Usar para esquema inválido, PII, opciones desconocidas o instrucciones maliciosas.
HTTP 503: mismo formato, `codigo: ORIENTACION_NO_DISPONIBLE`. Usar para timeout,
catálogo inconsistente, fuente ausente o imposibilidad de una respuesta verificada.
No devolver `str(exc)`, entradas, traceback ni errores de Pydantic con `input`.
Un fallo interno del catálogo no debe presentarse como culpa del estudiante.

## Conexión que implementará A en FastAPI

Crear `crear_orientacion_local(opciones=...)` **una vez al arrancar**, después
de colocar los CSV autorizados localmente en `data/`. No exponer archivos CSV
como estáticos ni subirlos. En el handler async de orientar:

```python
resultado = await flujo.aorientar(solicitud)
respuesta = orientacion_publica(resultado)
```

En el handler de reaccionar, validar `ReaccionSolicitud` y usar
`reaccion_publica(await flujo.areaccionar(pregunta_id, texto_libre))`.
La capa HTTP del Rol A debe aplicar los códigos anteriores. La cancelación
de una solicitud no debe capturarse como un error normal ni continuar el flujo.
No trasladar el resultado interno del orquestador directamente al frontend.

## Campos internos coordinados y hallazgos del motor

Se prepara `Carrera.opcion_para_explorar: bool` estricto, con valor predeterminado
`false` por compatibilidad. El Buscador real propaga el booleano ya calculado
por `top3`; no se cambia su selección ni fórmula. Este ajuste de contrato
requiere confirmación conjunta antes de integrarlo en las ramas originales.

`RepositorioCatalogo` exige `obtener(ids)`. El Buscador del Rol A necesita además
`snapshot()` al construir su DataFrame. `CatalogoCSV` lo implementa, pero un
repositorio remoto futuro deberá aportar un snapshot o un adaptador específico.
La fábrica reutiliza la misma instancia para Buscador y verificación.

**Motor integrado de A, fuente `88df9ee`, sin cambiar el DTO público:**

1. Intereses/fortalezas ausentes quedan no evaluados, excluidos del peso; una
   declaración sin coincidencias conserva afinidad cero real.
2. Diversidad usa umbral de 0.10 y no empeora compatibilidad económica. El orden
   prioriza afines alcanzables, afines fuera de presupuesto y luego exploratorias.
3. En empates de puntaje se prioriza preferencia explícita; los criterios restantes
   y el hash del ID proporcionan un orden reproducible independiente de las filas.
4. A normaliza preferencias y calcula afinidad de intereses bidireccional. El motor
   y conversor se incorporan exactamente como fueron publicados por A. No se añaden
   alias ni nuevos puentes de fortalezas en la integración.
5. Costos totales incluyen marca de estimación, supuesto de meses por año y nota;
   continúan fuera del DTO. Pensión mínima cero no garantiza vacante ni gratuidad total.
6. `buscar_con_pregunta` ofrece contexto interno: pregunta opcional, niveles de
   empate, cobertura, datos faltantes y avisos. Su exposición requiere acuerdo A/C;
   no serializar ese diccionario completo ni avisos con texto libre directamente.
7. Siguen por coordinar la representación de empates/cobertura, las notas parciales,
   el contexto adaptativo y los campos del chat. El ranking técnico 1–3 no representa
   una probabilidad ni demuestra diferencias de compatibilidad entre empatadas.

El adaptador conserva las evidencias originales de A. El Explicador reconoce
su formato para el respaldo determinista; no fabrica una coincidencia cuando
`opcion_para_explorar` es verdadera. La preocupación se retira del payload
del Buscador y se mantiene únicamente para guardrails y explicaciones.

El Explicador transforma la preocupación **localmente** en una categoría cerrada:
`no_indicada`, `costo`, `familia`, `duracion`, `ciudad`, `rendimiento`,
`empleabilidad`, `indecision` u `otra`. Solo esa categoría entra en su contexto
de generación; nunca el texto original. Se usa la primera categoría que coincide
con reglas simples, en ese orden; no es un diagnóstico ni una interpretación
semántica completa. Los guardrails de apoyo/PII/inyección se ejecutan antes de
clasificar. Esta reducción no autoriza inferencia con estudiantes ni el envío
de evidencias del catálogo real a proveedores. La fábrica local sigue sin LLM.
El contrato público no añade ningún campo de categoría ni de depuración.

## Ejemplos y comprobación local

[ejemplos-api.json](ejemplos-api.json) contiene solicitudes y respuestas completas
para ambos endpoints, incluidos apoyo, 422 y 503. El catálogo de esos ejemplos
se creó independientemente con IDs `DEMO-*`; no reproduce carreras ni perfiles
de Manantial. Los casos 503 ilustran el contrato, no simulan una caída real.
Los ocho casos se contrastan con la ejecución sintética y los errores/proyecciones
del contrato. El ejemplo normal se actualiza al orden neutral del motor de A;
la estructura HTTP sigue sin cambios.

```powershell
$env:PYTHONPATH='backend'
.\.venv\Scripts\python.exe -m app.probar_integracion
.\.venv\Scripts\python.exe -m pytest backend/tests -v
```

La primera orden procesa los diez perfiles originales localmente y solo imprime
conteos. Las pruebas públicas nuevas usan un catálogo sintético; las pruebas
de los originales se omiten cuando los CSV no están presentes. Studio conserva
sus demos independientes y los prompts configurables; no usar los CSV en Studio.
