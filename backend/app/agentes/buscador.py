"""Buscador determinista (Rol A): implementa el protocolo `Buscador` de interfaces.py.

No llama a ningún modelo. El ranking y los puntajes salen de motor_afinidad;
los datos de cada carrera salen del repositorio, para que verificar_datos()
compare exactamente lo mismo.
"""
import pandas as pd

from app.modelos import Carrera, Perfil
from app.motor_afinidad import cruzar, top3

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
        datos_perfil = {
            "intereses": perfil.intereses,
            "fortalezas": perfil.fortalezas,
            "notas": perfil.notas,
            "presupuesto": perfil.presupuesto_max_soles,
            "preferencia": perfil.preferencia,
        }
        resultado = top3(cruzar(self._catalogo, datos_perfil))
        datos = self.repositorio.obtener(list(resultado.index))
        return [
            Carrera(
                carrera_id=carrera_id,
                ranking=int(fila["ranking"]),
                puntaje=float(fila["puntaje_total"]),
                datos_catalogo=datos[carrera_id],
                evidencias=_evidencias(fila, datos[carrera_id]),
                opcion_para_explorar=bool(fila["opcion_para_explorar"]),
            )
            for carrera_id, fila in resultado.iterrows()
        ]


def _evidencias(fila: pd.Series, datos: dict) -> list[str]:
    ev = []
    if fila["intereses_en_comun"]:
        ev.append(f"Intereses en común: {fila['intereses_en_comun']}")
    if fila["fortalezas_que_encajan"]:
        ev.append(f"Fortalezas que encajan: {fila['fortalezas_que_encajan']}")
    if fila["notas_en_cursos_clave"]:
        ev.append(f"Notas en cursos clave: {fila['notas_en_cursos_clave']}")
    if fila["asequibilidad"] != "presupuesto no indicado":
        ev.append(f"Asequibilidad: {fila['asequibilidad']}")
    ev.extend(f"Alerta: {texto}" for clave, texto in ALERTAS if datos.get(clave))
    if fila["no_evaluados"]:
        ev.append(f"No evaluado por falta de datos: {fila['no_evaluados']}")
    if fila["opcion_para_explorar"]:
        ev.append("Opción para explorar: baja afinidad con los intereses declarados")
    return ev
