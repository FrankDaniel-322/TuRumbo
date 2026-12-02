# Chat vocacional de Rumbo

`SesionConversacion` amplía el Entrevistador existente y reutiliza Analista,
LangGraph, Buscador y `SesionAclaracion`. No crea otro agente ni un servidor HTTP.
El flujo actual de orientación y reacción permanece disponible como respaldo.

## Banco compartido de C/D, validado por David

El banco definitivo está pendiente de C/D y validación de David. El archivo
`backend/fixtures/banco-demo.json` contiene **ocho preguntas provisionales de
demostración**, independientes de Manantial. La vista devuelve
`banco.demostracion=true` y la bienvenida lo indica. No se presentan como aprobadas.

Cargar otro banco no requiere editar los agentes:

```python
from app.dialogo import BancoPreguntas, SesionConversacion

banco = BancoPreguntas.cargar(ruta_banco_del_equipo)
sesion = SesionConversacion(banco, entrevistador)
```

El esquema está en [banco.schema.json](../backend/fixtures/banco.schema.json).
Exige exactamente e1–e8 en orden, versión, marca de demostración, alternativas
con IDs únicos, textos y etiquetas del vocabulario autorizado. Las opciones se
mapean mediante `banco.mapa_opciones()` al diccionario existente del Analista.
Los IDs pueden repetirse entre preguntas; la clave canónica es `(pregunta_id, opcion_id)`.
El banco queda fijado para cada conversación, aunque se actualice el JSON después.

Cada pregunta admite variantes opcionales en `redacciones`, además de `base`.
El LLM adapta reacción/transición y selecciona una redacción del banco según el
contexto acumulado. La aplicación conserva el significado aprobado, IDs y opciones;
no ejecuta preguntas ni alternativas nuevas sugeridas por el modelo. Sin variantes,
se utiliza la redacción base con la transición contextual.

## Contexto, comprensión y seguridad

El backend conserva hasta ocho respuestas, alternativas elegidas y etiquetas
validadas en memoria de la sesión. Cada turno del modo sintético recibe ese contexto
y la pregunta actual/siguiente, para dar continuidad sin repetir preguntas. Las
alternativas previas incluyen su significado canónico, no solo IDs opacos.

La voz emplea el prompt versionado del Entrevistador más
`backend/app/prompts/conversacion.txt`. Un override de `prompt_sistema` por ejecución
permanece sujeto a validaciones; no cambia los `.txt`. Los cuatro campos existentes
de Studio y el grafo siguen intactos. Studio mantiene sus demos anteriores.

Antes de guardar/enviar se validan turno, pregunta, modalidades, opciones, PII,
inyecciones y bienestar. Apoyo interrumpe el chat antes del LLM. Las etiquetas
generadas están limitadas al banco, las redacciones a sus IDs, y los textos pasan
controles de seguridad. Una salida insegura, inválida o indisponible devuelve voz
neutral y redacción base, conservando el recorrido. La fidelidad semántica y la
calidad humana requieren el benchmark conversacional; los guardrails no constituyen
una prueba universal de ausencia de alucinaciones.

El recorrido adaptativo clasifica siete intenciones cerradas en
`INTENCIONES_CONVERSACION` (incluyendo indecisión, cambio de opinión, duda, desvío
temporal, contradicción y omisión explícita mediante `RespuestaChat.omitir`). Ante
`solicitar_explicacion` o `desvio`, Rumbo responde sin superar 320 caracteres bajo
reglas de verificación (`PROHIBIDO_DUDA` y respuestas verificadas de respaldo) y
pausa el avance del índice hasta `MAX_PAUSAS_POR_PREGUNTA = 2` por pregunta antes
de continuar. Los cambios de opinión aplican `retirar_etiquetas` cronológicamente
para invalidar intereses previos y registrar `cambio_opinion:<tag>` en el perfil
final enviado al motor de afinidad.

El modo predeterminado **no envía texto a modelos**. `permitir_llm_sintetico=True`
es una autorización interna para fixtures independientes, nunca un campo del
navegador. Exige banco marcado como demo; no habilita bancos definitivos para
inferencia externa. El cliente real además requiere aprobación de proveedor/modelo.
No se ha habilitado producción para menores, tracing ni envío de CSV/derivados.
El adaptador HTTP no debe tratar respuestas reales a un banco demo como sintéticas.

## Interpretación final y aclaraciones

`sesion.orientar(flujo)` se permite una sola vez al completar e8. Comprueba que
Analista y chat compartan el mismo mapa canónico. Por defecto reutiliza las etiquetas
validadas y opciones de cada turno para evitar ocho interpretaciones duplicadas;
el texto completo sigue solo en la sesión y el grafo procesa la solicitud estructurada.

Para comparar máxima calidad, `reinterpretar_texto=True` permite un análisis
independiente de las respuestas completas en una prueba sintética autorizada,
con un cliente propio del Analista. Se mide el costo/calidad adicional; no se activa
automáticamente. `solicitud()` es un puente interno, no una respuesta pública.

Después de orientar se pueden habilitar cero a tres aclaraciones con el diagnóstico
verificable de A. Se utiliza la misma instancia `SesionAclaracion`, su límite fijado
y sus opciones por ID. Cada respuesta válida vuelve a buscar. Omitir, resolver o
llegar al límite termina; un fallo opcional conserva los últimos resultados verificados.
[Detalle de aclaraciones](propuesta-aclaracion-opcional.md).

## Contrato HTTP integrado en `backend/app/main.py`

Rutas ya implementadas sobre `SesionConversacion`, `SesionAclaracion` y `BancoPreguntas`
(sin duplicar agentes ni crear otro servidor):

- Iniciar conversación: `POST /api/conversaciones` crea una sesión sobre el banco activo
  (`backend/fixtures/banco-demo.json` por defecto, intercambiable con `TURUMBO_BANCO_PREGUNTAS`),
  con ID opaco, caducidad y límite concurrente en memoria; devuelve `conversacion_id` y `sesion.vista()`.
- Consultar / responder: `GET /api/conversaciones/{id}` y `POST /api/conversaciones/{id}/respuestas`
  con cuerpo `{turno_id, pregunta_id, opciones: [id], texto_libre: ..., omitir: false}`. Admite alternativas,
  texto o ambos si el banco lo permite; el backend es dueño del historial/progreso.
- La respuesta contiene `reaccion_rumbo`, `duda_resuelta`, `transicion`, `ultima_intencion`,
  `esperando_respuesta_misma_pregunta`, `siguiente_pregunta` (`id/texto/alternativas/permite_texto_libre`),
  `turno_id`, `progreso`, versión/demo del banco, `estado_conversacion` y estado de aclaración cuando corresponda.
- Estados: `entrevistando`, `lista_para_orientar`, `aclarando`, `finalizada`, `apoyo`.
- Al completar e8, `POST /api/conversaciones/{id}/orientar` llama a `sesion.orientar(...)`; para preguntas
  adicionales, `POST /api/conversaciones/{id}/aclaraciones` llama a `sesion.aclarar(...)`.
- Doble envío, turno anterior y opciones inválidas se rechazan sin consumir otra
  llamada con `409 CONFLICTO_ESTADO`, `422 ENTRADA_INVALIDA` y `410 SESION_CADUCADA`; nunca
  serializa excepciones, historial, perfil o claves. El handler async delega estas
  operaciones síncronas a un hilo (`asyncio.to_thread`) y conserva límites de tiempo/cancelación.

C debe mostrar a Rumbo y una pregunta cada vez, con alternativas y entrada de texto,
sin convertir el recorrido en un formulario de ocho campos. Alerta de apoyo detiene
el avance. Las aclaraciones se muestran después de resultados y siempre se omiten.
A/C/D deben confirmar banco y contrato HTTP; el núcleo local ya es ejecutable.

La integración incorpora los módulos de A publicados en `88df9ee` y su método
`buscar_con_pregunta`. Su contexto debe adaptarse al ciclo de aclaraciones: no
todas sus preguntas por carrera/duración corresponden a campos que el perfil
actual pueda actualizar sin un nuevo acuerdo. Los niveles, cobertura y avisos
siguen internos hasta definir su presentación con C. El contrato v1 no se amplía
automáticamente por recibir más metadatos del Buscador.

Ejemplo de los primeros turnos: [ejemplo-chat-demo.json](ejemplo-chat-demo.json).

## Comprobación local sin cuotas

```powershell
$env:PYTHONPATH='backend'
$env:LANGSMITH_TRACING='false'
$env:LANGCHAIN_TRACING_V2='false'
.\.venv\Scripts\python.exe -m app.demo_conversacion
.\.venv\Scripts\python.exe -m pytest backend/tests/test_dialogo.py -q
```

La demo recorre ocho preguntas y tres aclaraciones con respuestas ficticias,
transporte simulado y Buscador real sobre catálogo independiente. Su diagnóstico
simula el adaptador de A. No abre `.env` ni realiza llamadas externas.
