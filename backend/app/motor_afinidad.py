"""Motor determinista de afinidad (Rol A).

Adaptado de crear_variables.py. Reglas:
- Los intereses llegan ya normalizados por el Vocabulario aprobado. El motor no
  infiere equivalencias: `videojuegos`, `música`, `videos` y `varias cosas` no
  suman afinidad si el equipo no los aprobó como alias específicos.
- Los datos derivados del catálogo (costos estimados, alertas) los calcula
  `catalogo_manantial.convertir_carrera`, para que datos_catalogo sea idéntico
  al registro del repositorio.
- Sin supuestos: si falta un dato del perfil (presupuesto, notas, preferencia),
  ese criterio no se evalúa. El puntaje promedia solo los criterios evaluados y
  la lista `no_evaluados` indica cuáles faltaron, para pedirlos al estudiante.
"""
import pandas as pd

NOTA_A_NUMERO = {"AD": 4, "A": 3, "B": 2, "C": 1}  # escala Minedu

PESOS = {"intereses": 0.40, "fortalezas": 0.15, "academico": 0.20,
         "asequibilidad": 0.15, "preferencia": 0.10}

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


def ajuste_preferencia(pref: str | None, tecnico: bool, publico: bool, area: str,
                       afines: set[str]) -> float | None:
    """None cuando no hay preferencia o el catálogo no tiene dato para evaluarla."""
    if not pref:
        return None
    pref = pref.lower()
    if "corta" in pref or pref == "programa técnico":
        return 1.0 if tecnico else 0.0
    if "trabajar y estudiar" in pref:
        return 1.0 if tecnico else 0.5
    if "universidad pública" in pref:
        return 1.0 if (not tecnico and publico) else (0.5 if not tecnico else 0.3)
    if "pública o con beca" in pref:
        return 1.0 if publico else 0.0
    if pref == "universidad":
        return 1.0 if not tecnico else 0.3
    if "creativo" in pref:
        return 1.0 if (area == "Arte y diseño" or "creatividad" in afines) else 0.3
    return None  # "cerca de casa", "no sabe": el catálogo no tiene ubicación ni preferencia equivalente


def asequibilidad(presupuesto: float | None, minimo: float, maximo: float) -> tuple[str, float | None]:
    if presupuesto is None:
        return "presupuesto no indicado", None
    if presupuesto >= maximo:
        return "alcanzable en cualquier institución", 1.0
    if presupuesto >= minimo:
        return "alcanzable en opciones públicas o económicas", 0.7
    return "fuera de presupuesto", 0.0


def _redondear(valor: float | None, cifras: int) -> float | None:
    return None if valor is None else round(valor, cifras)


def cruzar(catalogo: pd.DataFrame, perfil: dict) -> pd.DataFrame:
    """Calcula el puntaje de cada carrera para un perfil.

    `catalogo` tiene como índice el carrera_id y las columnas de catalogo_manantial.
    `perfil` tiene: intereses, fortalezas, notas (curso -> AD/A/B/C), presupuesto
    (float o None), preferencia y preocupacion (los dos últimos pueden ser None).
    """
    intereses = set(perfil.get("intereses", []))
    fortalezas_mapeadas = {x for f in perfil.get("fortalezas", []) for x in PUENTE_FORTALEZAS.get(f, [])}
    notas = perfil.get("notas", {})
    filas = []
    for carrera_id, car in catalogo.iterrows():
        afines = set(lista(car["intereses_afines"]))
        match_i = sorted(intereses & afines)
        match_f = sorted(fortalezas_mapeadas & afines)
        cursos = lista(car["cursos_relacionados"])
        notas_clave = {cu: notas[cu] for cu in cursos if notas.get(cu) in NOTA_A_NUMERO}

        afinidad_i = len(match_i) / len(afines) if afines else None
        afinidad_f = min(len(match_f) / len(afines), 1) if afines else None
        academico = (sum(NOTA_A_NUMERO[n] for n in notas_clave.values()) / (4 * len(notas_clave))
                     if notas_clave else None)
        cat_aseq, s_aseq = asequibilidad(perfil.get("presupuesto"),
                                         car["pension_mensual_min_soles_ref"],
                                         car["pension_mensual_max_soles_ref"])
        s_pref = ajuste_preferencia(perfil.get("preferencia"), car["tipo"] == "Programa técnico",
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
            "ajuste_preferencia": _redondear(s_pref, 2),
            "no_evaluados": "; ".join(no_evaluados),
            "puntaje_total": round(puntaje, 3),
        })
    return pd.DataFrame(filas).set_index("carrera_id")


def top3(x: pd.DataFrame) -> pd.DataFrame:
    """3 caminos para un perfil. Intenta incluir 1 técnico y 1 universitario, pero solo
    si esa opción tiene afinidad real. Las opciones sin afinidad se marcan para explorar."""
    x = x.assign(con_afinidad=(x["afinidad_intereses"].fillna(0) + x["afinidad_fortalezas"].fillna(0)) > 0)
    x = x.sort_values("puntaje_total", ascending=False, kind="stable")
    afines = x[x["con_afinidad"]]
    elegidos = list(afines.head(3).index)
    for tipo in ["Programa técnico", "Carrera universitaria"]:
        cand = afines[(afines["tipo"] == tipo) & ~afines.index.isin(elegidos)]
        if len(elegidos) == 3 and not (x.loc[elegidos, "tipo"] == tipo).any() and len(cand):
            elegidos[-1] = cand.index[0]
    relleno = x[~x.index.isin(elegidos)].index[: 3 - len(elegidos)]
    sel = x.loc[elegidos + list(relleno)].copy()
    sel["opcion_para_explorar"] = ~sel["con_afinidad"]
    sel = sel.sort_values("puntaje_total", ascending=False, kind="stable")
    sel["ranking"] = range(1, len(sel) + 1)
    return sel.drop(columns="con_afinidad")
