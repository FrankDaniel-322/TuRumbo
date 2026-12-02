"""Grounding estructurado por carrera_id: hechos verificados, preferencias e inferencias trazables."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import Field

from app.evidencias import actividades, coincidencias_declaradas
from app.modelos import Carrera, Modelo, Perfil
from app.preocupaciones import categorizar_preocupacion

DATOS_NUNCA_DISPONIBLES = (
    "salarios_egresados",
    "instituciones_especificas",
    "tasa_empleabilidad_garantizada",
)

_PREFIJOS_MOTOR = (
    ("Intereses en común: ", "INF-INT", "inferencia_motor", "motor_afinidad"),
    ("Fortalezas que encajan: ", "INF-FORT", "inferencia_motor", "motor_afinidad"),
    ("Notas en cursos clave: ", "INF-NOTA", "inferencia_motor", "motor_afinidad"),
    ("Asequibilidad: ", "INF-ASEQ", "inferencia_motor", "motor_afinidad"),
    ("Igual de compatible que: ", "INF-EMPATE", "inferencia_motor", "motor_afinidad"),
    ("Alternativa para explorar:", "ABSTENCION", "inferencia_motor", "motor_afinidad"),
)


class EvidenciaTrazable(Modelo):
    """Unidad individual de evidencia asociada de forma unívoca a una carrera."""

    evidencia_id: str = Field(min_length=1, max_length=80)
    carrera_id: str = Field(min_length=1, max_length=30)
    tipo: Literal["hecho", "preferencia", "inferencia_motor"]
    fuente: str = Field(min_length=1, max_length=40)
    texto: str = Field(min_length=1, max_length=400)


class DatosNumericosBackend(Modelo):
    """Cifras referenciales inyectadas por el backend; nunca generadas por el LLM."""

    duracion_anios: int | None = None
    pension_mensual_min_soles_ref: int | None = None
    pension_mensual_max_soles_ref: int | None = None
    nota: str = "Cifras referenciales entregadas directamente por el backend."


class HechosCarreraGrounded(Modelo):
    """Snapshot factual recuperado exactamente por carrera_id desde el catálogo autorizado."""

    carrera_id: str
    verificada_en_repositorio: bool = True
    nombre: str = ""
    tipo: str = ""
    area: str = ""
    requisitos: str = ""
    salidas_laborales: str = ""
    cursos_relacionados: str = ""
    opcion_publica_o_gratuita: bool | None = None
    datos_numericos_backend: DatosNumericosBackend
    datos_no_disponibles: list[str] = Field(default_factory=list)


class CaminoGrounded(Modelo):
    """Paquete trazable por carrera recomendado al Explicador y al Verificador."""

    carrera_id: str
    ranking: int
    opcion_para_explorar: bool
    requiere_abstencion: bool
    hechos: HechosCarreraGrounded
    intereses_compatibles: list[str] = Field(default_factory=list)
    fortalezas_compatibles: list[str] = Field(default_factory=list)
    evidencias_trazables: list[EvidenciaTrazable] = Field(default_factory=list)

    @property
    def evidencia_ids_validos(self) -> list[str]:
        return [e.evidencia_id for e in self.evidencias_trazables]


class PaqueteGrounding(Modelo):
    """Separación explícita entre preferencias del estudiante, hechos del catálogo e inferencias."""

    intereses_vigentes: list[str] = Field(default_factory=list)
    intereses_retirados: list[str] = Field(default_factory=list)
    intereses_no_reconocidos: list[str] = Field(default_factory=list)
    fortalezas_declaradas: list[str] = Field(default_factory=list)
    preferencia_declarada: str | None = None
    presupuesto_conocido: bool = False
    exploratorio: bool = True
    categoria_preocupacion: str = "no_indicada"
    caminos: list[CaminoGrounded] = Field(default_factory=list)

    @property
    def abstencion_global(self) -> bool:
        return all(c.requiere_abstencion for c in self.caminos)

    def por_carrera(self, carrera_id: str) -> CaminoGrounded | None:
        return next((c for c in self.caminos if c.carrera_id == carrera_id), None)


def _entero_opcional(valor: Any) -> int | None:
    if isinstance(valor, bool) or valor is None:
        return None
    if isinstance(valor, (int, float)):
        return int(valor)
    return None


def _extraer_intereses_retirados(perfil: Perfil) -> list[str]:
    retirados = {
        clave.removeprefix("cambio_opinion:")
        for clave in (perfil.evidencias or {})
        if clave.startswith("cambio_opinion:")
    }
    return sorted(retirados - set(perfil.intereses or []))


def _recuperar_datos_carrera(carrera: Carrera, catalogo_repo: dict[str, dict] | None) -> tuple[dict[str, Any], bool]:
    if catalogo_repo is not None:
        if carrera.carrera_id not in catalogo_repo:
            return {}, False
        datos = dict(catalogo_repo[carrera.carrera_id])
        if carrera.datos_catalogo and datos != carrera.datos_catalogo:
            return {}, False
        return datos, True
    datos = dict(carrera.datos_catalogo or {})
    return datos, bool(datos)


def _hechos_carrera(carrera_id: str, datos: dict[str, Any], verificada: bool) -> HechosCarreraGrounded:
    duracion = _entero_opcional(datos.get("duracion_anios"))
    pmin = _entero_opcional(datos.get("pension_mensual_min_soles_ref"))
    pmax = _entero_opcional(datos.get("pension_mensual_max_soles_ref"))
    faltantes = list(DATOS_NUNCA_DISPONIBLES)
    for campo in ("nombre", "tipo", "area", "requisitos", "salidas_laborales", "cursos_relacionados"):
        if not str(datos.get(campo) or "").strip():
            faltantes.append(campo)
    if duracion is None:
        faltantes.append("duracion_anios")
    if pmin is None and pmax is None:
        faltantes.append("pension_referencial")
    return HechosCarreraGrounded(
        carrera_id=carrera_id,
        verificada_en_repositorio=verificada,
        nombre=str(datos.get("nombre") or ""),
        tipo=str(datos.get("tipo") or ""),
        area=str(datos.get("area") or ""),
        requisitos=str(datos.get("requisitos") or ""),
        salidas_laborales=str(datos.get("salidas_laborales") or ""),
        cursos_relacionados=str(datos.get("cursos_relacionados") or ""),
        opcion_publica_o_gratuita=(
            bool(datos["opcion_publica_o_gratuita"])
            if isinstance(datos.get("opcion_publica_o_gratuita"), bool)
            else None
        ),
        datos_numericos_backend=DatosNumericosBackend(
            duracion_anios=duracion,
            pension_mensual_min_soles_ref=pmin,
            pension_mensual_max_soles_ref=pmax,
        ),
        datos_no_disponibles=faltantes,
    )


def _evidencia_motor(cid: str, texto: str, alertas_idx: list[int], metas_idx: list[int]) -> EvidenciaTrazable:
    for prefijo, sufijo, tipo, fuente in _PREFIJOS_MOTOR:
        if texto.startswith(prefijo):
            return EvidenciaTrazable(
                evidencia_id=f"EV-{cid}-{sufijo}",
                carrera_id=cid,
                tipo=tipo,
                fuente=fuente,
                texto=texto,
            )
    if texto.startswith("Alerta: "):
        alertas_idx[0] += 1
        return EvidenciaTrazable(
            evidencia_id=f"EV-{cid}-ALERT-{alertas_idx[0]:02d}",
            carrera_id=cid,
            tipo="hecho",
            fuente="catalogo_por_id",
            texto=texto,
        )
    metas_idx[0] += 1
    return EvidenciaTrazable(
        evidencia_id=f"EV-{cid}-META-{metas_idx[0]:02d}",
        carrera_id=cid,
        tipo="inferencia_motor",
        fuente="motor_afinidad",
        texto=texto,
    )


def _construir_evidencias_camino(
    perfil: Perfil,
    carrera: Carrera,
    hechos: HechosCarreraGrounded,
    intereses_match: list[str],
    fortalezas_match: list[str],
    requiere_abstencion: bool,
) -> list[EvidenciaTrazable]:
    cid = carrera.carrera_id
    evidencias: list[EvidenciaTrazable] = []
    if hechos.nombre or hechos.tipo or hechos.area or hechos.salidas_laborales or hechos.requisitos:
        resumen = "; ".join(
            parte
            for parte in (
                f"nombre={hechos.nombre}" if hechos.nombre else "",
                f"tipo={hechos.tipo}" if hechos.tipo else "",
                f"area={hechos.area}" if hechos.area else "",
                f"salidas={hechos.salidas_laborales}" if hechos.salidas_laborales else "",
            )
            if parte
        )
        evidencias.append(
            EvidenciaTrazable(
                evidencia_id=f"EV-{cid}-HECHO-CAT",
                carrera_id=cid,
                tipo="hecho",
                fuente="catalogo_por_id",
                texto=resumen or "Registro verificado en catálogo",
            )
        )
    for idx, interes in enumerate(intereses_match, 1):
        evidencias.append(
            EvidenciaTrazable(
                evidencia_id=f"EV-{cid}-PREF-INT-{idx:02d}",
                carrera_id=cid,
                tipo="preferencia",
                fuente="perfil_estudiante",
                texto=f"Interés activo declarado: {interes}",
            )
        )
    if fortalezas_match:
        evidencias.append(
            EvidenciaTrazable(
                evidencia_id=f"EV-{cid}-PREF-FORT",
                carrera_id=cid,
                tipo="preferencia",
                fuente="perfil_estudiante",
                texto=f"Fortalezas declaradas vinculadas con: {', '.join(fortalezas_match)}",
            )
        )
    alertas_idx = [0]
    metas_idx = [0]
    for texto in carrera.evidencias:
        ev = _evidencia_motor(cid, texto, alertas_idx, metas_idx)
        if not any(x.evidencia_id == ev.evidencia_id for x in evidencias):
            evidencias.append(ev)
    if requiere_abstencion and not any(x.evidencia_id.endswith("-ABSTENCION") for x in evidencias):
        evidencias.append(
            EvidenciaTrazable(
                evidencia_id=f"EV-{cid}-ABSTENCION",
                carrera_id=cid,
                tipo="inferencia_motor",
                fuente="regla_abstencion",
                texto="Sin evidencias declaradas de afinidad: abstenerse de afirmar coincidencia y proponer exploración.",
            )
        )
    return evidencias


def construir_grounding(
    perfil: Perfil,
    recomendaciones: list[Carrera],
    repositorio=None,
) -> PaqueteGrounding:
    """Construye el paquete de grounding verificable y trazable por carrera_id."""
    catalogo_repo = (
        repositorio.obtener([c.carrera_id for c in recomendaciones])
        if repositorio is not None
        else None
    )
    intereses_retirados = _extraer_intereses_retirados(perfil)
    caminos: list[CaminoGrounded] = []
    for carrera in recomendaciones:
        datos, verificada = _recuperar_datos_carrera(carrera, catalogo_repo)
        hechos = _hechos_carrera(carrera.carrera_id, datos, verificada)
        intereses_match, fortalezas_match = coincidencias_declaradas(perfil, carrera)
        if not intereses_match and not carrera.opcion_para_explorar:
            comunes = actividades(carrera.evidencias, "Intereses en común: ")
            intereses_match = [i for i in perfil.intereses if i in comunes]
        requiere_abstencion = bool(
            carrera.opcion_para_explorar
            or (not intereses_match and not fortalezas_match)
        )
        evidencias_trazables = _construir_evidencias_camino(
            perfil,
            carrera,
            hechos,
            intereses_match,
            fortalezas_match,
            requiere_abstencion,
        )
        caminos.append(
            CaminoGrounded(
                carrera_id=carrera.carrera_id,
                ranking=carrera.ranking,
                opcion_para_explorar=bool(carrera.opcion_para_explorar),
                requiere_abstencion=requiere_abstencion,
                hechos=hechos,
                intereses_compatibles=intereses_match,
                fortalezas_compatibles=fortalezas_match,
                evidencias_trazables=evidencias_trazables,
            )
        )
    return PaqueteGrounding(
        intereses_vigentes=list(perfil.intereses),
        intereses_retirados=intereses_retirados,
        intereses_no_reconocidos=list(perfil.desconocidos),
        fortalezas_declaradas=list(perfil.fortalezas),
        preferencia_declarada=perfil.preferencia,
        presupuesto_conocido=perfil.presupuesto_max_soles is not None,
        exploratorio=bool(perfil.exploratorio),
        categoria_preocupacion=categorizar_preocupacion(perfil.preocupacion),
        caminos=caminos,
    )
