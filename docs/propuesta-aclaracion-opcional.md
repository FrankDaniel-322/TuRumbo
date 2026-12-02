# Aclaración opcional después de los resultados: propuesta para A y C

El núcleo local está implementado en `app.aclaraciones.SesionAclaracion`, con una
demo reproducible en `app.demo_aclaraciones`. La conexión HTTP y sus nombres siguen
pendientes de acuerdo A/C. Se conservan `contrato_publico.py`, `Solicitud`, los ocho
ejemplos v1, los handlers de A y el grafo. No se añaden agentes LLM ni persistencia.
El MVP conserva la orientación sin aclaraciones; la ampliación es optativa y posterior
a resultados. Sustituye el límite anterior de una pregunta por **cero a tres**.

## Ciclo adaptativo implementado

`MAX_PREGUNTAS_ACLARACION=3` es el valor predeterminado. Se acepta configuración
entera de `0` a `3`, fijada por el backend al crear la orientación. Cero deshabilita
las preguntas. Se puede inyectar `max_preguntas` desde la configuración de A o usar
la variable de entorno. No leer ni cambiar credenciales para configurar este límite.

1. Recibir el resultado verificado del grafo y, con opt-in, el diagnóstico de A.
2. Ofrecer una pregunta determinista basada en las carreras actuales verificadas.
3. Validar pregunta/opción contra la pendiente; actualizar una copia del perfil.
4. Ejecutar de nuevo el Buscador, verificar las carreras con el repositorio y
   regenerar explicaciones con respaldo/Verificador locales, sin LLM.
5. Consultar otra vez el diagnóstico con el perfil y las carreras actualizados.
   Terminar si se resolvió la ambigüedad, se omitió o se alcanzó el límite.

Se pregunta cada criterio como máximo una vez, aunque A cambie IDs, opciones o el
orden de señales. Se excluyen intereses ya declarados y no se vuelve a pedir un
presupuesto conocido (cero incluido). Cada llamada ofrece como máximo una pregunta;
no hay un bucle automático que siga preguntando. Un fallo opcional cierra el ciclo
y conserva el último resultado verificado, sin confirmar cambios fallidos del perfil.
Sin contexto, sin preguntas nuevas o sin ambigüedades se termina con cero o menos
preguntas que el límite. El número configurado es un máximo, nunca una cuota a llenar.

## Extensión propuesta, con aceptación explícita del consumidor

Proponemos `POST /api/orientar?ofrecer_aclaracion=true`. El valor predeterminado
sería `false`: se conserva exactamente la respuesta v1, sin campos nuevos.
La consulta todavía no está implementada. A y C deben confirmar tanto el opt-in
como los nombres antes de cambiar el contrato. No añadir esta propiedad a
`Solicitud` sin coordinación: actualmente los campos desconocidos se rechazan.

La sesión ofrece `resultado_publico()` con la respuesta v1 y `estado_publico()`
como bloque separado de aclaración. La envoltura HTTP propuesta, solo con opt-in,
es `{resultado: <v1>, aclaracion: <estado>, continuacion_id: <id opaco>}`.
El estado contiene:

| Campo propuesto | Tipo | Regla |
| --- | --- | --- |
| `necesita_aclaracion` | booleano | Indica una oportunidad opcional de aclaración; no bloquea resultados. |
| `pregunta_aclaracion` | texto o null | Plantilla de la pregunta actual; máximo tres sucesivas por orientación. |
| `opciones_aclaracion` | lista de `{id, etiqueta}` | Opciones verificadas de la pregunta actual; no contiene parches del perfil. |
| `motivo_aclaracion` | `empate` / `informacion_insuficiente` / null | Categoría controlada, sin puntajes ni detalles personales. |
| `pregunta_id` | texto o null | Identificador único por orientación y turno. |
| `preguntas_realizadas` | entero | Preguntas ya ofrecidas, incluida la pendiente. |
| `max_preguntas` | entero | Límite fijado al iniciar, no modificable por el cliente. |
| `finalizada` | booleano | Impide cualquier continuación posterior al cierre. |
| `motivo_fin` | categoría o null | `sin_ambiguedades`, `limite`, `omitida`, `sin_preguntas_nuevas`, `sin_contexto`, `no_disponible`, `deshabilitada` o `apoyo`. |

Con `necesita_aclaracion=false`, pregunta/motivo son `null` y opciones `[]`.
Apoyo y error conservan sus respuestas mínimas; nunca llevan esta extensión.

## Evidencia requerida al Buscador, sin inferencias del Explicador

El Buscador original retorna carreras, evidencias y puntajes redondeados; no entrega
una señal estructurada de empate relevante. No deducir empates a partir de esos
puntajes ni interpretar strings internos para habilitar la pregunta.

Solicitamos a A un adaptador `diagnosticar(perfil, carreras)` que devuelva
`DiagnosticoAclaracion` después de cada búsqueda. El núcleo no modifica su algoritmo.
El contexto contiene hasta tres ambigüedades con `campo`, `motivo` y
`valores_autorizados` (de dos a ocho distintos). Campos mínimos soportados:

- `preferencia`: `programa técnico` / `universidad`, solo cuando los tipos de las
  carreras verificadas permiten esas opciones.
- `intereses`: actividades canónicas que constan en `intereses_afines` de las
  carreras actuales, sin inferir consumo, capacidades ni nuevos alias.
- `presupuesto_max_soles`: montos finitos no negativos tomados de los extremos
  mensuales referenciales de esas carreras. La pregunta solicita un **máximo
  declarado por el estudiante**, no deduce ingresos ni capacidad económica. Puede
  omitirla si ningún monto representa su situación. Cero es un máximo conocido.

A determina relevancia y orden de las preguntas con sus criterios no evaluados y
señales de empate acordadas; el núcleo no infiere empates de puntajes redondeados.

Ese contexto no se devuelve al frontend. Si no existe, no se ofrece aclaración.
Se valida que los tipos pertenezcan a los caminos y al catálogo compartido. La
plantilla no deduce ciudad, becas, capacidades ni nuevas preferencias del perfil.

Se valida cada conjunto de opciones contra la búsqueda **actual**, después de
verificar IDs/campos/valores con el catálogo compartido. Una opción ajena, repetida
o inválida hace cerrar la ampliación con respaldo; no se presenta al estudiante.
No usar `opcion_para_explorar` por sí sola como falta de datos. El adaptador de
producción está pendiente de A; sin él se conserva el resultado y no hay preguntas.

Opciones: etiqueta copiada del tipo del catálogo; preferencia canónica
`programa técnico` o `universidad`, ya reconocida por el motor actual. A debe
confirmar el mapeo y la normalización cuando publique sus correcciones.

## Continuación a coordinar con A y C

Los resultados se muestran primero. C puede presentar la tarjeta después, con
acción **Omitir**. Al omitir, C comunica el cierre de la sesión opcional a A,
conserva resultados y no solicita nuevas preguntas. No pide un motivo personal.

Propuesta para revisión: `POST /api/orientaciones/{continuacion_id}/aclaraciones`.
El cuerpo es exclusivamente una de estas acciones:

```json
{"pregunta_id":"id ofrecido por el backend","opcion_id":"o1"}
```

```json
{"pregunta_id":"id ofrecido por el backend","omitir":true}
```

**A:** conservar la misma instancia de `SesionAclaracion` mientras dure esa
orientación, ligada a un ID opaco y al solicitante autorizado. Resolver el ID y
llamar `sesion.continuar(cuerpo)`; devolver resultado/estado nuevos. El cliente no
envía perfil, historial, contador, límite ni nuevas opciones. No reconstruir una
sesión con cada respuesta: reiniciaría el límite. La instancia usa exclusión mutua;
reenvíos, IDs de otra orientación y turnos anteriores se rechazan sin otra búsqueda.
No hace falta otra infraestructura ni un almacén externo: A debe definir caducidad
corta, limpieza al terminar y límite de sesiones concurrentes en su proceso. La
biblioteca no crea un registro global ni conserva datos después de liberar la instancia.

**C:** mostrar una pregunta cada vez y su progreso; enviar el ID de la opción
ofrecida, sustituir los resultados con los verificados nuevos y ofrecer siempre
omitir. No llamar otra vez al endpoint inicial para continuar ni fabricar parches
del perfil. Al terminar, ocultar la tarjeta. Sin opt-in conserva la pantalla del MVP.

Errores de respuesta: 422 genérico; turno repetido/desactualizado o sesión cerrada:
409; sesión ausente/caducada: 410 (propuestos, pendientes A/C). Nunca devolver
`str(exc)` ni datos personales. Una respuesta inválida no cambia estado, no consume
otra pregunta y no ejecuta el Buscador. Si el proceso se reinicia, se conservan en
pantalla los últimos resultados y la aclaración deja de estar disponible. No se
promete continuidad entre procesos, ni se guarda el perfil en tokens del navegador.

El núcleo es síncrono: el handler async de A puede delegar `continuar` a un hilo,
manteniendo el bloqueo por orientación. No se duplican handlers FastAPI en esta rama.

## Prueba local reproducible, sin CSV ni LLM

```powershell
$env:PYTHONPATH='backend'
$env:MAX_PREGUNTAS_ACLARACION='3'
.\.venv\Scripts\python.exe -m app.demo_aclaraciones
.\.venv\Scripts\python.exe -m app.demo_aclaraciones --max-preguntas 2
.\.venv\Scripts\python.exe -m app.demo_aclaraciones --omitir-en 2
.\.venv\Scripts\python.exe -m app.demo_aclaraciones --sin-aclaraciones
.\.venv\Scripts\python.exe -m pytest backend/tests/test_aclaraciones.py -q
```

La demo usa el Buscador real con un catálogo independiente y un diagnóstico
simulado de A. No mide ni cambia el algoritmo de afinidad ni consume APIs.

## Integración pendiente del motor y HTTP

En la última revisión de integración (base `60bcd59`), la referencia de A estaba
en `6ae27d0`. Esta ampliación no cambia su motor. Criterios para la siguiente revisión:

1. Faltantes como no evaluados, sin confundir declaración sin coincidencia con ausencia.
2. Diversidad con umbral de `0.10`; confirmar caída absoluta máxima respecto a la
   opción sustituida y probar valores justo debajo, iguales y encima del umbral.
3. En igualdad de puntaje, preferencia explícita primero; desempates restantes
   neutrales y reproducibles, independientes del orden de filas del catálogo.
4. Normalización de preferencias con casos equivalentes y sin inventar sedes/becas.
5. Metadatos explícitos de los supuestos de costos estimados y exploración coherente
   con las evidencias. Mantener costos totales fuera del DTO público hasta acordarlo.

David conserva la propiedad de los handlers FastAPI. Usar las proyecciones actuales
de `app.contrato_publico`, no devolver el estado del grafo directamente. No se crea
otro servidor ni se duplica la lógica HTTP en esta rama mientras se coordina.

[ejemplos-aclaracion-propuesta.json](ejemplos-aclaracion-propuesta.json) conserva
siete ejemplos independientes de resultados y primera pregunta. La continuación
completa de tres preguntas ejecutada por el núcleo está en
[ejemplo-ciclo-aclaraciones.json](ejemplo-ciclo-aclaraciones.json). La envoltura,
rutas y contexto del Buscador siguen pendientes del acuerdo A/C.
