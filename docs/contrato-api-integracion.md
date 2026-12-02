# Contrato público de integración A–B–C: propuesta v1

Estado: propuesta ejecutable en `feature/integracion-ia-backend`, pendiente de
revisión conjunta por A y C. No declara endpoints HTTP desplegados ni cambia las
ramas originales. Los modelos internos siguen en `modelos.py` y la proyección
pública, validada con Pydantic, en `contrato_publico.py`.

## POST /api/orientar

Entrada: objeto `Solicitud`. Todos los campos son opcionales: `escenarios`
(hasta ocho, IDs e1–e8, opciones, texto libre hasta 1000 caracteres), `intereses`,
`fortalezas`, `notas` (curso → AD/A/B/C), `grado`, `ciudad`, `preferencia`,
`presupuesto_rango`, `presupuesto_mensual_soles`, `preocupacion`.
Los campos desconocidos se rechazan. Las opciones fijas deben venir del
diccionario acordado con Frontend; no se adivinan y `etiquetas_extra` se ignora.
La fábrica acepta ese diccionario por inyección. Los alias de intereses no
se completan sin aprobación; consumo de medios no implica creación.

El presupuesto es el **máximo mensual educativo declarado**, nunca ingresos
familiares. `0` es válido y conocido; omitido o `null` significa desconocido.
Rangos cerrados: `0-300`, `300-600`, `600-1000`, `1000-1500` producen su límite
superior. `no-se` y `1500+` producen máximo desconocido (`None`): no se inventa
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

Entrada: `ReaccionSolicitud`, con `pregunta_id` e1–e8 y `texto_libre` de 1–1000
caracteres. Respuesta normal HTTP 200: `estado: reaccion`, `frase`, `etiquetas`
validadas y `alerta_bienestar: false`.

La integración local sin LLM devuelve una frase neutral y lista vacía: no
afirma interpretar semánticamente texto libre. Las respuestas estructuradas y
los perfiles CSV sí se procesan con el Buscador real. Un intérprete LLM futuro
requiere autorización de datos y proveedor; esta fábrica no lo crea.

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

**Pendiente del Rol A, sin modificar su algoritmo:**

1. `cruzar` asigna afinidad cero a intereses/fortalezas vacíos. Debe acordarse
   si representan desconocido, lista explícitamente vacía o falta de coincidencias.
   Propuesta: criterios no evaluados → `None` y exclusión de su peso, coherente
   con presupuesto/notas/preferencia. Esto puede cambiar rankings y requiere
   aprobación y pruebas del Rol A; no se aplica aquí.
2. Con notas parciales se promedia solo sobre los cursos conocidos; acordar cómo
   comunicar cobertura. Preferencias sin equivalencia y máximo presupuestario
   desconocido ya quedan fuera de los criterios evaluados.
3. La bandera de exploración actual usa coincidencias de intereses/fortalezas;
   no prueba que una carrera sea inadecuada. Evitar vender el puntaje como éxito
   futuro y evitar inferir afinidad de datos faltantes.
4. Revisar con el equipo el estado de aprobación de `PUENTE_FORTALEZAS`, declarado
   como aprobado en el módulo del Rol A; no se añaden nuevos puentes aquí.
5. Acotar el reemplazo por diversidad: actualmente basta una coincidencia débil
   del otro tipo para desplazar una opción con mayor puntaje. Acordar el umbral
   y la relación con asequibilidad antes de cambiar la selección.
6. Definir un desempate que no dependa del orden de entrada. La ordenación estable
   actual mantiene ese orden cuando los puntajes son iguales.
7. Acordar equivalencias de preferencias (por ejemplo, `carrera técnica` no se
   reconoce como `programa técnico`) y comunicar que no hay cobertura de sedes
   ni becas confirmadas. No inferir esas condiciones de un costo mínimo cero.
8. Revisar el salto de asequibilidad al alcanzar el mínimo y cómo declarar el
   supuesto de diez meses por año de los costos totales estimados. Estos costos
   continúan excluidos de la respuesta pública.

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
del contrato; no necesitan cambios en su estructura ni en sus valores.

```powershell
$env:PYTHONPATH='backend'
.\.venv\Scripts\python.exe -m app.probar_integracion
.\.venv\Scripts\python.exe -m pytest backend/tests -v
```

La primera orden procesa los diez perfiles originales localmente y solo imprime
conteos. Las pruebas públicas nuevas usan un catálogo sintético; las pruebas
de los originales se omiten cuando los CSV no están presentes. Studio conserva
sus demos independientes y los prompts configurables; no usar los CSV en Studio.
