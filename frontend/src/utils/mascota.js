import rumboArte from "../assets/mascota/rumbo_arte.png";
import rumboIndustria from "../assets/mascota/rumbo_industria.png";
import rumboIngenieria from "../assets/mascota/rumbo_ingenieria.png";
import rumboNegocios from "../assets/mascota/rumbo_negocios.png";
import rumboSalud from "../assets/mascota/rumbo_salud.png";
import rumboServicios from "../assets/mascota/rumbo_servicios.png";
import rumboSociales from "../assets/mascota/rumbo_sociales.png";
import rumboTecnologia from "../assets/mascota/rumbo_tecnologia.png";
import rumboNeutro from "../assets/mascota/rumbo_neutro.png";
import rumboFrente from "../assets/mascota/rumbo_frente.png";
import rumboPiensa from "../assets/mascota/rumbo_piensa.png";
import rumboCelebra from "../assets/mascota/rumbo_celebra.png";
import rumboSaluda from "../assets/mascota/rumbo_saluda.png";
import rumboSenala from "../assets/mascota/rumbo_senala.png";

export const ATUENDOS_SPRITES = {
  arte: rumboArte,
  industria: rumboIndustria,
  ingenieria: rumboIngenieria,
  negocios: rumboNegocios,
  salud: rumboSalud,
  servicios: rumboServicios,
  sociales: rumboSociales,
  tecnologia: rumboTecnologia,
};

const ATUENDOS_POR_AREA = {
  tecnologia: "tecnologia",
  ingenieria: "ingenieria",
  salud: "salud",
  negocios: "negocios",
  "sociales y comunicacion": "sociales",
  "arte y diseno": "arte",
  industria: "industria",
  servicios: "servicios",
};

export const POSES_SPRITES = {
  neutro: rumboNeutro,
  frente: rumboFrente,
  piensa: rumboPiensa,
  celebra: rumboCelebra,
  saluda: rumboSaluda,
  senala: rumboSenala,
};

const AREAS_ORDENADAS = [
  "tecnologia",
  "ingenieria",
  "salud",
  "negocios",
  "sociales",
  "arte",
  "industria",
  "servicios",
];

const AREA_POR_TAG = {
  tecnologia: "tecnologia",
  redes: "tecnologia",
  "resolver problemas": "tecnologia",
  "reparar equipos": "ingenieria",
  "armar cosas": "ingenieria",
  "seguridad digital": "tecnologia",
  "ayudar a personas": "salud",
  ensenar: "sociales",
  dibujar: "arte",
  leer: "sociales",
  numeros: "negocios",
  datos: "negocios",
  analizar: "negocios",
  negocios: "negocios",
  emprender: "negocios",
  liderar: "negocios",
  organizar: "negocios",
  diseno: "arte",
  creatividad: "arte",
  "redes sociales": "sociales",
  medios: "sociales",
  cocinar: "servicios",
  alimentacion: "servicios",
  "atender personas": "servicios",
  comunidad: "sociales",
  programar: "tecnologia",
  "crear aplicaciones": "tecnologia",
  robotica: "ingenieria",
  circuitos: "ingenieria",
  maquinas: "industria",
  "trabajo manual de precision": "industria",
  construccion: "ingenieria",
  naturaleza: "industria",
  "medio ambiente": "industria",
  "trabajo de campo": "industria",
  "contar historias": "arte",
  escuchar: "salud",
  salud: "salud",
  justicia: "sociales",
  debatir: "sociales",
  sociedad: "sociales",
  deporte: "servicios",
  viajar: "servicios",
  logica: "tecnologia",
  paciencia: "salud",
  empatia: "salud",
  constancia: "industria",
  "comunicacion visual": "arte",
  sociabilidad: "sociales",
  ingles: "servicios",
  iniciativa: "negocios",
  "trabajo manual": "industria",
  curiosidad: "ingenieria",
  observacion: "salud",
  argumentacion: "sociales",
  redaccion: "arte",
  calculo: "ingenieria",
  responsabilidad: "servicios",
};

function normalizarClave(valor) {
  return typeof valor === "string"
    ? valor
        .normalize("NFD")
        .replace(/[\u0300-\u036f]/g, "")
        .trim()
        .toLowerCase()
    : "";
}

function obtenerValorPropio(objeto, clave) {
  return Object.prototype.hasOwnProperty.call(objeto, clave)
    ? objeto[clave]
    : null;
}

export function resolverSpriteMascota({ atuendo, pose, area } = {}) {
  const atuendoDirecto = obtenerValorPropio(
    ATUENDOS_SPRITES,
    normalizarClave(atuendo)
  );
  const atuendoDeArea = obtenerValorPropio(
    ATUENDOS_POR_AREA,
    normalizarClave(area)
  );
  const atuendoCanonico =
    atuendoDirecto ||
    (atuendoDeArea
      ? obtenerValorPropio(ATUENDOS_SPRITES, atuendoDeArea)
      : null);
  if (atuendoCanonico) return atuendoCanonico;

  return (
    obtenerValorPropio(POSES_SPRITES, normalizarClave(pose)) ||
    POSES_SPRITES.neutro
  );
}

export function calcularTendenciaMascota(
  respuestas,
  catalogo,
  { excluirEscenarioId = null, incluirFortalezas = true } = {}
) {
  const conteoAreas = Object.fromEntries(AREAS_ORDENADAS.map((area) => [area, 0]));
  const escenariosCatalogo = Array.isArray(catalogo?.escenarios)
    ? catalogo.escenarios
    : [];
  const escenariosRespuesta = Array.isArray(respuestas?.escenarios)
    ? respuestas.escenarios
    : [];
  let hayRespuestasPrevias = false;

  const sumarTag = (tag) => {
    const area = obtenerValorPropio(AREA_POR_TAG, normalizarClave(tag));
    if (area) conteoAreas[area] += 1;
  };

  for (const respuesta of escenariosRespuesta) {
    if (respuesta?.id === excluirEscenarioId) continue;

    const escenario = escenariosCatalogo.find((item) => item.id === respuesta?.id);
    const opcionesSeleccionadas = Array.isArray(respuesta?.opciones)
      ? Array.from(new Set(respuesta.opciones))
      : [];
    const etiquetasExtra = Array.isArray(respuesta?.etiquetas_extra)
      ? Array.from(new Set(respuesta.etiquetas_extra))
      : [];
    if (
      opcionesSeleccionadas.length > 0 ||
      etiquetasExtra.length > 0 ||
      Boolean(respuesta?.texto_libre?.trim())
    ) {
      hayRespuestasPrevias = true;
    }

    for (const opcionId of opcionesSeleccionadas) {
      const opcion = escenario?.opciones?.find((item) => item.id === opcionId);
      if (Array.isArray(opcion?.tags)) {
        for (const tag of opcion.tags) sumarTag(tag);
      }
    }

    for (const tag of etiquetasExtra) sumarTag(tag);
  }

  const fortalezas = incluirFortalezas && Array.isArray(respuestas?.fortalezas)
    ? Array.from(new Set(respuestas.fortalezas))
    : [];
  if (fortalezas.length > 0) hayRespuestasPrevias = true;
  for (const fortaleza of fortalezas) sumarTag(fortaleza);

  if (!hayRespuestasPrevias) {
    return {
      atuendo: null,
      pose: "saluda",
      conteoAreas,
      areaDominante: null,
    };
  }

  const areasOrdenadasPorPuntos = AREAS_ORDENADAS
    .map((area, orden) => ({ area, orden, puntos: conteoAreas[area] }))
    .sort((a, b) => b.puntos - a.puntos || a.orden - b.orden);
  const areaGanadora = areasOrdenadasPorPuntos[0];
  if (areaGanadora.puntos === 0) {
    return {
      atuendo: null,
      pose: "neutro",
      conteoAreas,
      areaDominante: null,
    };
  }

  return {
    atuendo: areaGanadora.area,
    pose:
      areaGanadora.puntos > areasOrdenadasPorPuntos[1].puntos
        ? "senala"
        : "neutro",
    conteoAreas,
    areaDominante: areaGanadora.area,
  };
}
