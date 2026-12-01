# Propuesta de contratos para la integración de IA

**Estado: propuesta para revisión conjunta con Backend & Data y Frontend.** No es
un contrato aprobado ni describe endpoints ya implementados. Basado en
`GUIA_DESARROLLO.md` del material local del equipo y los encabezados originales
de los CSV del reto.

## Límites de responsabilidad

- Frontend conserva las ocho preguntas fijas, sus opciones y el recorrido.
- Entrevistador recibe texto libre de una pregunta `e1`–`e8` y devuelve
  `frase: str`, `etiquetas: list[str]`, `alerta_bienestar: bool`.
- Backend proporciona el vocabulario permitido al Entrevistador. Debe derivarse
  del catálogo y de las etiquetas de las preguntas aprobadas; no se aceptan
  etiquetas libres inventadas por el modelo.
- Analista transforma respuestas en un perfil estructurado. Buscador recibe ese
  perfil y devuelve carreras con IDs del catálogo y puntajes calculados en código.
- Explicador solo redacta textos a partir del perfil y las recomendaciones.
  Backend adjunta duración, pensión, costos y demás cifras desde los datos.
- Verificador de cifras (Backend) comprueba todo número; Verificador de tono
  revisa lenguaje, sesgos, afirmaciones sin sustento y coherencia. Si falla,
  el orquestador no marca el resultado como verificado y solicita corrección
  o muestra un texto seguro previamente definido.

## Esquemas internos propuestos

Las firmas de Python están en `backend/app/agentes/interfaces.py`. Campos
obligatorios mínimos:

| Esquema | Campos | Productor → consumidor |
| --- | --- | --- |
| `RespuestaEstudiante` | `escenarios`, `fortalezas`, `notas`, `grado`, `presupuesto_rango`, `preferencia`, `ciudad`, `preocupacion` | Frontend → Analista |
| `PerfilNormalizado` | `intereses`, `fortalezas`, `evidencias`, `region`, `presupuesto_max_soles` | Analista → Buscador y Explicador |
| `CarreraRecomendada` | `carrera_id`, `ranking`, `puntaje`, `datos_catalogo`, `evidencias` | Buscador/Backend → Explicador |
| `ExplicacionPersonalizada` | `carrera_id`, `por_que_tu`, `respuesta_preocupacion` | Explicador → Verificadores |
| `AlertaBienestar` | `activa`, `mensaje_apoyo` | Entrevistador/Backend → Frontend |
| `ResumenFamilia` | `titulo`, `caminos`, `por_que`, `cierre` | Explicador → Frontend |
| `ResultadoVerificacion` | `aprobado`, `errores_cifras`, `observaciones_tono` | Verificadores → orquestador |

Las `etiquetas` y los intereses normalizados deben pertenecer al vocabulario
compartido. Una respuesta ambigua puede producir una lista vacía. Las notas
mantienen la escala `AD`, `A`, `B`, `C` del material de referencia; Backend
definirá la validación final. El Buscador nunca consume directamente texto
sin normalizar. `datos_catalogo` solo contiene datos presentes en el CSV o
derivaciones documentadas por Backend; los faltantes se representan como `null`.

## Endpoint propuesto para esta primera integración

`POST /api/reaccion` con `{ "pregunta_id": "e1", "texto_libre": "..." }`.
Respuesta `{ "frase": "...", "etiquetas": [], "alerta_bienestar": false }`.
Si hay alerta de bienestar, `etiquetas` queda vacío y `frase` contiene un
mensaje de apoyo. El frontend ofrece el flujo de apoyo sin esperar la
orientación vocacional. Se rechazan IDs desconocidos y textos vacíos o de más
de 1000 caracteres. El endpoint en sí corresponde al Rol A y aún no existe.

## Decisiones de integración pendientes

1. Aprobar el vocabulario compartido de intereses y fortalezas, incluyendo
   equivalencias entre perfiles, catálogo y preguntas.
2. Confirmar el contrato definitivo de `POST /api/orientar`, el manejo de
   resultados no verificados y los tiempos máximos permitidos por la interfaz.
3. Acordar con Backend cómo se cargan los datos locales autorizados y cómo
   se comprueban cifras derivadas antes de enviarlas al frontend.
4. Confirmar proveedor LLM, modelo, disponibilidad y costos antes de usar
   una API real. Las pruebas actuales usan transporte simulado.


## Evolución ejecutable de la propuesta

Los esquemas Pydantic vigentes están en `backend/app/modelos.py`; reemplazan
los TypedDict iniciales sin afirmar aprobación de API. Los Protocol de
`interfaces.py` expresan ahora esas firmas. `Explicador.explicar` devuelve
`Textos` (explicaciones por ID, respuesta a preocupación y texto familiar),
y `Verificador.verificar` recibe también recomendaciones y devuelve `Revision`
(aprobado, errores, correcciones, severidad). Los adaptadores HTTP y el formato
final de resumen familiar requieren acuerdo con Frontend y Rol A.

El flujo y el contrato completo implementado se describen en [ejecución e infraestructura LangGraph](ejecucion-ia.md) y en la [guía de integración para el Buscador del Rol A](integracion-buscador.md). `Solicitud` permite datos faltantes; el presupuesto desconocido queda `None`. `adaptar_perfil_csv` convierte los perfiles locales sin transmitirlos. El `Buscador` se inyecta mediante `buscar(Perfil) -> list[Carrera]` (o `abuscar`); catálogo y opciones fijas deben venir del Rol A. El orquestador no implementa endpoints HTTP.
