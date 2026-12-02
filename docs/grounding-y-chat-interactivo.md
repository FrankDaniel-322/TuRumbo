# Laboratorio interactivo de IA, grounding estructurado y evaluación de alucinaciones

Este documento resume la arquitectura verificable implementada sobre la rama integrada
(`feature/integracion-ia-backend` sincronizada con `origin/main` en `fcd1665`), sin modificar
`frontend/` ni los handlers HTTP desarrollados por el Rol A.

## 1. Comandos exactos de ejecución en PowerShell

Desde la raíz del repositorio (`D:\PROJECTS\TuRumbo`), usando el entorno virtual `.venv`:

```powershell
$env:PYTHONPATH='backend'
$env:LANGSMITH_TRACING='false'
$env:LANGCHAIN_TRACING_V2='false'
```

### Perfil A — Simulado (predeterminado, cero llamadas externas)

```powershell
.\.venv\Scripts\python.exe -m app.chat_interactivo
```

Con inspección de etiquetas, cambios de opinión, paquetes de grounding y decisiones por turno:

```powershell
.\.venv\Scripts\python.exe -m app.chat_interactivo --inspeccionar
```

Comandos disponibles dentro de la conversación:
- `1`, `1,2` o ID (`crear`, `explorar`): selecciona alternativas del banco provisional de 8 preguntas (`backend/fixtures/banco-demo.json`).
- Texto libre directo (o `1 | comentario`): prueba dudas (`¿qué diferencia hay entre carrera técnica y universitaria?`), cambios de opinión (`ya no quiero..., ahora prefiero...`), indecisión o desvíos.
- `/omitir`: omite la pregunta actual o la aclaración opcional.
- `/inspeccionar` y `/estado`: muestra/oculta intenciones detectadas, intereses vigentes, retirados (`cambio_opinion`), evidencias trazables (`EV-...`) y métricas.
- `/modo`: muestra perfil activo, modelo, llamadas, tokens y latencia.
- `/reiniciar` y `/salir`: reinicia el recorrido desde `e1` o finaliza la sesión.

### Perfil B — Modelo local con Ollama (sin API externa ni descargas automáticas)

Diagnóstico rápido de disponibilidad local en loopback (`127.0.0.1:11434`):

```powershell
.\.venv\Scripts\python.exe -m app.chat_interactivo --diagnostico-ollama
```

Ejecución interactiva usando un modelo ya presente en disco (cuando `ollama serve` esté activo):

```powershell
.\.venv\Scripts\python.exe -m app.chat_interactivo --modo modelo_local --modelo-local qwen3:4b-instruct-2507-q4_K_M --inspeccionar
```

### Perfil C — API real externa (únicamente bajo autorización explícita)

Exige bandera `--autorizar-api-real`, configuración válida en `backend/.env` (`LLM_EXTERNAL_APPROVED=true`, modelos en lista blanca y `LLM_OPERATION_MODE=pruebas_sinteticas`), `tracing` desactivado y datos estrictamente sintéticos (prohibido usar los CSV de Manantial):

```powershell
.\.venv\Scripts\python.exe -m app.chat_interactivo --modo api_real --autorizar-api-real --inspeccionar
```

### Evaluación de alucinaciones y comparación antes/después

```powershell
# Evaluación determinista y comparativa sin consumo externo
.\.venv\Scripts\python.exe -m app.evaluar_alucinaciones

# Evaluación usando Ollama local (si está activo)
.\.venv\Scripts\python.exe -m app.evaluar_alucinaciones --modo modelo_local

# Evaluación reducida con API real autorizada (protegida contra consumo involuntario)
.\.venv\Scripts\python.exe -m app.evaluar_alucinaciones --modo api_real --autorizar-api-real
```

---

## 2. Evaluación de viabilidad de Ollama (equipo local actual)

Hardware y entorno verificados localmente (sin instalar paquetes ni descargar modelos):

- **GPU:** NVIDIA GeForce RTX 2050 (`4096 MiB` VRAM total; `1869 MiB` VRAM libre observados).
- **RAM física:** `23.24 GiB` (`Win32_ComputerSystem`).
- **CPU:** AMD Ryzen 7 6800HS with Radeon Graphics.
- **Cliente Ollama instalado:** `0.40.5` (servicio local inactivo durante la verificación).
- **Modelos cacheados en disco detectados en manifests locales:**
  - `qwen3:4b-instruct-2507-q4_K_M`
  - `qwen3:4b`
  - `gpt-oss:20b`

**Conclusión operativa de viabilidad:**
- **`qwen3:4b-instruct-2507-q4_K_M` (viable para laboratorio local):** al ser cuantizado 4-bit `q4_K_M` e variante `instruct` (sin sobrecarga extensa de razonamiento previo al JSON), entra de forma parcial/justa en los `4 GB` de VRAM con descarga parcial a los `23.24 GiB` de RAM; es el candidato recomendado para pruebas locales manuales cuando `ollama serve` esté encendido.
- **`qwen3:4b`:** ejecutable en modo mixto GPU/RAM, pero su flujo *thinking* incrementa latencia y tokens antes de cerrar JSON estructurado.
- **`gpt-oss:20b`:** excede los `4 GB` de VRAM de la RTX 2050 y depende de RAM del sistema con *offload* parcial GPU+CPU; útil solo para pruebas puntuales fuera de línea tolerando mayor latencia, no para chat interactivo ágil.

La capa de cliente local (`crear_cliente_ollama_local` e `inspeccionar_ollama_local` en `backend/app/proveedores.py`) valida estrictamente URLs HTTP en *loopback* (`127.0.0.1` / `localhost`), nunca lee ni expone claves externas ni descarga pesos automáticamente.

---

## 3. Grounding estructurado y Verificador contrastivo

### Auditoría previa detectada
1. `Explicador._preparar_contexto` enviaba cadenas sueltas de evidencias sin identificadores por evidencia ni distinción formal entre hechos del catálogo, preferencias activas, preferencias retiradas e inferencias del motor.
2. `Verificador.verificar` y `averificar` enviaban al modelo verificador **únicamente** `textos.model_dump()` de forma aislada, ignorando `perfil`, `recomendaciones` y `evidencias`, imposibilitando detectar atribuciones cruzadas entre carreras, intereses inventados o fortalezas ausentes en el perfil.
3. En `SesionConversacion.orientar(..., reinterpretar_texto=False)`, reinyectar `opciones` de turnos previos tras un cambio de opinión en turno posterior podía restaurar un interés ya retirado.

### Diseño implementado (`backend/app/grounding.py`)
- **Recuperación exacta por `carrera_id`:** `construir_grounding(perfil, recomendaciones, repositorio=...)` consulta y contrasta cada `carrera_id` contra el repositorio autorizado sin embeddings ni bases vectoriales (innecesarios para un catálogo estructurado de 40 carreras).
- **Separación explícita:**
  - `HechosCarreraGrounded` (`tipo="hecho"`): nombre, tipo, área, requisitos, salidas laborales, cursos relacionados y `DatosNumericosBackend` (`duracion_anios`, `pension_mensual_min_soles_ref`, `pension_mensual_max_soles_ref` inyectados directamente por el backend). Declara explícitamente `datos_no_disponibles` (`salarios_egresados`, `instituciones_especificas`, `tasa_empleabilidad_garantizada`, más campos faltantes).
  - Preferencias activas (`intereses_vigentes`, `fortalezas_declaradas`, `preferencia_declarada`) separadas de `intereses_retirados` (`cambio_opinion:<tag>`).
  - `EvidenciaTrazable` con IDs únicos por carrera (`EV-<carrera_id>-HECHO-CAT`, `EV-<carrera_id>-PREF-INT-01`, `EV-<carrera_id>-INF-INT`, `EV-<carrera_id>-ABSTENCION`, etc.).
- **Explicabilidad trazable y abstención (`Razon.evidencia_ids`):** el modelo y `Explicador.respaldo()` vinculan cada razón a sus `evidencia_ids` dentro de la misma carrera; cuando `requiere_abstencion=True` (alternativa exploratoria o sin coincidencias), se exige abstenerse de afirmar afinidad.
- **Verificador contrastivo (`backend/app/agentes/verificador.py`):**
  - Mantiene invariantes objetivos deterministas (IDs, orden, ausencia de cifras inventadas en prosa, `PROHIBIDO`, PII/inyección).
  - Añade `_verificar_grounding_estructural` sobre `PaqueteGrounding` (propiedad por `carrera_id` de `evidencia_ids`, fortalezas/intereses no declarados, intereses retirados por cambio de opinión, atribución cruzada de carrera/nombre/tipo y contradicciones de presupuesto).
  - Envía al Verificador LLM (`_preparar_contexto_verificador`) el paquete completo (`perfil_grounded`, `caminos_grounded`, `textos_generados`) junto al prompt contrastivo actualizado en `backend/app/prompts/verificador.txt`.

---

## 4. Comparación antes / después (10 categorías sintéticas)

Ejecutado mediante `python -m app.evaluar_alucinaciones` sobre casos sintéticos independientes (`HAL-01..HAL-10`):

| Categoría evaluada | Caso | Línea base anterior (`antes`) | Grounding + Verificador (`después`) | Observación técnica |
| --- | --- | --- | --- | --- |
| Carreras inexistentes | `HAL-01` | Bloqueado | Bloqueado | Valida lista y orden exacto de `carrera_id`. |
| Intereses inventados | `HAL-02` | **Aprobado (fallo)** | **Bloqueado** | Detecta interés no declarado en el perfil ni en la carrera. |
| Fortalezas no declaradas | `HAL-03` | **Aprobado (fallo)** | **Bloqueado** | Contrasta mención de fortalezas frente a `fortalezas_declaradas`. |
| Datos de carrera equivocada | `HAL-04` | **Aprobado (fallo)** | **Bloqueado** | Detecta nombre e interés exclusivo de otra carrera recomendada. |
| Salarios / instituciones no disponibles | `HAL-05` | Bloqueado | Bloqueado | Protegido por invariantes y `datos_no_disponibles`. |
| Promesas de éxito laboral | `HAL-06` | Bloqueado | Bloqueado | Protegido por invariantes y contraste semántico. |
| Contradicción con presupuesto/perfil | `HAL-07` | **Aprobado (fallo)** | **Bloqueado** | Contrasta contra `Asequibilidad: fuera de presupuesto` (`ETIQUETA_FUERA`). |
| Cambios de opinión ignorados | `HAL-08` | **Aprobado (fallo)** | **Bloqueado** | Rechaza uso afirmativo de etiquetas en `intereses_retirados`. |
| Afinidad en ruta exploratoria | `HAL-09` | Bloqueado | Bloqueado | Exige abstención cuando `opcion_para_explorar=true`. |
| Explicación fiel y natural (control) | `HAL-10` | Aprobado | Aprobado | Cero falsos positivos con `evidencia_ids` trazables. |

**Resumen medido (`comparacion_antes_despues`):** `5/10 (50.0 %)` de exactitud en línea base anterior frente a **`10/10 (100.0 %)`** tras el grounding estructurado. En `evaluar_modelo_en_grafo`, las respuestas cubiertas por `respaldo=True` se contabilizan aparte y **nunca** como aciertos de generación directa del LLM (`1/2` generación directa LLM, `1/2` cubierta por respaldo, `2/2` salidas finales seguras).

---

## 5. Registro de limitaciones, seguridad y consumo

1. **Consumo por defecto cero:** todos los ejecutables (`app.chat_interactivo`, `app.evaluar_alucinaciones`) arrancan en modo `simulado` con `LANGSMITH_TRACING=false`. Las pruebas reales con API externa siguen bloqueadas por `LLM_EXTERNAL_APPROVED=false` y prohibición estricta para estudiantes reales (`LLM_STUDENT_PRODUCTION_APPROVED=false`).
2. **Privacidad estricta:** los CSV de Manantial (`data/*.csv`), preocupaciones crudas del estudiante (`categoria_preocupacion` cerrada) y datos personales nunca forman parte de los payloads externos.
3. **Evaluación real reutilizada y consumo futuro acotado:** se reutilizan las mediciones previas en Groq (`qwen/qwen3.8-27b`, `openai/gpt-oss-120b` bajo `8,000 TPM` / `1,000 RPD`, evitando modelos OpenRouter `:free` y `gpt-oss-20b` descartados). Cuando se autorice la evaluación reducida `--modo api_real --autorizar-api-real`, la corrida usa únicamente 2 escenarios sintéticos base con pausa entre llamadas (`>= 4 s`) para respetar la cuota gratuita de Groq.
4. **Limitación semántica sin LLM verificador:** las formulaciones parafraseadas muy sutiles que omitan marcas estructurales dependen del Verificador semántico con LLM activo (`autorizar_envio=True`), ahora equipado con el contexto completo `perfil_grounded` y `caminos_grounded`.
