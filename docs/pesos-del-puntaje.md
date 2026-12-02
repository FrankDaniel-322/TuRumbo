# Cómo se calcula el puntaje (Rol A)

Documento para el pitch y la defensa técnica. Describe `backend/app/motor_afinidad.py`.
El cálculo es determinista y no usa IA: el mismo perfil da siempre el mismo resultado.

## La idea en una frase

Cada carrera recibe un puntaje de 0 a 1, que es el promedio ponderado de cinco criterios.
**Si falta un dato del estudiante, ese criterio no cuenta**: no se inventa un valor.

## Los cinco criterios

| Criterio | Peso | Cómo se mide (0 a 1) |
|---|---|---|
| Intereses | 40 % | Promedio de dos proporciones: cuánto de los intereses de la carrera cubre el estudiante, y cuánto de los intereses del estudiante cubre la carrera. |
| Notas en cursos clave | 20 % | Promedio de las notas del estudiante en los cursos relacionados con la carrera (AD = 4, A = 3, B = 2, C = 1, entre 4). |
| Fortalezas | 15 % | Fortalezas del estudiante que encajan con los intereses de la carrera, mediante un puente aprobado por el equipo (por ejemplo, "lógica" con "programar" y "resolver problemas"). |
| Asequibilidad | 15 % | 1 si el presupuesto cubre cualquier institución; 0.7 si cubre una opción económica o hay una opción pública referencial; 0 si queda fuera del presupuesto. |
| Preferencia | 10 % | Qué tan bien encaja el tipo de carrera con lo que dijo el estudiante (técnica, universidad, pública o con beca, creativa, trabajar y estudiar). |

## Qué pasa cuando falta un dato

- **Dato desconocido no es lo mismo que cero.** Si el estudiante no dio intereses reconocidos, el criterio no se evalúa. Si los dio y no coinciden con la carrera, la afinidad es 0 real.
- **El puntaje se calcula solo con lo evaluado.** Ejemplo: sin notas ni presupuesto se promedia con intereses, fortalezas y preferencia, es decir, el 65 % del peso.
- **Cobertura:** es la proporción del peso total que se pudo evaluar. Si queda por debajo del 70 %, el resultado se marca como información parcial y se pide completar los datos que faltan.
- **El puntaje no es una nota absoluta.** Sirve para ordenar y depende de los datos disponibles.

## Cómo se arma el top 3

1. **Orden por puntaje.**
2. **Diversidad técnica y universitaria.** Se reemplaza la tercera opción solo si la alternativa de otro tipo:
   - tiene afinidad real;
   - está a 0.10 o menos de puntaje;
   - no empeora la compatibilidad económica.
3. **Tres bloques de orden:**
   - afines alcanzables;
   - afines fuera de presupuesto (se mantienen, pero van después de las alcanzables);
   - alternativas para explorar (sin afinidad real con intereses ni fortalezas).
4. **Empates:** se desempata con criterios que todas las carreras empatadas tienen.
   1. preferencia explícita del estudiante;
   2. intereses;
   3. notas;
   4. asequibilidad;
   5. un hash del `carrera_id`, neutral y reproducible.
   - Si el empate es absoluto, las carreras se muestran al mismo nivel y se ofrece una pregunta opcional.

## Por qué estos pesos

- Los **intereses** pesan más porque son lo que mejor predice que el estudiante se mantenga en la carrera.
- Las **notas**, las **fortalezas** y el **presupuesto** son restricciones reales, pero no deben decidir solos.
- La **preferencia** pesa poco porque suele ser vaga ("algo creativo"); sirve sobre todo para desempatar.
- Los pesos están en `PESOS` y se cambian en un solo lugar. Conviene ajustarlos con datos de un piloto, no a ojo.

## Costos

Los costos totales son estimaciones: pensión mensual × 10 meses × años de la carrera.
Se marcan como estimados y no entran al puntaje.

## La preocupación (última pregunta) solo desempata

La pregunta `c4` ("¿Qué es lo que más te preocupa al elegir?") **no entra al puntaje ni a los pesos**. Solo ordena carreras que siguen empatadas después de preferencia, intereses, notas y asequibilidad, y antes del identificador neutral:

| Preocupación | Desempate |
|---|---|
| Costo ("Que sea muy caro") | primero la de menor pensión mensual mínima referencial |
| Duración ("Que dure demasiado") | primero la de menos años |
| Familia, trabajo, ciudad, notas, no saber qué elegir | ninguno (solo cambia el mensaje de respuesta) |

Reglas: se aplica solo entre carreras con afinidad real (las alternativas "para explorar" conservan su orden, como en el caso fijado P04); si resuelve un empate, ese grupo deja de contar como "empate absoluto" y no genera pregunta de desempate; no cambia ningún puntaje ni cobertura. Código: `DESEMPATE_PREOCUPACION` en `backend/app/motor_afinidad.py`; pruebas en `backend/tests/test_desempate_preocupacion.py`.
