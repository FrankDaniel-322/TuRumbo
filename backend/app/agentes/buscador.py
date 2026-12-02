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
from app.motor_afinidad import cruzar, pregunta_desempate, seleccionar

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
        """{"carreras": list[Carrera], "pregunta": dict | None}."""
        datos_perfil = {
            "intereses": perfil.intereses,
            "fortalezas": perfil.fortalezas,
            "notas": perfil.notas,
            "presupuesto": perfil.presupuesto_max_soles,
            "preferencia": perfil.preferencia,
            "preocupacion": perfil.preocupacion,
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
            )
            for carrera_id, fila in sel.iterrows()
        ]
        return {"carreras": carreras, "pregunta": pregunta_desempate(todas, sel, self._catalogo)}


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
