# Evaluación y configuración de proveedores de IA

**Revisión documental:** 1 de diciembre de 2026. **Ningún proveedor externo está habilitado para atender estudiantes reales.** La compatibilidad de protocolo con el SDK de OpenAI no implica aprobación de privacidad, mayoría de edad, licencias ni presupuesto. El consentimiento del estudiante no exime las restricciones contractuales de edad de los proveedores.

---

## 1. Modos de operación en `app/proveedores.py`

El módulo `backend/app/proveedores.py` implementa una política *fail-closed* diferenciada en cuatro modos mediante `LLM_OPERATION_MODE`:

1. **`simulacion` (por defecto cuando `LLM_EXTERNAL_APPROVED != true`):** bloquea cualquier llamada externa; solo permite transportes simulados locales.
2. **`pruebas_sinteticas`:** habilita un proveedor de `BASES` únicamente para pruebas técnicas con datos sintéticos independientes (exige `LLM_EXTERNAL_APPROVED=true`, modelo incluido en `LLM_APPROVED_MODELS` y credencial válida).
3. **`demo_controlada`:** mismo control estricto de lista blanca para demostraciones supervisadas con datos ficticios.
4. **`produccion_estudiantes`:** **permanece bloqueado por defecto** incluso si `LLM_EXTERNAL_APPROVED=true`. Exige además `LLM_STUDENT_PRODUCTION_APPROVED=true` y que el proveedor figure explícitamente en `LLM_STUDENT_ELIGIBLE_PROVIDERS` tras revisión legal, de edad y de privacidad.

Ante errores permanentes (400, 401, 403, 404, 422), `ClienteConAlternativa` **no** cambia silenciosamente hacia otro proveedor.

---

## 2. Proveedores compatibles evaluados

| Proveedor | Endpoint base compatible | Autenticación y parámetros | Privacidad, retención y restricciones para menores |
| --- | --- | --- | --- |
| **Amazon Bedrock** | `https://bedrock-runtime.{region}.amazonaws.com/openai/v1` (recomendado) o `https://bedrock-mantle.{region}.api.aws/v1` | `AWS_BEARER_TOKEN_BEDROCK` (o `LLM_API_KEY`) y `LLM_BEDROCK_REGION` (por defecto `us-east-1`). **Importante:** no todos los modelos en Bedrock aceptan `response_format={"type":"json_object"}`; configurar `LLM_SUPPORTS_JSON_MODE=false` o `LLM_MODEL_CAPABILITIES` por modelo cuando aplique. | AWS declara que entradas y salidas no se usan para entrenar modelos base; cifrado TLS/KMS e IAM. Requiere cuenta AWS de adulto/institución (18+) y validar catálogo disponible por región (`us-east-1` ofrece mayor disponibilidad y menor costo que `sa-east-1`). Créditos aplicables vía AWS Free Plan / Activate si el equipo dispone de cuenta elegible. |
| **OpenAI API** | `https://api.openai.com/v1` | `OPENAI_API_KEY` o `LLM_API_KEY`. Soporta `json_object` y `json_schema` sin costo adicional por modo estructurado. | No entrena con datos de API por defecto; retención estándar de hasta 30 días para abuso (ZDR bajo elegibilidad). Términos exigen 13+ años (con permiso parental entre 13 y 18 en Perú) y cumplimiento de salvaguardas (`under-18-api-guidance`). Sin free tier perpetuo (prepago). |
| **Groq** *(distinto de xAI Grok)* | `https://api.groq.com/openai/v1` | `LLM_API_KEY`. Infraestructura LPU para modelos open-weights; soporta `json_object` según modelo. | No retiene ni entrena por defecto (salvo depuración/abuso hasta 30 días). **Restricción expresa:** el *Groq Services Agreement* exige **18 años** para acceder al servicio cloud. Útil para pruebas sintéticas; requiere revisión contractual expresa antes de uso con menores. |
| **OpenRouter** | `https://openrouter.ai/api/v1` | `LLM_API_KEY`. Enrutador multi-proveedor. | **Restricciones expresas:** exige **18 años** en sus términos y las rutas `:free` tienen topes estrictos (~20 RPM, ~50–1,000 RPD) y políticas heterogéneas según el subproveedor final. No recomendado para estudiantes reales sin aprobar tanto el agregador como el proveedor final. |
| **Ollama local** | `http://127.0.0.1:11434/v1` | Sin credencial externa; ejecución local. | Máxima privacidad local, pero pruebas previas con `qwen3:4b-instruct-2507-q4_K_M` agotaron timeout y no escala para concurrencia web multiusuario. |

---

## 3. Requisitos previos antes de habilitar un proveedor real

1. Aprobar formalmente proveedor, identificador exacto de modelo y compatibilidad con `response_format` (`LLM_SUPPORTS_JSON_MODE`).
2. Confirmar condiciones legales de mayoría de edad, consentimiento parental (menores de 18 años en Perú) y política de retención cero o mínima de datos.
3. Configurar presupuesto máximo, alertas de consumo y cuotas RPM/TPM acordes a la concurrencia prevista.
4. Ejecutar el benchmark independiente con **datos sintéticos únicamente** (nunca enviar los CSV originales de Manantial ni datos de menores a proveedores no autorizados).

Configuración ejecutable de Groq y OpenRouter, sin cambiar la integración local:
[benchmarks-proveedores.md](benchmarks-proveedores.md). Incluye plantillas con
credenciales vacías y una prueba simulada que no abre archivos de entorno.
