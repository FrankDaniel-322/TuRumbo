# Cambios del Buscador (Rol A) para la integración

Esta nota resume lo que cambió en la parte de Rol A (motor de afinidad, Buscador,
catálogo Manantial y sus pruebas) y lo que el resto del equipo necesita saber para
integrarlo. No se modificó ningún archivo de B, C ni D.

Archivos de Rol A:

- `backend/app/motor_afinidad.py`: reglas de puntaje, orden, empates y pregunta.
- `backend/app/agentes/buscador.py`: clase `Buscador`, que arma el resultado.
- `backend/app/catalogo_manantial.py`: carga del CSV, costos estimados y vocabulario.
- `backend/tests/test_motor_afinidad.py`: pruebas con datos sintéticos.
- `backend/tests/test_buscador.py`: pruebas con los CSV reales, que se saltan si no están.

---

## 1. Qué devuelve el Buscador

`buscar(perfil) -> list[Carrera]` no cambia y sigue cumpliendo el protocolo de `interfaces.py`.

`buscar_con_pregunta(perfil) -> dict` devuelve el resultado completo:

```python
{
    "carreras": [Carrera, Carrera, Carrera],   # lo mismo que buscar()
    "pregunta": dict | None,                   # pregunta opcional (sección 4)
    "niveles": {"C17": 1, "C37": 1, "C05": 2}, # nuevo: empate = mismo nivel
    "cobertura": {"C17": 0.85, ...},           # nuevo: 0..1 por carrera
    "informacion_parcial": False,              # nuevo: alguna cobertura < 0.70
    "datos_faltantes": ["notas"],              # nuevo: qué pedir al estudiante
    "avisos": ["No pudimos considerar ..."],   # nuevo: mensajes para el estudiante
}
```

`ranking` sigue siendo 1, 2 y 3, porque el contrato de `Carrera` lo exige. Para mostrar,
lo que vale es `niveles`.

---

## 2. Cambios de esta versión (recomendaciones 1, 2, 5, 6 y 7)

### 2.1 Cobertura e información parcial (recomendación 1)

- **Cobertura** es la proporción del peso total que se pudo evaluar con los datos del perfil.
  - Pesos: intereses 0.40, fortalezas 0.15, académico 0.20, asequibilidad 0.15, preferencia 0.10.
  - Ejemplo: un perfil sin notas ni presupuesto tiene cobertura 0.65.
- **Información parcial:** si alguna carrera elegida tiene cobertura menor a `UMBRAL_COBERTURA` (0.70):
  - `informacion_parcial` es `True`.
  - Se agrega a `avisos`: `"Recomendación con información parcial: completa tus datos de notas, presupuesto para afinarla."`
- **Datos faltantes:** `datos_faltantes` lista los datos del perfil que no permitieron evaluar algún criterio. Valores posibles: `intereses`, `fortalezas`, `notas`, `presupuesto`, `preferencia`.
- **Evidencia nueva** en cada carrera: `"Cobertura de datos: 65 % de los criterios"`.
- `puntaje` no es una nota absoluta. Solo sirve para ordenar y se calcula sobre los criterios evaluados.

### 2.2 Afinidad de intereses en dos sentidos (recomendación 2)

- **Antes:** intereses en común / intereses afines de la carrera. Favorecía a las carreras con pocos intereses en el catálogo.
- **Ahora:** promedio de dos proporciones:
  - intereses en común / intereses afines de la carrera;
  - intereses en común / intereses reconocidos del estudiante.
- **Ejemplo:** el estudiante solo dice "programar" y la carrera tiene "programar; datos". Antes daba 0.5; ahora da (1/2 + 1/1) / 2 = 0.75.
- Los puntajes cambian respecto a la versión anterior. Los casos fijados por el equipo se mantienen: P02, P04, P09 y P10.

### 2.3 Presupuesto (recomendación 5)

- **Orden en tres bloques:**
  1. afines alcanzables;
  2. afines fuera de presupuesto;
  3. alternativas para explorar.
- Una carrera fuera de presupuesto no se descarta, pero nunca va antes de una alcanzable.
- **Etiqueta nueva:** si la pensión mínima es S/0, ya no se dice "gratis". Se dice `"existe opción pública referencial (no garantiza vacante)"`.
- Etiquetas posibles de `Asequibilidad:`:
  - `alcanzable en cualquier institución`
  - `existe opción pública referencial (no garantiza vacante)`
  - `alcanzable en opciones económicas`
  - `fuera de presupuesto`
  - Si no se indicó presupuesto, no se emite ninguna; la evidencia `No evaluado por falta de datos` lo indica.

### 2.4 Preferencias que no se pueden evaluar (recomendación 6)

- **Ubicación:** "estudiar cerca de casa" y otras preferencias de ubicación (cerca, casa, ciudad, región, mudarse, distrito) no se pueden evaluar, porque el catálogo no tiene sedes. En ese caso:
  - `avisos` incluye `No pudimos considerar tu preferencia "estudiar cerca de casa" porque el catálogo no tiene datos de sedes ni ubicación.`
- **Preferencia no reconocida:** si no se reconoce, `avisos` incluye `No pudimos considerar tu preferencia "..." porque no la reconocemos.`
- **Sin preferencia:** "todavía no sé", "no sabe" y "ninguna" no generan aviso. Es una respuesta válida, no un dato que falte.
- **Puntaje:** en todos estos casos la preferencia no suma ni resta. Queda como no evaluada.

### 2.5 Empates al mismo nivel (recomendación 7)

- **Mismo nivel:** las carreras afines en empate absoluto comparten número en `niveles`. Ejemplo P09: Contabilidad y Contabilidad (técnica) tienen nivel 1 las dos.
- **Evidencia:** cada una trae `"Igual de compatible que: Nombre (ID)"`.
- **Exploratorias:** las alternativas para explorar nunca comparten nivel.

---

## 3. Ajustes anteriores, ya integrados en esta rama

- **Dato desconocido no es lo mismo que cero:**
  - si el perfil no tiene intereses o fortalezas reconocidos, ese criterio no se evalúa;
  - si los tiene y no coinciden, la afinidad es 0 real.
- **Sin supuestos:** si falta un dato, ese criterio se excluye y el puntaje se recalcula sobre el resto. No se usa ningún valor neutro inventado. La evidencia `No evaluado por falta de datos: ...` dice qué faltó.
- **Diversidad técnica/universitaria:** la tercera opción se cambia solo si la alternativa:
  - tiene afinidad real;
  - está a 0.10 o menos de puntaje;
  - no empeora la compatibilidad económica.
- **Desempate:**
  1. preferencia explícita del estudiante;
  2. intereses;
  3. notas;
  4. asequibilidad;
  5. hash del `carrera_id`, que es neutral y no depende del orden del CSV.
  - Solo se usan criterios con dato en todas las carreras empatadas, así un dato faltante no penaliza.
- **Alternativa para explorar:** cuando no hay afinidad real, la carrera va al final con la evidencia `Alternativa para explorar: ...`. No se inventa afinidad.
- **Costos totales:** son estimaciones (pensión × 10 meses × años). En `datos_catalogo` vienen con `costo_total_es_estimado: true`, `supuesto_meses_por_anio` y `nota_costo_total`.
- **Alias:** `videojuegos`, `música`, `videos` y `varias cosas` no se convierten en intereses. `ALIAS_APROBADOS` está vacío a propósito.

---

## 4. Pregunta opcional

`pregunta` es `None` o tiene esta forma:

```python
{
    "motivo": "empate" | "pocas_afines",
    "criterio": "tipo" | "duracion_anios" | "opcion_publica_o_gratuita" | "carrera",
    "obligatoria": False,
    "candidatas": ["C17", "C37"],
    "opciones": [{"valor": "Programa técnico", "carreras": ["C37"]}, ...,
                 {"valor": "Todavía no lo sé", "carreras": []}],
    "datos": {"C17": {...datos verificables del catálogo...}, ...},
}
```

- **`empate`:** hay carreras afines igual de compatibles, como en P09 o P10.
- **`pocas_afines`:** hay menos de 3 carreras afines y la tercera es para explorar, como en P04.
- **Nunca obligatoria:** los resultados ya están completos sin responderla.

---

## 5. Qué toca a cada rol

**B (IA / Orquestador):**

- Llamar a `buscar_con_pregunta()` en lugar de `buscar()` cuando se quiera la pregunta, los niveles, la cobertura y los avisos.
- Llevar esas claves al contrato o respuesta de `/api/orientar`. `Carrera` no cambia.
- El Explicador no debe presentar `puntaje` como absoluto. Si `informacion_parcial` es `True`, debe decirlo.
- Los textos de `avisos` y `datos_faltantes` sirven para pedir los datos que faltan.

**C (Frontend):**

- Mostrar lado a lado las carreras con el mismo nivel en `niveles`, sin "1.º" ni "2.º".
- No mostrar el puntaje como porcentaje de compatibilidad. Si se muestra algo, que sea la cobertura ("evaluado con el 65 % de los datos").
- Mostrar `avisos` de forma visible.
- Mostrar la pregunta opcional con "Todavía no lo sé" y sin bloquear los resultados.

**Pendiente de acordar:**

- Cómo se reordena el resultado cuando el estudiante responde la pregunta.
- Propuesta de Rol A: filtrar o priorizar las `carreras` de la opción elegida y volver a llamar al Buscador con esa preferencia.

---

## 6. Cómo validarlo

```bash
python -m pytest -q          # 155 pruebas; las de CSV reales se saltan si faltan los CSV
```

Los CSV de Manantial no se versionan. Hay que copiarlos localmente en `data/manantial-carreras.csv` y `data/manantial-perfiles.csv`.
