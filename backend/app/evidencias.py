"""Lee evidencias del contrato del Buscador sin calcular ni modificar afinidades."""


def actividades(evidencias: list[str], prefijo: str) -> set[str]:
    return {item.strip() for evidencia in evidencias if evidencia.startswith(prefijo)
            for item in evidencia.removeprefix(prefijo).split(';') if item.strip()}


def coincidencias_declaradas(perfil, carrera) -> tuple[list[str], list[str]]:
    intereses_backend = actividades(carrera.evidencias, 'Intereses en común: ')
    intereses = [i for i in perfil.intereses if i in carrera.evidencias or i in intereses_backend]
    # A entrega actividades a las que mapeó fortalezas, no necesariamente el nombre
    # original de la fortaleza. No se deducen nuevos puentes ni rasgos del estudiante.
    fortalezas = sorted(actividades(carrera.evidencias, 'Fortalezas que encajan: ')) if perfil.fortalezas else []
    return intereses, fortalezas
