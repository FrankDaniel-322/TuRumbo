# Aclaración opcional después de los resultados: propuesta para A y C

Estado: pendiente de revisión conjunta. No se modifica `contrato_publico.py`,
`Solicitud`, los ocho ejemplos vigentes ni los handlers del Rol A. No hay nuevos
nodos, agentes LLM, persistencia, llamadas externas ni requisitos para el frontend
del MVP. Esta ampliación se puede incorporar después de presentar resultados.

## Extensión propuesta, con aceptación explícita del consumidor

Proponemos `POST /api/orientar?ofrecer_aclaracion=true`. El valor predeterminado
sería `false`: se conserva exactamente la respuesta v1, sin campos nuevos.
La consulta todavía no está implementada. A y C deben confirmar tanto el opt-in
como los nombres antes de cambiar el contrato. No añadir esta propiedad a
`Solicitud` sin coordinación: actualmente los campos desconocidos se rechazan.

Solo en una orientación verificada, con opt-in, añadir:

| Campo propuesto | Tipo | Regla |
| --- | --- | --- |
| `necesita_aclaracion` | booleano | Indica una oportunidad opcional de aclaración; no bloquea resultados. |
| `pregunta_aclaracion` | texto o null | Una plantilla fija, como máximo una pregunta. |
| `opciones_aclaracion` | lista | Opciones de tipos verificables presentes entre los caminos recibidos. |
| `motivo_aclaracion` | `empate` / `informacion_insuficiente` / null | Categoría controlada, sin puntajes ni detalles personales. |

Con `necesita_aclaracion=false`, pregunta/motivo son `null` y opciones `[]`.
Apoyo y error conservan sus respuestas mínimas; nunca llevan esta extensión.

## Evidencia requerida al Buscador, sin inferencias del Explicador

El Buscador actual retorna carreras, evidencias y puntajes redondeados; no entrega
una señal estructurada de empate relevante. No deducir empates a partir de esos
puntajes ni interpretar strings internos para habilitar la pregunta.

Solicitamos a A un contexto interno opcional y verificable con:

- Señal de empate relevante calculada con su regla acordada y precisión original.
- Criterios realmente no evaluados, diferenciados de afinidad cero.
- Tipos disponibles entre las carreras recomendadas, correspondientes exactamente
  a `datos_catalogo.tipo` de las carreras verificadas.

Ese contexto no se devuelve al frontend. Si no existe, no se ofrece aclaración.
Se valida que los tipos pertenezcan a los caminos y al catálogo compartido. La
plantilla no deduce ciudad, becas, capacidades ni nuevas preferencias del perfil.

Regla mínima propuesta: si hay empate relevante **o** preferencia no evaluada, y
existen ambos tipos verificables, mostrar una pregunta sobre qué tipo desea
explorar. Priorizar `empate` si ambas condiciones se cumplen. Una sola pregunta;
no volver a consultar al Entrevistador ni al LLM. Si solo hay un tipo, no inventar
otra opción. No usar `opcion_para_explorar` por sí sola como falta de datos.

Opciones: etiqueta copiada del tipo del catálogo; preferencia canónica
`programa técnico` o `universidad`, ya reconocida por el motor actual. A debe
confirmar el mapeo y la normalización cuando publique sus correcciones.

## Responder u omitir sin guardar conversaciones

Los resultados se muestran primero. C puede presentar la tarjeta después, con
acción **Omitir**. Omitir cierra la tarjeta y conserva el resultado: no necesita
ninguna llamada ni guardar un motivo personal.

Si responde, C puede solicitar otra orientación con las mismas respuestas
estructuradas y la preferencia seleccionada, con `ofrecer_aclaracion=false`.
No crear un bucle de preguntas. El servidor no mantiene sesiones ni estados de
menores; cada respuesta contiene como máximo una pregunta y la segunda solicitud
no pide aclaración. El frontend conserva solo el estado transitorio de pantalla.
No prometer un límite global entre solicitudes independientes sin persistencia.

## Integración pendiente del motor y HTTP

Tras `git fetch`, la referencia revisada de A sigue en `6ae27d0`. No hay correcciones
nuevas para integrar todavía. Criterios de aceptación para la siguiente revisión:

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

[ejemplos-aclaracion-propuesta.json](ejemplos-aclaracion-propuesta.json) contiene
siete ejemplos independientes: normal, empate, exploración, aclaración opcional,
omisión, apoyo y error. Los campos propuestos están separados del contrato vigente.
