"""Motor determinista de afinidad (Rol A).

Adaptado de crear_variables.py. Reglas:
- Los intereses llegan ya normalizados por el Vocabulario aprobado. El motor no
  infiere equivalencias: `videojuegos`, `música`, `videos` y `varias cosas` no
  suman afinidad si el equipo no los aprobó como alias específicos.
- Dato desconocido no es lo mismo que afinidad cero. Si el perfil no tiene
  intereses o fortalezas reconocidos, ese criterio no se evalúa. Si los tiene y
  no coinciden con una carrera, la afinidad es 0 (cero real).
- Sin supuestos: si falta un dato del perfil (intereses, fortalezas, notas,
  presupuesto, preferencia), ese criterio no se evalúa. El puntaje promedia solo
  los criterios evaluados y `no_evaluados` indica cuáles faltaron, para pedirlos.
- Sin afinidad real (intereses o fortalezas > 0), la carrera se presenta como
  alternativa exploratoria.
- Diversidad técnica/universitaria: solo se reemplaza la tercera opción si la
  alternativa tiene afinidad real, está a UMBRAL_DIVERSIDAD o menos de puntaje
  y no empeora la compatibilidad económica.
- Empates: se desempata con criterios que todas las carreras empatadas tienen
  (un dato faltante no penaliza). Si el empate persiste, se usa un hash del
  carrera_id: determinista, reproducible y neutral respecto al tipo de carrera
  y al orden del CSV.
- Los datos derivados del catálogo (costos estimados, alertas) los calcula
  `catalogo_manantial.convertir_carrera`, para que datos_catalogo sea idéntico
  al registro del repositorio.
- Cobertura: proporción del peso total que se pudo evaluar (0 a 1). Bajo
  UMBRAL_COBERTURA la recomendación se considera con información parcial.
- Afinidad de intereses en dos sentidos: promedia cuánto de la carrera cubre el
  estudiante y cuánto de los intereses del estudiante cubre la carrera, para no
  favorecer a carreras con pocos intereses en el catálogo.
- Presupuesto: las carreras fuera de presupuesto no se descartan, pero van
  después de las alcanzables. Pensión mínima S/0 indica que existe una opción
  pública referencial, no que haya vacante garantizada.
- Preferencias que el catálogo no puede evaluar (p. ej. ubicación) generan un
  aviso explícito en lugar de ignorarse en silencio.

Ver docs/cambios-buscador-rol-a.md para el detalle de integración.
"""
import hashlib
import re

import pandas as pd

from app.vocabulario import normalizar
from app.preocupaciones import categorizar_preocupacion

NOTA_A_NUMERO = {"AD": 4, "A": 3, "B": 2, "C": 1}  # escala Minedu

PESOS = {"intereses": 0.40, "fortalezas": 0.15, "academico": 0.20,
         "asequibilidad": 0.15, "preferencia": 0.10}

UMBRAL_DIVERSIDAD = 0.10  # diferencia máxima de puntaje para reemplazar por diversidad
UMBRAL_COBERTURA = 0.70  # por debajo: recomendación con información parcial

# Nombre de cada criterio para el estudiante (qué dato falta).
DATO_DE_CRITERIO = {"intereses": "intereses", "fortalezas": "fortalezas", "academico": "notas",
                    "asequibilidad": "presupuesto", "preferencia": "preferencia"}

ETIQUETA_PUBLICA = "existe opción pública referencial (no garantiza vacante)"
ETIQUETA_FUERA = "fuera de presupuesto"

# Criterios de desempate, en orden. La preferencia explícita del estudiante va primero
# (decisión del equipo). Solo se usan si todas las carreras empatadas tienen el dato.
CRITERIOS_DESEMPATE = ["ajuste_preferencia", "afinidad_intereses", "afinidad_academica",
                       "puntaje_asequibilidad", "desempate_preocupacion"]

# La preocupación declarada (última pregunta) NO entra al puntaje ni a los pesos: solo ordena
# carreras que siguen empatadas en todo lo anterior. Solo hay dato verificable para estas dos.
#   costo    -> primero la de menor pensión mensual mínima referencial
#   duracion -> primero la de menos años de duración
DESEMPATE_PREOCUPACION = {"costo": "pension_mensual_min_soles_ref", "duracion": "duracion_anios"}

# Atributos del catálogo que pueden diferenciar carreras empatadas, en orden de prioridad.
ATRIBUTOS_PREGUNTA = ["tipo", "duracion_anios", "opcion_publica_o_gratuita"]
NO_SABE = "Todavía no lo sé"
MAX_OPCIONES_EXPLORAR = 5

TECNICO = "Programa técnico"
UNIVERSITARIO = "Carrera universitaria"

# Fortalezas del perfil -> intereses_afines de carreras (aprobado por el equipo).
PUENTE_FORTALEZAS = {
    "lógica": ["resolver problemas", "programar"],
    "paciencia": ["enseñar", "trabajo manual de precisión"],
    "empatía": ["ayudar a personas", "escuchar"],
    "constancia": [],
    "creatividad": ["creatividad"],
    "comunicación visual": ["diseño", "dibujar"],
    "sociabilidad": ["atender personas"],
    "inglés": ["idiomas"],
    "organización": ["organizar", "orden"],
    "iniciativa": ["emprender", "liderar"],
    "trabajo manual": ["armar cosas", "reparar equipos", "trabajo manual de precisión"],
    "resolver problemas": ["resolver problemas"],
    "curiosidad": ["investigar"],
    "observación": ["investigar", "analizar"],
    "argumentación": ["debatir"],
    "redacción": ["leer", "contar historias"],
    "cálculo": ["números", "analizar", "datos"],
    "responsabilidad": ["orden"],
}


def lista(texto) -> list[str]:
    return [t.strip() for t in str(texto).split(";") if t.strip()]


def tipo_preferencia(pref: str | None) -> str | None:
    """Agrupa variantes de redacción (con o sin tildes, mayúsculas, sinónimos).
    Devuelve None si no se reconoce: ese criterio queda sin evaluar."""
    if not pref:
        return None
    p = normalizar(pref)
    if "trabajar y estudiar" in p or "estudiar y trabajar" in p:
        return "trabajar_y_estudiar"
    if re.search(r"universidad(es)? (publica|nacional|estatal)", p):
        return "universidad_publica"
    if re.search(r"\b(beca|becas|publica|publico|gratuita|gratuito)\b", p):
        return "publica_o_beca"
    if re.search(r"\b(corta|tecnic[oa]s?|instituto|tecnologico)\b", p):
        return "tecnica"
    if re.search(r"\buniversi", p):
        return "universidad"
    if re.search(r"\b(creativ\w*|arte|artistic\w*)\b", p):
        return "creativa"
    if re.search(r"\b(no se|no sabe|todavia no|aun no|ninguna)\b", p):
        return "sin_preferencia"
    if re.search(r"\b(cerca|casa|ciudad|region|mudar\w*|distrito)\b", p):
        return "ubicacion"  # el catálogo no tiene sedes: no se puede evaluar
    return None


def aviso_preferencia(pref: str | None) -> str | None:
    """Aviso cuando el estudiante expresó una preferencia que el catálogo no permite evaluar."""
    tipo = tipo_preferencia(pref)
    if tipo == "ubicacion":
        return (f'No pudimos considerar tu preferencia "{pref.strip()}" porque el catálogo '
                "no tiene datos de sedes ni ubicación.")
    if pref and pref.strip() and tipo is None:
        return f'No pudimos considerar tu preferencia "{pref.strip()}" porque no la reconocemos.'
    return None


def ajuste_preferencia(pref: str | None, tecnico: bool, publico: bool, area: str,
                       afines: set[str]) -> float | None:
    tipo = tipo_preferencia(pref)
    if tipo == "tecnica":
        return 1.0 if tecnico else 0.0
    if tipo == "trabajar_y_estudiar":
        return 1.0 if tecnico else 0.5
    if tipo == "universidad_publica":
        return 1.0 if (not tecnico and publico) else (0.5 if not tecnico else 0.3)
    if tipo == "publica_o_beca":
        return 1.0 if publico else 0.0
    if tipo == "universidad":
        return 1.0 if not tecnico else 0.3
    if tipo == "creativa":
        return 1.0 if (area == "Arte y diseño" or "creatividad" in afines) else 0.3
    return None


def asequibilidad(presupuesto: float | None, minimo: float, maximo: float) -> tuple[str, float | None]:
    if presupuesto is None:
        return "presupuesto no indicado", None
    if presupuesto >= maximo:
        return "alcanzable en cualquier institución", 1.0
    if minimo == 0:
        return ETIQUETA_PUBLICA, 0.7
    if presupuesto >= minimo:
        return "alcanzable en opciones económicas", 0.7
    return ETIQUETA_FUERA, 0.0


def _redondear(valor: float | None, cifras: int) -> float | None:
    return None if valor is None else round(valor, cifras)


def cruzar(catalogo: pd.DataFrame, perfil: dict) -> pd.DataFrame:
    """Calcula el puntaje de cada carrera para un perfil.

    `catalogo` tiene como índice el carrera_id y las columnas de catalogo_manantial.
    `perfil` tiene: intereses, fortalezas, notas (curso -> AD/A/B/C), presupuesto
    (float o None), preferencia y preocupacion (los dos últimos pueden ser None).
    """
    vocabulario = {t for afines in catalogo["intereses_afines"] for t in lista(afines)}
    # Solo cuentan los intereses que existen en el catálogo; el resto es desconocido.
    intereses = set(perfil.get("intereses") or []) & vocabulario
    fortalezas_mapeadas = {x for f in (perfil.get("fortalezas") or []) for x in PUENTE_FORTALEZAS.get(f, [])}
    notas = perfil.get("notas") or {}
    columna_preocupacion = DESEMPATE_PREOCUPACION.get(categorizar_preocupacion(perfil.get("preocupacion")))
    filas = []
    for carrera_id, car in catalogo.iterrows():
        afines = set(lista(car["intereses_afines"]))
        match_i = sorted(intereses & afines)
        match_f = sorted(fortalezas_mapeadas & afines)
        cursos = lista(car["cursos_relacionados"])
        notas_clave = {cu: notas[cu] for cu in cursos if notas.get(cu) in NOTA_A_NUMERO}

        # None = no evaluado (dato desconocido); 0.0 = evaluado y sin coincidencias.
        # Dos sentidos: cuánto de la carrera cubre el estudiante y cuánto de él cubre la carrera.
        afinidad_i = ((len(match_i) / len(afines) + len(match_i) / len(intereses)) / 2
                      if (afines and intereses) else None)
        afinidad_f = min(len(match_f) / len(afines), 1) if (afines and fortalezas_mapeadas) else None
        academico = (sum(NOTA_A_NUMERO[n] for n in notas_clave.values()) / (4 * len(notas_clave))
                     if notas_clave else None)
        cat_aseq, s_aseq = asequibilidad(perfil.get("presupuesto"),
                                         car["pension_mensual_min_soles_ref"],
                                         car["pension_mensual_max_soles_ref"])
        s_pref = ajuste_preferencia(perfil.get("preferencia"), car["tipo"] == TECNICO,
                                    bool(car["opcion_publica_o_gratuita"]), car["area"], afines)

        componentes = {"intereses": afinidad_i, "fortalezas": afinidad_f, "academico": academico,
                       "asequibilidad": s_aseq, "preferencia": s_pref}
        evaluados = {k: v for k, v in componentes.items() if v is not None}
        no_evaluados = [k for k, v in componentes.items() if v is None]
        peso = sum(PESOS[k] for k in evaluados)
        puntaje = sum(PESOS[k] * v for k, v in evaluados.items()) / peso if peso else 0.0

        filas.append({
            "carrera_id": carrera_id,
            "tipo": car["tipo"],
            "intereses_en_comun": "; ".join(match_i),
            "fortalezas_que_encajan": "; ".join(match_f),
            "afinidad_intereses": _redondear(afinidad_i, 2),
            "afinidad_fortalezas": _redondear(afinidad_f, 2),
            "afinidad_academica": _redondear(academico, 2),
            "notas_en_cursos_clave": "; ".join(f"{cu}: {n}" for cu, n in notas_clave.items()),
            "asequibilidad": cat_aseq,
            "puntaje_asequibilidad": s_aseq,
            "ajuste_preferencia": _redondear(s_pref, 2),
            # Mayor es mejor: se invierte para que "menos pensión/años" quede primero. None = no aplica.
            # Solo para carreras con afinidad real: las "para explorar" conservan su orden (caso P04 fijado).
            "desempate_preocupacion": (-float(car[columna_preocupacion])
                                       if columna_preocupacion and (match_i or match_f) else None),
            "no_evaluados": "; ".join(no_evaluados),
            "cobertura": round(peso, 2),
            "puntaje_total": round(puntaje, 3),
        })
    tabla = pd.DataFrame(filas).set_index("carrera_id")
    for columna in ["afinidad_intereses", "afinidad_fortalezas", "afinidad_academica",
                    "puntaje_asequibilidad", "ajuste_preferencia", "desempate_preocupacion"]:
        tabla[columna] = pd.to_numeric(tabla[columna], errors="coerce")  # None -> NaN
    return tabla


def _clave_neutral(carrera_id) -> str:
    return hashlib.sha256(str(carrera_id).encode("utf-8")).hexdigest()


def ordenar(x: pd.DataFrame) -> pd.DataFrame:
    """Ordena por puntaje descendente sin depender del orden de entrada.

    Dentro de un empate usa solo los criterios que todas las carreras empatadas
    tienen (no penaliza datos faltantes) y, si el empate persiste, el hash del id.
    La columna `grupo_empate` identifica las carreras en empate absoluto (mismo
    puntaje y mismos valores en todos los criterios usados); None si no empatan.
    """
    if x.empty:
        return x.assign(grupo_empate=None)
    partes = []
    for puntaje in sorted(x["puntaje_total"].unique(), reverse=True):
        grupo = x[x["puntaje_total"] == puntaje].assign(grupo_empate=None)
        if len(grupo) > 1:
            criterios = [c for c in CRITERIOS_DESEMPATE if c in grupo and grupo[c].notna().all()]
            grupo = (grupo.assign(_neutral=[_clave_neutral(i) for i in grupo.index])
                     .sort_values(criterios + ["_neutral"],
                                  ascending=[False] * len(criterios) + [True], kind="stable")
                     .drop(columns="_neutral"))
            claves = [f"{puntaje}|" + "|".join(f"{v:.6f}" for v in fila)
                      for fila in grupo[criterios].itertuples(index=False)]
            repetidas = {c for c in claves if claves.count(c) > 1}
            grupo["grupo_empate"] = [c if c in repetidas else None for c in claves]
        partes.append(grupo)
    return pd.concat(partes)


def _con_afinidad(x: pd.DataFrame) -> pd.Series:
    return (x["afinidad_intereses"].fillna(0) > 0) | (x["afinidad_fortalezas"].fillna(0) > 0)


def _no_empeora_economia(candidatas: pd.Series, referencia) -> pd.Series:
    if pd.isna(referencia):  # presupuesto desconocido: ninguna es mejor ni peor
        return pd.Series(True, index=candidatas.index)
    return candidatas.fillna(-1) >= referencia


def top3(x: pd.DataFrame) -> pd.DataFrame:
    """3 caminos para un perfil (ver `seleccionar`)."""
    return seleccionar(x)[1]


def seleccionar(x: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Devuelve (todas las carreras ordenadas, las 3 elegidas).

    Prioriza afinidad real; intenta incluir un técnico y un universitario solo si no
    sacrifica compatibilidad. Sin afinidad real: alternativa para explorar."""
    x = ordenar(x.assign(con_afinidad=_con_afinidad(x)))
    afines = x[x["con_afinidad"]]
    elegidos = list(afines.head(3).index)
    if len(elegidos) == 3:
        for tipo in [TECNICO, UNIVERSITARIO]:
            if (x.loc[elegidos, "tipo"] == tipo).any():
                continue
            saliente = elegidos[-1]
            cand = afines[(afines["tipo"] == tipo) & ~afines.index.isin(elegidos)]
            diferencia = (x.loc[saliente, "puntaje_total"] - cand["puntaje_total"]).round(3)
            cand = cand[diferencia <= UMBRAL_DIVERSIDAD]
            cand = cand[_no_empeora_economia(cand["puntaje_asequibilidad"],
                                             x.loc[saliente, "puntaje_asequibilidad"])]
            if len(cand):
                elegidos[-1] = cand.index[0]
    relleno = x[~x.index.isin(elegidos)].index[: 3 - len(elegidos)]
    # Orden por bloques: afines alcanzables (o sin presupuesto indicado), afines fuera de
    # presupuesto y, al final, alternativas para explorar. Dentro de cada bloque, el orden de x.
    def bloque(i):
        if not x.loc[i, "con_afinidad"]:
            return 2
        return 1 if x.loc[i, "puntaje_asequibilidad"] == 0 else 0

    sel = x.loc[sorted(elegidos + list(relleno), key=lambda i: (bloque(i), x.index.get_loc(i)))].copy()
    sel["opcion_para_explorar"] = ~sel["con_afinidad"]
    sel["ranking"] = range(1, len(sel) + 1)
    return x, sel.drop(columns="con_afinidad")


# --- Pregunta opcional de desempate --------------------------------------------

def _valor(v):
    return v.item() if hasattr(v, "item") else v


def _datos_verificables(ids: list[str], catalogo: pd.DataFrame) -> dict[str, dict]:
    campos = ["nombre", "tipo", "area", "duracion_anios", "pension_mensual_min_soles_ref",
              "pension_mensual_max_soles_ref", "opcion_publica_o_gratuita"]
    return {cid: {c: _valor(catalogo.loc[cid, c]) for c in campos} for cid in ids}


def _opciones_por_atributo(ids: list[str], catalogo: pd.DataFrame) -> tuple[str, list[dict]]:
    """Usa el primer atributo del catálogo que diferencia a las candidatas."""
    for atributo in ATRIBUTOS_PREGUNTA:
        grupos: dict = {}
        for cid in ids:
            grupos.setdefault(_valor(catalogo.loc[cid, atributo]), []).append(cid)
        if len(grupos) > 1:
            return atributo, [{"valor": v, "carreras": c} for v, c in grupos.items()]
    return "carrera", [{"valor": _valor(catalogo.loc[cid, "nombre"]), "carreras": [cid]} for cid in ids]


def _armar_pregunta(motivo: str, ids: list[str], catalogo: pd.DataFrame, por_carrera: bool) -> dict:
    if por_carrera:
        criterio = "carrera"
        opciones = [{"valor": _valor(catalogo.loc[cid, "nombre"]), "carreras": [cid]} for cid in ids]
    else:
        criterio, opciones = _opciones_por_atributo(ids, catalogo)
    opciones.append({"valor": NO_SABE, "carreras": []})
    return {
        "motivo": motivo,
        "obligatoria": False,  # los resultados se entregan igual, la responda o no
        "criterio": criterio,
        "candidatas": ids,
        "opciones": opciones,
        "datos": _datos_verificables(ids, catalogo),
    }


def pregunta_desempate(x: pd.DataFrame, sel: pd.DataFrame, catalogo: pd.DataFrame) -> dict | None:
    """Datos verificables para una pregunta opcional al estudiante, o None si no hace falta.

    - motivo "empate": carreras con afinidad real en empate absoluto que involucra a las
      elegidas (p. ej. dos igual de compatibles, o 4 candidatas para 3 lugares).
      Se pregunta por el atributo del catálogo que las diferencia (tipo, duración, opción pública).
    - motivo "pocas_afines": menos de 3 carreras con afinidad real; se ofrece elegir cuál
      alternativa explorar entre las empatadas sin afinidad.
    `x` y `sel` son la salida de `seleccionar`; `catalogo` está indexado por carrera_id.
    """
    con_afinidad = _con_afinidad(x)
    afines_elegidas = sel[~sel["opcion_para_explorar"] & sel["grupo_empate"].notna()]
    for grupo in afines_elegidas["grupo_empate"].unique():
        ids = list(x.index[(x["grupo_empate"] == grupo) & con_afinidad])
        if len(ids) > 1:
            return _armar_pregunta("empate", ids, catalogo, por_carrera=False)

    exploratorias = sel[sel["opcion_para_explorar"]]
    if len(exploratorias):
        grupo = exploratorias.iloc[0]["grupo_empate"]
        if pd.notna(grupo):
            ids = list(x.index[(x["grupo_empate"] == grupo) & ~con_afinidad])
        else:
            ids = list(exploratorias.index)
        ids = ids[:MAX_OPCIONES_EXPLORAR]
        if len(ids) > len(exploratorias):
            return _armar_pregunta("pocas_afines", ids, catalogo, por_carrera=True)
    return None
