# Guion breve de demostración técnica

Duración orientativa: cinco a ocho minutos. Usar personas e intereses inventados,
no registros del CSV ni datos de estudiantes reales. Preparar dependencias y los
archivos autorizados antes de la presentación. No mostrar el `.env` en pantalla.

## 1. Presentar el problema y la arquitectura (30 segundos)

“TuRumbo ayuda a explorar alternativas técnicas y universitarias mediante un
chat. El motor determinista selecciona las carreras; los agentes explican y
verifican sus fundamentos.” Mostrar el Mermaid del README y distinguir estado
conversacional, Buscador, Explicador y Verificador.

## 2. Recorrido local con banco definitivo (dos a tres minutos)

Comprobar `Modo=determinista`, `Preguntas=11` y `Demostracion=False` mediante la
[guía manual](pruebas-manuales.md). Este recorrido puede consultar Manantial
exclusivamente de forma local, sin inferencia externa.

Persona ficticia de demostración: quiere explorar actividades creativas y
tecnológicas, desconoce algunas notas, necesita considerar presupuesto cero y
prefiere una ruta técnica. No deriva de los diez perfiles proporcionados.

1. Iniciar una entrevista. En la primera pregunta escribir: “¿Qué diferencia hay
   entre una carrera técnica y una universitaria?”. Verificar que se aclara la
   duda sin avanzar de pregunta.
2. Responder con la alternativa A en las cinco preguntas base. Usar también A en
   las dos preguntas adaptativas. Observar sus IDs y el progreso del servidor;
   no anticipar una carrera ni forzar un área desde el frontend.
3. En notas, declarar AD en Matemática y “No sé” en Comunicación. Las demás
   materias pueden quedar sin indicar; no inventar notas para completarlas.
4. Elegir presupuesto S/ 0, preferencia por programa técnico y preocupación por
   no saber qué elegir.
5. Mostrar las alternativas, sus datos referenciales y las razones. Explicar que
   el orden lo calcula el motor y que presupuesto cero no garantiza una beca.
6. Si existe aclaración, responder una opción autorizada o elegir omitir; observar
   que el resultado se conserva o actualiza. Mostrar la vista para familia sin
   enviar mensajes ni compartir datos durante la demostración.

Criterios de éxito: once preguntas completadas, datos exactos del catálogo,
resultado verificado, sin mocks y sin llamadas externas. No exigir nombres ni
rankings concretos: David está validando la pertinencia de las recomendaciones.

## 3. Groq sobre un caso independiente (dos a tres minutos)

Terminar la entrevista local. Cambiar de modo siguiendo la guía manual y abrir
una entrevista nueva. Verificar `Modo=externo_sintetico`, `Preguntas=8` y
`Demostracion=True`. No reutilizar el banco definitivo ni respuestas o resultados
de Manantial en este recorrido.

Persona ficticia independiente: imagina un taller para fabricar un juego de mesa.

1. Primera respuesta libre: “Me gustaría crear prototipos de objetos para un
   juego de mesa inventado”. Observar una reacción pertinente del Entrevistador.
2. Segunda respuesta: “Cambié de opinión: ya no quiero crear prototipos; prefiero
   explorar materiales para un juego de mesa inventado”. Mostrar la continuidad.
3. Omitir las seis preguntas restantes para evitar llamadas conversacionales
   innecesarias. La orientación final sigue utilizando el grafo real.
4. Mostrar la etiqueta **Catálogo sintético independiente** y las carreras
   ficticias `LAB-*`. Nunca presentarlas como opciones del catálogo Manantial.
5. Si se ofrece aclaración, responder una alternativa y omitir la siguiente.
   Explicar que estas continuaciones son deterministas y vuelven a buscar.
6. En la pestaña Red, revisar `X-TuRumbo-IA-Origen` de las respuestas reales.
   Si indica `respaldo`, decirlo; no atribuir la plantilla al LLM. Las cuotas
   pueden cambiar el origen sin eliminar las validaciones de seguridad.

Una ejecución basta. No duplicar el benchmark ni repetir llamadas en ráfaga.
Si el proveedor no está disponible, utilizar la demo independiente determinista
como respaldo y explicar la diferencia con claridad.

## 4. Cierre y pendientes (30 segundos)

Abrir **Panel tutor** en el modo local: carga diez perfiles ficticios con tres
opciones por perfil, sin mostrar notas, presupuesto ni el perfil interno. No
exportar ni publicar esas salidas derivadas. En modo sintético el tutor permanece
no disponible y permite reintentar; no se sustituye por mocks.

Mostrar los resultados de pruebas del README. Quedan la validación de pertinencia,
la revisión de UX y el cierre conversacional del backend. El PR permanece en
borrador y la fusión a `main` requiere cierre del equipo y autorización.

Opcional, sin LLM: en una sesión nueva local, enviar un correo ficticio como
`ejemplo@ejemplo.test`; comprobar el 422 seguro y la recuperación de la sesión.
No usar correos reales ni abrir proveedores externos para esta comprobación.
