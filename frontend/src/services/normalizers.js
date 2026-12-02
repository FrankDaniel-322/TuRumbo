const CAMPOS_SOLICITUD = [
  "intereses",
  "fortalezas",
  "notas",
  "grado",
  "ciudad",
  "preferencia",
  "presupuesto_rango",
  "presupuesto_mensual_soles",
  "preocupacion",
];
const RANGOS_PRESUPUESTO = new Set([
  "0",
  "0-300",
  "0-500",
  "300-600",
  "500-1000",
  "600-1000",
  "1000-1500",
  "1000+",
  "1500+",
  "no-se",
]);
const VALORES_NOTA = new Set(["AD", "A", "B", "C"]);

function textoRecortado(valor, maximo = Infinity) {
  return typeof valor === "string" && valor.trim()
    ? valor.trim().slice(0, maximo)
    : null;
}

function listaDeTextos(valor) {
  return Array.isArray(valor)
    ? valor.filter((item) => typeof item === "string").map((item) => item.trim()).filter(Boolean)
    : null;
}

export function limpiarSolicitud(solicitud = {}) {
  const limpio = {};
  for (const campo of CAMPOS_SOLICITUD) {
    if (!Object.prototype.hasOwnProperty.call(solicitud, campo)) continue;
    const valor = solicitud[campo];
    if (campo === "intereses" || campo === "fortalezas") {
      const lista = listaDeTextos(valor);
      if (lista) limpio[campo] = lista;
    } else if (campo === "notas" && valor && typeof valor === "object") {
      const notas = Object.fromEntries(
        Object.entries(valor).filter(([, nota]) => VALORES_NOTA.has(nota))
      );
      if (Object.keys(notas).length) limpio.notas = notas;
    } else if (["grado", "ciudad", "preferencia"].includes(campo)) {
      const texto = textoRecortado(valor);
      if (texto) limpio[campo] = texto;
    } else if (campo === "preocupacion") {
      const texto = textoRecortado(valor, 1000);
      if (texto) limpio.preocupacion = texto;
    }
  }

  if (Array.isArray(solicitud.escenarios)) {
    limpio.escenarios = solicitud.escenarios
      .filter((escenario) =>
        /^(?:a[1-5]|b[12]_[a-z0-9_]+|c[1-4]|e[1-8])$/.test(
          escenario?.id || ""
        )
      )
      .map((escenario) => {
        const salida = {
          id: escenario.id,
          opciones: Array.isArray(escenario.opciones)
            ? escenario.opciones.filter((opcion) => typeof opcion === "string")
            : [],
        };
        const texto = textoRecortado(escenario.texto_libre, 1000);
        if (texto) salida.texto_libre = texto;
        return salida;
      });
  }

  const presupuesto = solicitud.presupuesto_mensual_soles;
  if (typeof presupuesto === "number" && Number.isFinite(presupuesto) && presupuesto >= 0) {
    limpio.presupuesto_mensual_soles = presupuesto;
    delete limpio.presupuesto_rango;
  } else {
    if (Object.prototype.hasOwnProperty.call(solicitud, "presupuesto_mensual_soles")) {
      delete limpio.presupuesto_mensual_soles;
    }
    if (RANGOS_PRESUPUESTO.has(solicitud.presupuesto_rango)) {
      limpio.presupuesto_rango = solicitud.presupuesto_rango;
    } else {
      delete limpio.presupuesto_rango;
    }
  }

  return limpio;
}

function normalizarCamino(camino) {
  if (!camino || typeof camino !== "object") return camino;
  const salida = { ...camino };
  if (camino.nombre != null) salida.carrera = camino.nombre;
  if (camino.pension_mensual_min_soles_ref != null) {
    salida.pension_min = camino.pension_mensual_min_soles_ref;
  }
  if (camino.pension_mensual_max_soles_ref != null) {
    salida.pension_max = camino.pension_mensual_max_soles_ref;
  }
  if (camino.salidas_laborales != null) salida.salidas = camino.salidas_laborales;
  return salida;
}

function normalizarAclaracion(data) {
  if (data?.aclaracion && typeof data.aclaracion === "object") {
    return data.aclaracion;
  }
  if (data?.necesita_aclaracion === true || data?.pregunta_aclaracion != null) {
    return {
      necesita_aclaracion: data.necesita_aclaracion === true,
      pregunta_aclaracion: data.pregunta_aclaracion ?? null,
      opciones_aclaracion: Array.isArray(data.opciones_aclaracion)
        ? data.opciones_aclaracion
        : [],
      motivo_aclaracion: data.motivo_aclaracion ?? null,
      pregunta_id: data.pregunta_id ?? null,
      preguntas_realizadas: data.preguntas_realizadas ?? 0,
      max_preguntas: data.max_preguntas ?? 3,
      finalizada: data.finalizada ?? false,
      motivo_fin: data.motivo_fin ?? null,
    };
  }
  return null;
}

export function normalizarRespuestaOrientacion(data) {
  if (!data || typeof data !== "object") return data;
  if (data.estado === "apoyo" || data.estado === "error") return data;

  const resultado =
    data.resultado && typeof data.resultado === "object" ? data.resultado : data;
  if (resultado.estado === "apoyo" || resultado.estado === "error") return resultado;

  const caminos = Array.isArray(resultado.caminos)
    ? resultado.caminos.map(normalizarCamino)
    : undefined;
  const familiaOrigen = resultado.textos?.familia ?? resultado.familia;
  const familia =
    typeof familiaOrigen === "string" ? { por_que: familiaOrigen } : familiaOrigen;
  const respuesta = {
    ...resultado,
    ...(caminos ? { caminos } : {}),
    ...(familia != null ? { familia } : {}),
    ...(resultado.textos?.respuesta_preocupacion != null
      ? { respuesta_preocupacion: resultado.textos.respuesta_preocupacion }
      : {}),
    ...(resultado.textos?.intro != null ? { intro: resultado.textos.intro } : {}),
    ...(resultado.textos?.cierre != null ? { cierre: resultado.textos.cierre } : {}),
  };
  const aclaracion =
    normalizarAclaracion(data) ||
    normalizarAclaracion(resultado) ||
    normalizarAclaracion(data.conversacion);
  if (aclaracion) respuesta.aclaracion = aclaracion;
  if (data.continuacion_id != null) respuesta.continuacion_id = data.continuacion_id;
  if (data.conversacion_id != null) respuesta.conversacion_id = data.conversacion_id;
  if (data.banco != null || data.conversacion?.banco != null) {
    respuesta.banco = data.banco || data.conversacion.banco;
  }
  if (data.origen_mock === true || resultado.origen_mock === true) {
    respuesta.origen_mock = true;
  }
  return respuesta;
}
