"""Laboratorio visual de validación (solo desarrollo; desactivado por defecto).

Mientras respondes las preguntas en el frontend, esta página muestra cómo cambia el
ranking de las 10 mejores carreras, con el aporte de cada criterio y los pesos. Lee la
sesión de conversación del backend, sin modificarla.

Se activa con TURUMBO_LABORATORIO=true y se abre en http://127.0.0.1:8000/laboratorio.
Expone puntajes y criterios internos, que el contrato público NUNCA devuelve: no
activarlo en un servidor accesible por estudiantes.
"""
import math
from pathlib import Path

import pandas as pd
from fastapi.responses import HTMLResponse, JSONResponse

from app.motor_afinidad import PESOS, UMBRAL_COBERTURA, cruzar, seleccionar

PAGINA = Path(__file__).with_name("laboratorio.html")
COLUMNA_DE_CRITERIO = {
    "intereses": "afinidad_intereses", "fortalezas": "afinidad_fortalezas", "academico": "afinidad_academica",
    "asequibilidad": "puntaje_asequibilidad", "preferencia": "ajuste_preferencia",
}
TOP = 10


def _num(valor):
    if valor is None or (isinstance(valor, float) and math.isnan(valor)):
        return None
    return float(valor) if not isinstance(valor, str) else valor


def _perfil_actual(flujo, sesion):
    """Perfil vigente: el de la aclaración si ya hay resultados; si no, el construido con lo respondido."""
    aclaracion = getattr(sesion, "_aclaracion", None)
    if aclaracion is not None and aclaracion.perfil is not None:
        return aclaracion.perfil
    return flujo.analista.analizar(sesion._construir_solicitud(reinterpretar_texto=False))


def _fila(carrera_id, f, catalogo, posicion_top3, pos_puntaje):
    valores = {k: _num(f[c]) for k, c in COLUMNA_DE_CRITERIO.items()}
    peso = sum(PESOS[k] for k, v in valores.items() if v is not None)
    componentes = {k: (None if v is None else {"valor": round(v, 3),
                                                "aporte": round(PESOS[k] * v / peso, 4) if peso else 0.0})
                   for k, v in valores.items()}
    return {
        "carrera_id": carrera_id, "nombre": catalogo.loc[carrera_id, "nombre"], "tipo": f["tipo"],
        "area": catalogo.loc[carrera_id, "area"], "puntaje": _num(f["puntaje_total"]),
        "cobertura": _num(f["cobertura"]), "posicion_puntaje": pos_puntaje, "posicion_top3": posicion_top3,
        "exploratoria": bool(f.get("opcion_para_explorar", False)), "asequibilidad": f["asequibilidad"],
        "intereses_en_comun": f["intereses_en_comun"], "empate": isinstance(f["grupo_empate"], str),
        "no_evaluados": f["no_evaluados"], "componentes": componentes,
    }


def instantanea(flujo, sesion) -> dict:
    perfil = _perfil_actual(flujo, sesion)
    catalogo = pd.DataFrame.from_dict(flujo.repositorio.snapshot(), orient="index")
    datos = {"intereses": perfil.intereses, "fortalezas": perfil.fortalezas, "notas": perfil.notas,
             "presupuesto": perfil.presupuesto_max_soles, "preferencia": perfil.preferencia,
             "preocupacion": perfil.preocupacion}
    todas, sel = seleccionar(cruzar(catalogo, datos))
    posicion_top3 = {cid: int(r) for cid, r in zip(sel.index, sel["ranking"])}
    exploratorias = set(sel.index[sel["opcion_para_explorar"]])
    ids = list(todas.index[:TOP]) + [c for c in sel.index if c not in list(todas.index[:TOP])]
    filas = []
    for cid in ids:
        f = todas.loc[cid].copy()
        f["opcion_para_explorar"] = cid in exploratorias
        filas.append(_fila(cid, f, catalogo, posicion_top3.get(cid), list(todas.index).index(cid) + 1))
    vista = sesion.vista()
    aclaracion = vista.get("aclaracion")
    historial = getattr(sesion, "_historial", [])
    return {
        "progreso": vista["progreso"], "estado": vista["estado_conversacion"],
        "area": vista.get("area_adaptativa"),
        "puntajes_area": (getattr(sesion, "_detalle_area_adaptativa", None) or {}).get("puntajes_area"),
        "ultima_pregunta": historial[-1]["pregunta_id"] if historial else None,
        "aclaracion": aclaracion,
        "perfil": {"intereses": perfil.intereses, "fortalezas": perfil.fortalezas, "notas": perfil.notas,
                   "presupuesto_max_soles": perfil.presupuesto_max_soles, "preferencia": perfil.preferencia,
                   "desconocidos": perfil.desconocidos},
        "pesos": PESOS, "umbral_cobertura": UMBRAL_COBERTURA, "filas": filas,
    }


def registrar_laboratorio(app) -> None:
    @app.get("/laboratorio", include_in_schema=False)
    async def pagina():
        return HTMLResponse(PAGINA.read_text(encoding="utf-8"))

    @app.get("/api/laboratorio/sesiones", include_in_schema=False)
    async def sesiones():
        almacen = app.state.sesiones_chat
        with almacen._lock:
            items = list(almacen._items.items())
        salida = []
        for identificador, (_, sesion) in reversed(items):  # la más reciente primero
            vista = sesion.vista()
            salida.append({"id": identificador, "respondidas": vista["progreso"]["respondidas"],
                           "total": vista["progreso"]["total"], "estado": vista["estado_conversacion"],
                           "area": vista.get("area_adaptativa")})
        return salida

    @app.get("/api/laboratorio/sesiones/{identificador}", include_in_schema=False)
    async def sesion(identificador: str):
        sesion = app.state.sesiones_chat.obtener(identificador)
        if sesion is None or app.state.flujo is None:
            return JSONResponse(status_code=404, content={"error": "sesión no encontrada o caducada"})
        try:
            return instantanea(app.state.flujo, sesion)
        except Exception as exc:  # herramienta de desarrollo: se muestra el motivo
            return JSONResponse(status_code=500, content={"error": f"{type(exc).__name__}: {exc}"})
