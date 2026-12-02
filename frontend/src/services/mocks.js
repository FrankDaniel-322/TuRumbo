import {
  crearMockOrientacion,
  MOCK_ACLARACION_INICIAL,
  MOCK_BANCO_DEMO,
  MOCK_ORIENTACION_CONTRATO,
  MOCK_PERFILES_DEMO,
  MENSAJE_APOYO_OFICIAL,
} from "../data/mockContratos";

const conversaciones = new Map();
const aclaraciones = new Map();
let siguienteConversacion = 1;

const respuestasAclaracion = [
  MOCK_ACLARACION_INICIAL,
  {
    ...MOCK_ACLARACION_INICIAL,
    pregunta_id: "demo-2",
    pregunta_aclaracion:
      "¿Cuál de estas actividades relacionadas con las alternativas te interesa explorar?",
    opciones_aclaracion: [
      { id: "o1", etiqueta: "crear prototipos" },
      { id: "o2", etiqueta: "explorar materiales" },
    ],
    motivo_aclaracion: "informacion_insuficiente",
  },
  {
    ...MOCK_ACLARACION_INICIAL,
    pregunta_id: "demo-3",
    pregunta_aclaracion:
      "¿Cuál de estos montos declararías como tu máximo mensual educativo en soles?",
    opciones_aclaracion: [
      { id: "o1", etiqueta: "0 soles mensuales" },
      { id: "o2", etiqueta: "175 soles mensuales" },
    ],
    motivo_aclaracion: "informacion_insuficiente",
  },
];

const MENSAJES_ERROR = {
  409: "La solicitud ya fue procesada o el turno dejó de estar vigente.",
  410: "Esta sesión ya no está disponible.",
  422: "Revisa los campos enviados y evita incluir datos personales.",
  503: "No pudimos preparar una orientación verificada. Intenta nuevamente.",
};

function errorMock(status, code = null) {
  const error = new Error(MENSAJES_ERROR[status] || "No se pudo completar la solicitud.");
  error.status = status;
  error.code = code;
  error.tipoError = status === 422 ? "validacion"
    : status === 503 ? "no_disponible"
      : status === 409 ? "conflicto"
        : status === 410 ? "expirada"
          : [404, 405, 501].includes(status) ? "no_implementado" : null;
  error.endpointUnavailable = [404, 405, 501].includes(status);
  return error;
}

function alerta(texto) {
  return /(matarme|suicid|quitarme la vida|hacerme daño|hacerme dano|autolesi|no quiero vivir|me pegan|me golpean|abus)/i.test(
    texto || ""
  );
}

function simularOrientacion(body, ofrecerAclaracion) {
  if (
    typeof body?.presupuesto_mensual_soles === "number" &&
    body.presupuesto_mensual_soles < 0
  ) {
    throw errorMock(422, "ENTRADA_INVALIDA");
  }
  if (alerta(body?.preocupacion)) return { estado: "apoyo", mensaje: MENSAJE_APOYO_OFICIAL };
  const mock = crearMockOrientacion({
    ofrecerAclaracion,
    exploratoria: !body?.intereses?.length && !body?.fortalezas?.length,
  });
  if (!ofrecerAclaracion) return mock;
  const continuacionId = `demo-aclaracion-${Date.now()}-${Math.random()}`;
  aclaraciones.set(continuacionId, {
    resultado: mock.resultado,
    aclaracion: mock.aclaracion,
    finalizada: false,
  });
  return { ...mock, continuacion_id: continuacionId };
}

function iniciarConversacion() {
  const id = `demo-conversacion-${siguienteConversacion++}`;
  const sesion = { indice: 0, turno_id: "demo-0", orientada: false };
  conversaciones.set(id, sesion);
  return {
    estado_conversacion: "entrevistando",
    reaccion_rumbo:
      "Hola, soy Rumbo. Vamos a explorar lo que te interesa, a tu ritmo. Esta es una demo con preguntas provisionales.",
    transicion: "",
    siguiente_pregunta: MOCK_BANCO_DEMO.preguntas[0],
    turno_id: sesion.turno_id,
    progreso: { respondidas: 0, total: MOCK_BANCO_DEMO.preguntas.length },
    banco: {
      version: MOCK_BANCO_DEMO.version,
      demostracion: MOCK_BANCO_DEMO.demostracion,
    },
    conversacion_id: id,
    atuendo: "neutro",
    pose: "saluda",
    origen_mock: true,
  };
}

function responderConversacion(id, body) {
  const sesion = conversaciones.get(id);
  if (!sesion) throw errorMock(410);
  const pregunta = MOCK_BANCO_DEMO.preguntas[sesion.indice];
  if (
    !pregunta ||
    body?.turno_id !== sesion.turno_id ||
    body?.pregunta_id !== pregunta.id
  ) {
    throw errorMock(409);
  }
  const texto = String(body.texto_libre || "").trim();
  if (alerta(texto)) {
    return { estado: "apoyo", estado_conversacion: "apoyo", mensaje: MENSAJE_APOYO_OFICIAL };
  }
  if (texto && /\b(duda|no entiendo|qué significa|que significa|explícame|explicame)\b/i.test(texto)) {
    return {
      estado_conversacion: "entrevistando",
      esperando_respuesta_misma_pregunta: true,
      duda_resuelta:
        "La pregunta busca conocer qué actividad te gustaría explorar; no hay una respuesta correcta.",
      reaccion_rumbo:
        "Claro, te explico. No hay respuestas correctas: elige lo que te dé curiosidad o cuéntame con tus palabras.",
      siguiente_pregunta: pregunta,
      turno_id: sesion.turno_id,
      progreso: { respondidas: sesion.indice, total: MOCK_BANCO_DEMO.preguntas.length },
      origen_mock: true,
    };
  }
  const opciones = Array.isArray(body.opciones) ? body.opciones : [];
  if (
    (body.omitir !== true && !opciones.length && !texto) ||
    (body.omitir === true && (opciones.length || texto || body.notas)) ||
    (texto && texto.length > 1000) ||
    !/^e[1-8]$/.test(body?.pregunta_id) ||
    opciones.some(
      (opcion) => !pregunta.alternativas.some((alternativa) => alternativa.id === opcion)
    )
  ) {
    throw errorMock(422, "ENTRADA_INVALIDA");
  }

  sesion.indice += 1;
  const siguiente = MOCK_BANCO_DEMO.preguntas[sesion.indice];
  if (!siguiente) {
    return {
      estado_conversacion: "lista_para_orientar",
      reaccion_rumbo: "Gracias por compartir tus respuestas. Aquí tienes opciones para explorar.",
      transicion: "Terminamos las preguntas de demostración.",
      progreso: { respondidas: 8, total: 8 },
      banco: { ...MOCK_BANCO_DEMO, preguntas: undefined },
      origen_mock: true,
      atuendo: "tecnologia",
      pose: "celebra",
    };
  }
  sesion.turno_id = `demo-${sesion.indice}`;
  return {
    estado_conversacion: "entrevistando",
    reaccion_rumbo: "Gracias por compartirlo, podemos explorar con calma.",
    transicion: "Con lo que vas contando, sigamos explorando.",
    siguiente_pregunta: siguiente,
    turno_id: sesion.turno_id,
    progreso: { respondidas: sesion.indice, total: MOCK_BANCO_DEMO.preguntas.length },
    banco: {
      version: MOCK_BANCO_DEMO.version,
      demostracion: MOCK_BANCO_DEMO.demostracion,
    },
    origen_mock: true,
    atuendo: "tecnologia",
    pose: "senala",
  };
}

function estadoConversacion(id, sesion) {
  const pregunta = MOCK_BANCO_DEMO.preguntas[sesion.indice] || null;
  return {
    conversacion_id: id,
    estado_conversacion: sesion.orientada
      ? "finalizada"
      : pregunta
        ? "entrevistando"
        : "lista_para_orientar",
    siguiente_pregunta: pregunta,
    turno_id: pregunta ? sesion.turno_id : null,
    progreso: { respondidas: sesion.indice, total: MOCK_BANCO_DEMO.preguntas.length },
    banco: {
      version: MOCK_BANCO_DEMO.version,
      demostracion: MOCK_BANCO_DEMO.demostracion,
    },
    aclaracion: sesion.aclaracion || null,
    resultado: sesion.resultado || null,
    origen_mock: true,
  };
}

function orientarConversacion(id) {
  const sesion = conversaciones.get(id);
  if (!sesion) throw errorMock(410);
  if (sesion.indice !== MOCK_BANCO_DEMO.preguntas.length || sesion.orientada) {
    throw errorMock(409);
  }
  sesion.orientada = true;
  sesion.resultado = { ...MOCK_ORIENTACION_CONTRATO };
  return {
    conversacion_id: id,
    conversacion: {
      ...estadoConversacion(id, sesion),
      estado_conversacion: "finalizada",
    },
    resultado: sesion.resultado,
    origen_mock: true,
  };
}

function continuarAclaracion(id, body) {
  const sesion = aclaraciones.get(id);
  if (!sesion || sesion.finalizada) throw errorMock(410);
  if (body?.pregunta_id !== sesion.aclaracion.pregunta_id) throw errorMock(409);
  if (body.omitir === true) {
    sesion.finalizada = true;
    return {
      resultado: sesion.resultado,
      aclaracion: {
        ...sesion.aclaracion,
        necesita_aclaracion: false,
        pregunta_aclaracion: null,
        opciones_aclaracion: [],
        finalizada: true,
        motivo_fin: "omitida",
      },
      continuacion_id: id,
    };
  }
  if (!sesion.aclaracion.opciones_aclaracion.some((opcion) => opcion.id === body.opcion_id)) {
    throw errorMock(422, "ENTRADA_INVALIDA");
  }
  const siguiente = respuestasAclaracion[sesion.aclaracion.preguntas_realizadas];
  if (siguiente) {
    sesion.aclaracion = {
      ...siguiente,
      preguntas_realizadas: sesion.aclaracion.preguntas_realizadas + 1,
    };
  } else {
    sesion.aclaracion = {
      ...sesion.aclaracion,
      necesita_aclaracion: false,
      pregunta_aclaracion: null,
      opciones_aclaracion: [],
      finalizada: true,
      motivo_fin: "limite",
    };
    sesion.finalizada = true;
  }
  return {
    resultado: sesion.resultado,
    aclaracion: sesion.aclaracion,
    continuacion_id: id,
  };
}

export async function solicitarMock(path, options = {}) {
  const method = (options.method || "GET").toUpperCase();
  if ([422, 503].includes(options.mockStatus)) {
    throw errorMock(
      options.mockStatus,
      options.mockStatus === 422 ? "ENTRADA_INVALIDA" : "ORIENTACION_NO_DISPONIBLE"
    );
  }
  const body = options.body ? JSON.parse(options.body) : {};
  if (method === "GET" && path === "/api/salud") {
    return {
      estado: "ok",
      orientacion_disponible: true,
      demo_disponible: true,
      modo: "mock",
    };
  }

  if (method === "GET" && path === "/api/tutor") {
    return {
      perfiles: Object.entries(MOCK_PERFILES_DEMO).map(([perfilId, perfil]) => ({
        perfil_id: perfilId,
        caminos: perfil.caminos.slice(0, 3).map((camino, indice) => ({
          ranking: camino.ranking ?? indice + 1,
          carrera_id: camino.carrera_id,
          nombre: camino.nombre,
          tipo: camino.tipo,
          opcion_para_explorar: camino.opcion_para_explorar === true,
        })),
      })),
      origen_mock: true,
    };
  }

  if (method === "POST" && path === "/api/reaccion") {
    if (!/^e[1-8]$/.test(body.pregunta_id || "") || !body.texto_libre?.trim() || body.texto_libre.length > 1000) {
      throw errorMock(422, "ENTRADA_INVALIDA");
    }
    if (alerta(body.texto_libre)) {
      return {
        estado: "apoyo",
        mensaje: MENSAJE_APOYO_OFICIAL,
        frase: MENSAJE_APOYO_OFICIAL,
        etiquetas: [],
        alerta_bienestar: true,
      };
    }
    return {
      estado: "reaccion",
      frase: "Gracias por compartirlo. Sigamos explorando lo que te interesa.",
      etiquetas: [],
      alerta_bienestar: false,
    };
  }

  if (method === "POST" && path.startsWith("/api/orientar")) {
    const ofrecerAclaracion = path.includes("ofrecer_aclaracion=true");
    return simularOrientacion(body, ofrecerAclaracion);
  }

  if (method === "POST" && path === "/api/conversaciones") return iniciarConversacion();
  const estadoChat = path.match(/^\/api\/conversaciones\/([^/]+)$/);
  if (method === "GET" && estadoChat) {
    const id = decodeURIComponent(estadoChat[1]);
    const sesion = conversaciones.get(id);
    if (!sesion) throw errorMock(410);
    return estadoConversacion(id, sesion);
  }
  const respuestaConversacion = path.match(/^\/api\/conversaciones\/([^/]+)\/respuestas$/);
  if (method === "POST" && respuestaConversacion) {
    return responderConversacion(decodeURIComponent(respuestaConversacion[1]), body);
  }
  const orientarChat = path.match(/^\/api\/conversaciones\/([^/]+)\/orientar(?:\?.*)?$/);
  if (method === "POST" && orientarChat) {
    return orientarConversacion(decodeURIComponent(orientarChat[1]));
  }
  const respuestaAclaracion = path.match(/^\/api\/orientaciones\/([^/]+)\/aclaraciones$/);
  if (method === "POST" && respuestaAclaracion) {
    return continuarAclaracion(decodeURIComponent(respuestaAclaracion[1]), body);
  }
  const demo = path.match(/^\/api\/demo\/([^/?]+)$/);
  if (method === "GET" && demo) {
    const perfil = MOCK_PERFILES_DEMO[decodeURIComponent(demo[1])];
    if (!perfil) throw errorMock(404);
    return { ...perfil };
  }
  throw errorMock(404);
}

export const MOCK_ERROR_RESPUESTAS = {
  422: {
    estado: "error",
    codigo: "ENTRADA_INVALIDA",
    mensaje: MENSAJES_ERROR[422],
  },
  503: {
    estado: "error",
    codigo: "ORIENTACION_NO_DISPONIBLE",
    mensaje: MENSAJES_ERROR[503],
  },
};

export function crearErrorMock(status, code = null) {
  return errorMock(status, code);
}
