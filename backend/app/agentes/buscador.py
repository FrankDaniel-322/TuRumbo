"""Buscador determinista (Rol A): implementa el protocolo `Buscador` de interfaces.py.

No llama a ningún modelo. El ranking y los puntajes salen de motor_afinidad;
los datos de cada carrera salen del repositorio, para que verificar_datos()
compare exactamente lo mismo.

`buscar(perfil)` cumple el protocolo y devuelve las carreras.
`buscar_con_pregunta(perfil)` además devuelve, si hace falta, los datos de una
pregunta opcional de desempate. Responderla nunca es requisito para tener resultados.
"""
import pandas as pd

from app.modelos import Carrera, Perfil
from app.motor_afinidad import (DATO_DE_CRITERIO, UMBRAL_COBERTURA, aviso_preferencia, cruzar, lista,
                                pregunta_desempate, seleccionar)

ALERTAS = [
    ("admision_muy_competitiva", "Admisión muy competitiva"),
    ("pide_prueba_aptitud", "Pide prueba de aptitud"),
    ("pide_examen_medico", "Pide examen médico para prácticas"),
    ("tiene_costos_extra", "Tiene costos extra (materiales o instrumental)"),
]


class Buscador:
    def __init__(self, repositorio):
        """`repositorio` debe ofrecer snapshot() y obtener(ids), como CatalogoEnMemoria/CatalogoCSV."""
        self.repositorio = repositorio
        self._catalogo = pd.DataFrame.from_dict(repositorio.snapshot(), orient="index")

    def buscar(self, perfil: Perfil) -> list[Carrera]:
        return self.buscar_con_pregunta(perfil)["carreras"]

    def buscar_con_pregunta(self, perfil: Perfil) -> dict:
        """Resultado completo del Buscador (ver docs/cambios-buscador-rol-a.md):

        - carreras: list[Carrera] (lo mismo que buscar()).
        - pregunta: dict | None. Pregunta opcional de desempate; nunca obligatoria.
        - niveles: {carrera_id: nivel}. Las carreras igual de compatibles comparten nivel,
          para mostrarlas lado a lado; ranking sigue siendo 1, 2, 3.
        - cobertura: {carrera_id: 0..1}. Proporción de criterios que se pudo evaluar.
        - informacion_parcial: bool. True si alguna carrera tiene cobertura < UMBRAL_COBERTURA.
        - datos_faltantes: list[str]. Datos del perfil que conviene pedir al estudiante.
        - avisos: list[str]. Mensajes para el estudiante (preferencias no evaluables,
          información parcial).
        """
        datos_perfil = {
            "intereses": perfil.intereses,
            "fortalezas": perfil.fortalezas,
            "notas": perfil.notas,
            "presupuesto": perfil.presupuesto_max_soles,
            "preferencia": perfil.preferencia,
            "preocupacion": perfil.preocupacion,  # solo desempata (costo/duración); no altera puntajes
        }
        todas, sel = seleccionar(cruzar(self._catalogo, datos_perfil))
        datos = self.repositorio.obtener(list(sel.index))
        carreras = [
            Carrera(
                carrera_id=carrera_id,
                ranking=int(fila["ranking"]),
                puntaje=float(fila["puntaje_total"]),
                datos_catalogo=datos[carrera_id],
                evidencias=_evidencias(carrera_id, fila, datos, sel),
                opcion_para_explorar=bool(fila["opcion_para_explorar"]),
            )
            for carrera_id, fila in sel.iterrows()
        ]
        cobertura = {cid: float(fila["cobertura"]) for cid, fila in sel.iterrows()}
        faltantes = []
        for criterio in DATO_DE_CRITERIO:
            if any(criterio in lista(fila["no_evaluados"]) for _, fila in sel.iterrows()):
                faltantes.append(DATO_DE_CRITERIO[criterio])
        parcial = min(cobertura.values()) < UMBRAL_COBERTURA
        avisos = []
        aviso_pref = aviso_preferencia(perfil.preferencia)
        if aviso_pref:
            avisos.append(aviso_pref)
        if parcial:
            avisos.append("Recomendación con información parcial: completa tus datos de "
                          f"{', '.join(faltantes)} para afinarla.")
        return {
            "carreras": carreras,
            "pregunta": pregunta_desempate(todas, sel, self._catalogo),
            "niveles": _niveles(sel),
            "cobertura": cobertura,
            "informacion_parcial": parcial,
            "datos_faltantes": faltantes,
            "avisos": avisos,
        }


def _niveles(sel: pd.DataFrame) -> dict[str, int]:
    """Nivel de compatibilidad: las carreras afines en empate absoluto comparten nivel."""
    niveles, nivel, grupo_previo = {}, 0, None
    for carrera_id, fila in sel.iterrows():
        grupo = fila["grupo_empate"] if pd.notna(fila["grupo_empate"]) and not fila["opcion_para_explorar"] else None
        if grupo is None or grupo != grupo_previo:
            nivel += 1
        niveles[carrera_id] = nivel
        grupo_previo = grupo
    return niveles


def _evidencias(carrera_id: str, fila: pd.Series, datos: dict, sel: pd.DataFrame) -> list[str]:
    propios = datos[carrera_id]
    ev = []
    if fila["intereses_en_comun"]:
        ev.append(f"Intereses en común: {fila['intereses_en_comun']}")
    if fila["fortalezas_que_encajan"]:
        ev.append(f"Fortalezas que encajan: {fila['fortalezas_que_encajan']}")
    if fila["notas_en_cursos_clave"]:
        ev.append(f"Notas en cursos clave: {fila['notas_en_cursos_clave']}")
    if fila["asequibilidad"] != "presupuesto no indicado":
        ev.append(f"Asequibilidad: {fila['asequibilidad']}")
    ev.extend(f"Alerta: {texto}" for clave, texto in ALERTAS if propios.get(clave))
    if fila["no_evaluados"]:
        ev.append(f"No evaluado por falta de datos: {fila['no_evaluados']}")
    ev.append(f"Cobertura de datos: {round(fila['cobertura'] * 100)} % de los criterios")
    if pd.notna(fila["grupo_empate"]) and not fila["opcion_para_explorar"]:
        iguales = [f"{datos[otra]['nombre']} ({otra})" for otra in sel.index
                   if otra != carrera_id and sel.loc[otra, "grupo_empate"] == fila["grupo_empate"]]
        if iguales:
            ev.append(f"Igual de compatible que: {'; '.join(iguales)}")
    if fila["opcion_para_explorar"]:
        if pd.isna(fila["afinidad_intereses"]) and pd.isna(fila["afinidad_fortalezas"]):
            ev.append("Alternativa para explorar: no hay datos suficientes para calcular afinidad")
        else:
            ev.append("Alternativa para explorar: no coincide con los intereses ni las fortalezas declarados")
    return ev
