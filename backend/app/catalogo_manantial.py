"""Carga del catálogo de Manantial (Rol A).

Lee los CSV locales de `data/` (no versionados: la redistribución aún no está
autorizada). Los campos derivados se calculan aquí, una sola vez por carrera,
para que el Buscador y el verificador usen exactamente los mismos datos.
"""
from pathlib import Path

from app.conocimiento import CatalogoCSV
from app.vocabulario import Vocabulario

RAIZ = Path(__file__).resolve().parents[2]
RUTA_CARRERAS = RAIZ / "data" / "manantial-carreras.csv"
RUTA_PERFILES = RAIZ / "data" / "manantial-perfiles.csv"

MESES_POR_ANIO = 10  # supuesto: 2 ciclos de 5 meses. Es una estimación, no un dato del CSV.
NOTA_COSTO_TOTAL = (
    f"Estimación referencial: pensión mensual × {MESES_POR_ANIO} meses por año × años de duración. "
    "Solo considera pensiones; no incluye matrícula, materiales ni otros gastos."
)

# Fortalezas canónicas (guía de desarrollo, sección 8.1).
FORTALEZAS = [
    "lógica", "paciencia", "empatía", "constancia", "creatividad", "comunicación visual",
    "sociabilidad", "inglés", "organización", "iniciativa", "trabajo manual",
    "resolver problemas", "curiosidad", "observación", "argumentación", "redacción",
    "cálculo", "responsabilidad",
]

# Alias de intereses aprobados por el equipo: {alias: [intereses canónicos]}.
# Vacío a propósito: nada se infiere hasta que el equipo lo apruebe.
ALIAS_APROBADOS: dict[str, list[str]] = {}

# Ciudad -> región (guía de desarrollo, sección 5.2).
MAPA_REGIONES = {
    "Lima": "Lima", "Arequipa": "Arequipa", "Trujillo": "La Libertad",
    "Cusco": "Cusco", "Piura": "Piura", "Huancayo": "Junín",
    "Iquitos": "Loreto", "Chiclayo": "Lambayeque", "Puno": "Puno",
}


def lista(texto) -> list[str]:
    return [t.strip() for t in str(texto).split(";") if t.strip()]


def convertir_carrera(fila: dict) -> tuple[str, dict]:
    """Convierte una fila del CSV en (carrera_id, datos del catálogo)."""
    pmin = int(fila["pension_mensual_min_soles_ref"])
    pmax = int(fila["pension_mensual_max_soles_ref"])
    anios = int(fila["duracion_anios"])
    requisitos = fila["requisitos"].lower()
    datos = {
        "nombre": fila["nombre"],
        "tipo": fila["tipo"],
        "area": fila["area"],
        "duracion_anios": anios,
        "pension_mensual_min_soles_ref": pmin,
        "pension_mensual_max_soles_ref": pmax,
        "requisitos": fila["requisitos"],
        "cursos_relacionados": fila["cursos_relacionados"],
        "intereses_afines": fila["intereses_afines"],
        "salidas_laborales": fila["salidas_laborales"],
        # Derivados (documentados en la guía, sección 5):
        "opcion_publica_o_gratuita": pmin == 0,
        # Costos totales: ESTIMACIONES, no datos del CSV.
        "costo_total_min_est": pmin * MESES_POR_ANIO * anios,
        "costo_total_max_est": pmax * MESES_POR_ANIO * anios,
        "costo_total_es_estimado": True,
        "supuesto_meses_por_anio": MESES_POR_ANIO,
        "nota_costo_total": NOTA_COSTO_TOTAL,
        "admision_muy_competitiva": "muy competitivo" in requisitos,
        "pide_prueba_aptitud": "aptitud" in requisitos,
        "pide_examen_medico": "examen médico" in requisitos,
        "tiene_costos_extra": "costo de" in requisitos,
    }
    return fila["id"], datos


def cargar_catalogo(ruta: Path = RUTA_CARRERAS) -> CatalogoCSV:
    """Carga el catálogo una vez en memoria. Lanza error si falta el CSV o hay IDs duplicados."""
    return CatalogoCSV(ruta, convertir_carrera)


def vocabulario_manantial(catalogo: CatalogoCSV) -> Vocabulario:
    """Vocabulario canónico: todos los intereses afines del catálogo + fortalezas + alias aprobados."""
    intereses = set()
    for datos in catalogo.snapshot().values():
        intereses.update(lista(datos["intereses_afines"]))
    return Vocabulario(intereses, set(FORTALEZAS), ALIAS_APROBADOS)


def mapa_etiquetas_por_area(catalogo) -> dict[str, dict[str, int]]:
    """Devuelve {etiqueta_interes: {area: cantidad_carreras}} a partir del catálogo autorizado."""
    mapa: dict[str, dict[str, int]] = {}
    for _, datos in sorted(catalogo.snapshot().items()):
        area = str(datos.get("area") or "").strip()
        if not area:
            continue
        for etiqueta in lista(datos.get("intereses_afines", "")):
            conteos = mapa.setdefault(etiqueta, {})
            conteos[area] = conteos.get(area, 0) + 1
    return mapa
