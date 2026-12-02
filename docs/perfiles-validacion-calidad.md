# Perfiles de validación de calidad

Tres perfiles ficticios para las pruebas finales y la grabación del producto. Recorren las
11 preguntas oficiales (`backend/fixtures/banco-turumbo.json`) por la API real, con el
catálogo de Manantial y el modo determinista.

- **Prueba automática:** `backend/tests/test_perfiles_calidad.py`. Fija los resultados de este documento y se omite si faltan los CSV.
- **Resultado:** los tres perfiles dan resultados reproducibles, verificados y coherentes.
- **Errores:** no se encontró ningún error que obligue a tocar el motor ni los pesos.

## Cómo reproducirlo

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests/test_perfiles_calidad.py -v
```

En el producto, responder las 11 preguntas con las letras de cada tabla.

---

## Perfil 1: tecnológico

Estudiante que desarma cosas, ve tutoriales de programación, tiene buenas notas en
Matemática y Ciencia, quiere ir a la universidad y su familia puede pagar hasta S/ 1,000.

| Pregunta | Respuesta |
|---|---|
| a1 Se fue el wifi | **B** Desarmo algo para ver cómo funciona o lo arreglo |
| a2 Trabajo grupal | **C** Busco la información y reviso los datos |
| a3 S/ 100 | **A** En materiales para un proyecto o en una app para crear |
| a4 Videos | **A** Tutoriales de tecnología, programación o videojuegos |
| a5 Problema de tu ciudad | **D** Que los trámites y servicios funcionen por internet |
| b1 (Tecnología) Si tu celular falla | **B** Me pregunto cómo está programado por dentro |
| b2 (Tecnología) Qué te gustaría crear | **A** Una app o un videojuego |
| c1 Notas | Matemática AD, Comunicación A, Ciencia y Tecnología AD, Ciencias Sociales B, Inglés A, Arte y Cultura B, Educación para el Trabajo A |
| c2 Presupuesto | **C** Entre S/ 500 y S/ 1,000 |
| c3 Después del colegio | **A** Universidad |
| c4 Preocupación | **D** No encontrar trabajo |

**Área detectada:** Tecnología.

**Resultado esperado:**

| # | Carrera | Tipo | Pensión ref. | Por qué |
|---|---|---|---|---|
| 1 | C02 Ciencia de Datos | Universitaria, 5 años | S/ 0–2,400 | Coincide en datos, investigar y tecnología; AD en Matemática y Ciencia y Tecnología |
| 2 | C08 Ingeniería Mecánica | Universitaria, 5 años | S/ 0–2,200 | Coincide en armar cosas y máquinas; AD en sus dos cursos clave |
| 3 | C27 Desarrollo de Software | Técnica, 3 años | S/ 0–900 | Coincide en programar y crear aplicaciones; cabe en cualquier institución con S/ 1,000 |

**Coherencia:**
- **Intereses:** los tres caminos coinciden con lo que eligió. No hay alternativas para explorar.
- **Notas:** pesan sus AD en Matemática y Ciencia y Tecnología.
- **Presupuesto:** las dos universitarias tienen opción pública referencial, y Desarrollo de Software cabe en cualquier institución.
- **Preferencia:** las dos primeras son universitarias, como pidió.
- **Aclaración:** no se ofrece, porque no hay ambigüedades.

**Lo que puede sorprender:**
- **Ingeniería Mecánica en 2.º lugar.** Viene de la respuesta a1 B ("desarmo algo"), que aporta "armar cosas" y "máquinas". Además sus dos cursos clave son justo sus AD. Está justificada.
- **Una carrera técnica, aunque pidió universidad.** Es la regla de diversidad que aprobó el equipo: el 3.º puesto pasa a la técnica más cercana si está a 0.10 o menos y no empeora la parte económica. Ingeniería de Software e Ingeniería de Sistemas empatan con 0.722 y Desarrollo de Software tiene 0.692.

---

## Perfil 2: creativo

Estudiante que dibuja, hace las presentaciones bonitas, le interesan las redes y el diseño,
prefiere una carrera técnica y su familia puede pagar hasta S/ 500.

| Pregunta | Respuesta |
|---|---|
| a1 Se fue el wifi | **A** Me pongo a dibujar o a crear algo |
| a2 Trabajo grupal | **A** Hago la presentación y que se vea bonita |
| a3 S/ 100 | **A** En materiales para un proyecto o en una app para crear |
| a4 Videos | **D** Noticias, debates o historias de personas |
| a5 Problema de tu ciudad | **C** Que los negocios del barrio vendan más |
| b1 (Arte y diseño) Cuando creas algo | **A** Que se vea bonito y original |
| b2 (Arte y diseño) Con qué te imaginas trabajando | **A** Con un lápiz, una tablet o programas de diseño |
| c1 Notas | Matemática B, Comunicación A, Ciencia y Tecnología B, Ciencias Sociales A, Inglés B, Arte y Cultura AD, Educación para el Trabajo A |
| c2 Presupuesto | **B** Hasta S/ 500 |
| c3 Después del colegio | **B** Programa técnico, más corto |
| c4 Preocupación | **D** No encontrar trabajo |

**Área detectada:** Arte y diseño.

**Resultado esperado:**

| # | Carrera | Tipo | Pensión ref. | Por qué |
|---|---|---|---|---|
| 1 | C39 Marketing Digital y Publicidad | Técnica, 3 años | S/ 350–1,100 | Coincide en creatividad y redes sociales; AD en Arte y Cultura |
| 2 | C35 Gastronomía | Técnica, 3 años | S/ 0–1,500 | Coincide en creatividad y emprender; opción pública referencial |
| 3 | C22 Ciencias de la Comunicación | Universitaria, 5 años | S/ 0–2,200 | Coincide en creatividad y medios; diversidad técnica/universitaria |

**Coherencia:**
- **Presupuesto:** todos tienen una pensión mínima de S/ 500 o menos. Diseño Gráfico (S/ 600) y Marketing (S/ 700) coinciden más en intereses, pero quedan fuera de presupuesto y además son universitarias. Por eso no aparecen, como debe ser.
- **Preferencia:** las dos primeras son técnicas, como pidió.
- **Notas:** pesan su AD en Arte y Cultura y su A en Comunicación.
- **Aclaración:** no se ofrece.

**Lo que puede sorprender:**
- **Gastronomía en 2.º lugar.** En el catálogo comparte "creatividad" y "emprender", que salió de la respuesta a5 C ("que los negocios vendan más"). Está justificada con los datos, pero en un video puede extrañar. Si se graba este perfil, conviene explicar que Rumbo muestra caminos donde se usa la creatividad, no solo el diseño.
- **Diseño y Desarrollo Web (C30, técnica, S/ 350) no aparece.** Solo coincide en "diseño", y su segundo curso clave es Inglés (B).

---

## Perfil 3: indeciso con presupuesto limitado

Estudiante con intereses variados (ayudar, organizar, viajar, salud, ambiente), que no sabe
qué estudiar, no conoce algunas de sus notas y cuya familia no puede pagar pensión.

| Pregunta | Respuesta |
|---|---|
| a1 Se fue el wifi | **C** Busco a alguien de mi familia o amigos para conversar o ayudar |
| a2 Trabajo grupal | **B** Organizo al grupo y reparto las tareas |
| a3 S/ 100 | **D** En entradas para un viaje o paseo |
| a4 Videos | **B** Videos de salud, deporte o el cuerpo humano |
| a5 Problema de tu ciudad | **B** Que haya menos basura y más áreas verdes |
| b1 (Salud) Un amigo se siente mal | **A** Le pregunto qué le pasa y lo escucho |
| b2 (Salud) Qué parte de la salud | **A** La mente y las emociones |
| c1 Notas | Matemática B, Comunicación A, Ciencia y Tecnología B, Ciencias Sociales A, Inglés **No sé**, Arte y Cultura B, Educación para el Trabajo **No sé** |
| c2 Presupuesto | **A** Nada: necesito opción pública o beca (S/ 0) |
| c3 Después del colegio | **E** Todavía no sé |
| c4 Preocupación | **G** No saber qué elegir |

**Área detectada:** Salud.

**Resultado esperado:**

| # | Carrera | Tipo | Pensión ref. | Por qué |
|---|---|---|---|---|
| 1 | C12 Enfermería | Universitaria, 5 años | S/ 0–1,800 | Coincide en salud y ayudar a personas |
| 2 | C15 Nutrición y Dietética | Universitaria, 5 años | S/ 0–1,900 | Coincide en salud, deporte y alimentación |
| 3 | C34 Enfermería Técnica | Técnica, 3 años | S/ 0–700 | Coincide en salud y ayudar a personas |

**Coherencia:**
- **Presupuesto S/ 0:** los tres tienen opción pública referencial. La etiqueta dice "no garantiza vacante", así que no se promete gratuidad.
- **Notas "No sé":** no cuentan como nota baja. Se excluyen Inglés y Educación para el Trabajo.
- **"Todavía no sé":** no suma ni resta y no genera aviso. Cobertura de datos: 75 % (sin fortalezas ni preferencia).
- **Aclaración opcional:** "¿Qué tipo de alternativa… explorar primero?" (Programa técnico / Carrera universitaria).
  - Si elige **Programa técnico**: Enfermería Técnica, Enfermería, Nutrición.
  - Si elige **Carrera universitaria**: Enfermería, Nutrición, Enfermería Técnica.

  Para la grabación es el perfil más demostrativo, porque muestra la pregunta opcional.

**Lo que puede sorprender:**
- **Psicología (C13) queda en 4.º lugar y no se muestra**, aunque en b2 eligió "la mente y las emociones". Psicología comparte "escuchar" y "ayudar a personas", pero tiene tres intereses en el catálogo y Enfermería tiene dos. Con la misma cantidad de coincidencias, la carrera con menos etiquetas sale mejor. Ver la observación 2.
- **Los tres caminos son de Salud.** Es coherente con las respuestas del bloque B, pero un estudiante indeciso podría beneficiarse de ver áreas distintas. El motor diversifica por tipo (técnica/universitaria), no por área.

---

## Panel de tutor (`GET /api/tutor`)

Verificado con los 10 perfiles de Manantial:

- Cada perfil tiene 3 caminos, con el ranking de 1 a 3.
- Solo se muestran ID, nombre, tipo y la marca de exploración. No hay datos personales: ni ciudad, ni edad, ni notas, ni presupuesto, ni preocupación.
- Las alternativas para explorar van siempre al final (por ejemplo, en P04, Diseño y Desarrollo Web).
- Coincide con los resultados fijados en `test_integridad_rol_a.py`.

| Perfil | Caminos |
|---|---|
| P01 | Desarrollo de Software · Diseño y Desarrollo Web · Ingeniería de Sistemas |
| P02 | Enfermería · Enfermería Técnica · Medicina Humana |
| P03 | Diseño Gráfico · Arquitectura · Marketing Digital y Publicidad |
| P04 | Turismo y Hotelería · Negocios Internacionales · Diseño y Desarrollo Web (explorar) |
| P05 | Administración de Empresas (técnica) · Administración · Gastronomía |
| P06 | Mecatrónica Automotriz · Soporte de TI · Ingeniería Mecánica |
| P07 | Ingeniería Ambiental · Medicina Humana · Ciencia de Datos |
| P08 | Derecho · Economía · Ciencias de la Comunicación |
| P09 | Contabilidad (técnica) · Contabilidad · Economía |
| P10 | Marketing Digital y Publicidad · Ciencias de la Comunicación · Diseño Gráfico |

---

## Observaciones (no son errores; no se cambió el motor)

1. **Las 11 preguntas no recogen fortalezas.** El criterio de fortalezas (15 % del peso) nunca se evalúa en el producto, así que la cobertura máxima es 85 %. El puntaje se recalcula con los demás criterios y no penaliza a nadie. Si se quiere usar, habría que añadir una pregunta o mapear respuestas a fortalezas.
2. **Sesgo hacia carreras con pocas etiquetas en el catálogo.** Con el mismo número de coincidencias, gana la carrera que tiene menos intereses listados (el caso de Psicología frente a Enfermería). La afinidad en dos sentidos lo atenúa, pero no lo elimina. Se puede mejorar después del piloto, revisando las etiquetas del catálogo o los pesos.
3. **"Más de S/ 1,000" se trata como presupuesto desconocido.** Es la regla del Analista ("1000+" sin tope). No afecta a los perfiles de este documento, pero un estudiante que lo elija verá "no evaluado" en asequibilidad.
4. **El texto de "por qué" en modo determinista es genérico** ("Tu interés por X es una pista…"). Es correcto y verificable; con IA activada se redacta mejor.

## Laboratorio visual (solo desarrollo)

Para ver los pesos y cómo cambia el top 10 con cada respuesta:

1. Backend con el laboratorio activo: `$env:TURUMBO_LABORATORIO='true'; .\scripts\iniciar-producto.ps1 -Servicio backend -Modo determinista`
2. Frontend: `.\scripts\iniciar-producto.ps1 -Servicio frontend` → http://127.0.0.1:5173
3. Abre http://127.0.0.1:8000/laboratorio **antes** de responder; sigue la sesión más reciente y guarda un paso por respuesta (el historial se arma en el navegador y se guarda en su almacenamiento local: sobrevive a cerrar la pestaña o reiniciar el backend; "Borrar historial" lo limpia).

Muestra pesos, perfil interpretado, puntajes del área (bloque B), top 10 con aporte por criterio, cambios de posición/puntaje y cobertura (⚠ bajo 70 %). Expone puntajes internos: nunca activarlo en un servidor para estudiantes.
