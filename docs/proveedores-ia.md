# Evaluación de proveedores de IA

Revisión documental del 30 de noviembre de 2026. **Ningún proveedor externo
está aprobado para atender estudiantes.** Compatibilidad de protocolo no implica
aprobación de privacidad, edad, licencia ni costos. ChatGPT Plus, Codex y Google
AI Pro no se consideran fuentes de créditos de API.

| Opción | Base de chat compatible | Evaluación y condiciones pendientes |
| --- | --- | --- |
| OpenAI API | `https://api.openai.com/v1` | SDK comprobado con HTTP simulado; falta modelo autorizado, cuenta, costo y revisión de salvaguardas para menores. |
| Groq | `https://api.groq.com/openai/v1` | Documenta compatibilidad parcial con OpenAI; falta validar modelo/JSON y condiciones para usuarios finales menores. |
| OpenRouter | `https://openrouter.ai/api/v1` | API compatible; se debe aprobar tanto el agregador como el proveedor final y fijar su enrutamiento/política de datos. |
| Ollama local | `http://127.0.0.1:11434/v1` | Servicio local y modelos preexistentes detectados. Prueba real con Qwen agotó los tiempos; no se declara generación satisfactoria. |

Groq documenta su [compatibilidad](https://console.groq.com/docs/openai),
[tratamiento de datos](https://console.groq.com/docs/your-data) y
[acuerdo de servicios](https://console.groq.com/docs/legal/services-agreement).
Este último exige 18 años para acceder a los servicios cloud. La inferencia no
se retiene por defecto, con excepciones de depuración/abuso y controles de datos;
el equipo debe resolver expresamente la aplicación de estas condiciones al caso
de estudiantes antes de habilitarlo.

OpenRouter publica [precios y compatibilidad](https://openrouter.ai/pricing),
[términos](https://openrouter.ai/terms), [privacidad](https://openrouter.ai/privacy)
y [límites](https://openrouter.ai/docs/api-reference/limits).
El tratamiento depende también del proveedor/modelo elegido. No se asume que
un modelo gratuito tenga retención nula, uso ilimitado o autorización para menores.
Faltan revisar la edad aplicable y el acuerdo de tratamiento del despliegue concreto.

OpenAI tiene [guía específica para aplicaciones que atienden a menores](https://developers.openai.com/api/docs/guides/safety-checks/under-18-api-guidance)
y un [acuerdo de servicios](https://openai.com/policies/services-agreement/).
La integración necesita salvaguardas apropiadas para la edad y revisión de los
requisitos de consentimiento, datos personales, retención y protección infantil.
No se habilitó una cuenta de API ni se consumieron créditos en esta intervención.

Ollama documenta [compatibilidad OpenAI](https://docs.ollama.com/api/openai-compatibility).
Se detectó `qwen3:4b-instruct-2507-q4_K_M` ya instalado (aproximadamente 2.5 GB).
La [licencia oficial de Qwen3-4B-Instruct-2507](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507/blob/main/LICENSE)
es Apache 2.0. No se descargaron pesos. La prueba utilizó solo datos ficticios
en loopback. Esto no aprueba automáticamente otros modelos locales o servicios
cloud de Ollama, ni demuestra idoneidad del modelo para adolescentes.

No se seleccionó Gemini API: requiere comprobar expresamente sus condiciones
para este público. Antes de cualquier proveedor externo, el equipo debe dejar
aprobados modelo y licencia, uso por menores, tratamiento/retención de entradas,
consentimiento, límites, presupuesto y autorización de datos. Los CSV y sus
derivados permanecen locales hasta autorización expresa.
