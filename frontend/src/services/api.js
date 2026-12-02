import { MOCK_ORIENTACION } from "../data/mockOrientacion";
import {
  crearMockOrientacion,
  MOCK_ACLARACION_INICIAL,
  MOCK_BANCO_DEMO,
  MOCK_ORIENTACION_CONTRATO,
  MOCK_PERFILES_DEMO,
} from "../data/mockContratos";

const API_BASE_URL = String(
  import.meta.env.VITE_API_BASE_URL || import.meta.env.VITE_API_URL || ""
)
  .trim()
  .replace(/\/+$/, "");
const MOCKS_CONFIG = import.meta.env.VITE_USE_MOCKS;
export const USA_MOCKS = MOCKS_CONFIG === "true" || !API_BASE_URL;
const DEFAULT_TIMEOUT_MS = 20000;
const MAX_RETRIES = 1;
const ALERTA_REGEX = /(matarme|suicid|quitarme la vida|hacerme da[ñn]o|autolesi|no quiero vivir|me pegan|me golpean|abus)/i;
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
const operacionesEnVuelo = new Map();
const conversacionesMock = new Map();
const aclaracionesMock = new Map();
let siguienteConversacionMock = 1;

const CAMPOS_SOLICITUD = [
  "escenarios",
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

function esTextoPresente(valor) {
  return typeof valor === "string" ? valor.trim().length > 0 : valor != null;
}

function normalizarClave(valor) {
  return String(valor || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .trim()
    .toLowerCase();
}

function normalizarCamino(camino) {
  if (!camino || typeof camino !== "object") return camino;
  const catalogo = camino.datos_catalogo || {};
  const nombre = camino.nombre ?? catalogo.nombre;
  const area = camino.area ?? catalogo.area;
  const atuendo =
    camino.atuendo ??
    catalogo.atuendo ??
    ATUENDOS_POR_AREA[normalizarClave(area)];
  const normalizado = { ...camino };

  if (nombre != null) normalizado.carrera = nombre;
  if (camino.tipo ?? catalogo.tipo) normalizado.tipo = camino.tipo ?? catalogo.tipo;
  if (area != null) normalizado.area = area;
  if (atuendo) normalizado.atuendo = atuendo;
  if (camino.requisitos ?? catalogo.requisitos) {
    normalizado.requisitos = camino.requisitos ?? catalogo.requisitos;
  }
  if (camino.duracion_anios ?? catalogo.duracion_anios) {
    normalizado.duracion_anios = camino.duracion_anios ?? catalogo.duracion_anios;
  }

  const pensionMin =
    camino.pension_min ?? camino.pension_mensual_min_soles_ref ??
    catalogo.pension_mensual_min_soles_ref;
  const pensionMax =
    camino.pension_max ?? camino.pension_mensual_max_soles_ref ??
    catalogo.pension_mensual_max_soles_ref;
  if (pensionMin != null) normalizado.pension_min = pensionMin;
  if (pensionMax != null) normalizado.pension_max = pensionMax;

  const costoMin = camino.costo_total_min ?? catalogo.costo_total_min_est;
  const costoMax = camino.costo_total_max ?? catalogo.costo_total_max_est;
  if (costoMin != null) normalizado.costo_total_min = costoMin;
  if (costoMax != null) normalizado.costo_total_max = costoMax;

  const salidas = camino.salidas ?? camino.salidas_laborales ??
    catalogo.salidas_laborales;
  if (salidas != null) normalizado.salidas = salidas;

  const opcionPublica =
    camino.opcion_publica_o_gratuita ?? catalogo.opcion_publica_o_gratuita;
  if (opcionPublica != null) {
    normalizado.opcion_publica =
      opcionPublica;
  }
  const sueldo = camino.sueldo ?? catalogo.sueldo;
  if (sueldo != null) normalizado.sueldo = sueldo;

  const evidencias = camino.evidencias ?? catalogo.evidencias;
  if (evidencias != null) {
    normalizado.evidencias = evidencias;
    if (Array.isArray(evidencias.alertas)) normalizado.alertas = evidencias.alertas;
    if (esTextoPresente(evidencias.asequibilidad)) {
      normalizado.asequibilidad = evidencias.asequibilidad;
    }
  }
  return normalizado;
}

function normalizarAclaracion(data) {
  const candidata = data?.aclaracion;
  if (candidata && typeof candidata === "object") return candidata;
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
  if (data?.estado === "apoyo" || data?.estado === "error") return data;
  if (!data || typeof data !== "object") return data;

  const resultado = data.resultado && typeof data.resultado === "object"
    ? data.resultado
    : data;
  if (resultado.estado === "apoyo" || resultado.estado === "error") return resultado;

  const caminosOrigen = Array.isArray(resultado.caminos)
    ? resultado.caminos
    : [];
  const explicaciones = Array.isArray(resultado.textos?.explicaciones)
    ? resultado.textos.explicaciones
    : [];
  const caminos = caminosOrigen.map((camino) => {
    const convertido = normalizarCamino(camino);
    if (!camino?.datos_catalogo) return convertido;
    const explicacion = explicaciones.find(
      (item) => item.carrera_id === camino.carrera_id
    );
    return {
      ...convertido,
      ...(explicacion?.por_que_tu != null
        ? { por_que_tu: explicacion.por_que_tu }
        : {}),
      ...(explicacion?.siguiente_paso != null
        ? { siguiente_paso: explicacion.siguiente_paso }
        : {}),
    };
  });

  const familiaOrigen = resultado.textos?.familia ?? resultado.familia;
  const familia = typeof familiaOrigen === "string"
    ? { por_que: familiaOrigen }
    : familiaOrigen;
  const respuesta = {
    ...resultado,
    ...(Array.isArray(resultado.caminos) ? { caminos } : {}),
    ...(familia != null ? { familia } : {}),
    ...(resultado.textos?.respuesta_preocupacion != null
      ? { respuesta_preocupacion: resultado.textos.respuesta_preocupacion }
      : {}),
    ...(resultado.textos?.intro != null
      ? { intro: resultado.textos.intro }
      : {}),
    ...(resultado.textos?.cierre != null
      ? { cierre: resultado.textos.cierre }
      : {}),
  };

  const aclaracion = normalizarAclaracion(data);
  if (aclaracion) respuesta.aclaracion = aclaracion;
  if (data.continuacion_id != null) {
    respuesta.continuacion_id = data.continuacion_id;
  }
  if (resultado.estado === "orientacion" && resultado.verificado != null) {
    respuesta.verificado = resultado.verificado;
  }
  return respuesta;
}

function limpiarSolicitud(solicitud = {}) {
  const limpio = {};
  for (const campo of CAMPOS_SOLICITUD) {
    if (Object.prototype.hasOwnProperty.call(solicitud, campo)) {
      limpio[campo] = solicitud[campo];
    }
  }
  if (Array.isArray(limpio.escenarios)) {
    limpio.escenarios = limpio.escenarios.map((escenario) => ({
      id: escenario.id,
      ...(Array.isArray(escenario.opciones) ? { opciones: escenario.opciones } : {}),
      ...(typeof escenario.texto_libre === "string"
        ? { texto_libre: escenario.texto_libre }
        : {}),
    }));
  }
  if (limpio.presupuesto_mensual_soles != null) {
    delete limpio.presupuesto_rango;
  }
  return limpio;
}

function esperar(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function crearErrorApi(mensaje, { status = null, codigo = null } = {}) {
  const error = new Error(
    mensaje || `El servidor respondió con código ${status || "desconocido"}.`
  );
  error.status = status;
  error.code = codigo;
  error.endpointUnavailable = status === 404 || status === 501;
  return error;
}

function claveOperacion(url, options) {
  return `${options.method || "GET"}:${url}:${options.body || ""}`;
}

async function fetchJsonConReintento(
  url,
  options = {},
  { timeoutMs = DEFAULT_TIMEOUT_MS, reintentos = MAX_RETRIES } = {}
) {
  const clave = claveOperacion(url, options);
  if (operacionesEnVuelo.has(clave)) return operacionesEnVuelo.get(clave);

  const peticion = (async () => {
    let ultimoError = null;
    for (let intento = 0; intento <= reintentos; intento += 1) {
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), timeoutMs);
      try {
        const res = await fetch(url, { ...options, signal: controller.signal });
        const body = await res.json().catch(() => null);
        if (!res.ok) {
          throw crearErrorApi(
            body?.mensaje || body?.detail ||
              `El servidor respondió con código ${res.status}.`,
            { status: res.status, codigo: body?.codigo }
          );
        }
        return body;
      } catch (error) {
        if (error?.name === "AbortError") {
          ultimoError = crearErrorApi(
            "La solicitud tardó demasiado tiempo. Verifica tu conexión o si el backend está encendido.",
            { codigo: "TIMEOUT" }
          );
        } else if (error instanceof TypeError) {
          ultimoError = crearErrorApi(
            "No se pudo conectar con el servidor de TuRumbo. Verifica que el backend esté activo.",
            { codigo: "NETWORK" }
          );
        } else {
          ultimoError = error;
        }

        const es4xx = ultimoError?.status >= 400 && ultimoError.status < 500;
        const transitorio = !ultimoError?.status || ultimoError.status >= 500;
        if (es4xx || !transitorio || intento === reintentos) {
          throw ultimoError;
        }
        await esperar(350 * (intento + 1));
      } finally {
        clearTimeout(timer);
      }
    }
    throw ultimoError || new Error("No se pudo completar la solicitud.");
  })();

  operacionesEnVuelo.set(clave, peticion);
  try {
    return await peticion;
  } finally {
    if (operacionesEnVuelo.get(clave) === peticion) {
      operacionesEnVuelo.delete(clave);
    }
  }
}

function urlApi(path) {
  return `${API_BASE_URL}${path}`;
}

function verificarRespuesta(data) {
  if (data?.estado === "error") {
    const error = new Error(
      data.mensaje || "No se pudo completar la solicitud."
    );
    error.code = data.codigo || null;
    throw error;
  }
  return data;
}

function crearAclaracion(preguntasRealizadas) {
  if (preguntasRealizadas >= 3) {
    return {
      necesita_aclaracion: false,
      pregunta_aclaracion: null,
      opciones_aclaracion: [],
      preguntas_realizadas: preguntasRealizadas,
      max_preguntas: 3,
      finalizada: true,
      motivo_fin: "limite",
    };
  }
  const preguntas = [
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
  return {
    ...preguntas[preguntasRealizadas],
    preguntas_realizadas: preguntasRealizadas + 1,
  };
}

function mockContinuarAclaracion(continuacionId, payload) {
  const sesion = aclaracionesMock.get(continuacionId);
  if (!sesion || sesion.finalizada) {
    throw crearErrorApi("La aclaración ya no está disponible.", { status: 410 });
  }
  if (payload?.pregunta_id !== sesion.aclaracion.pregunta_id) {
    throw crearErrorApi("La pregunta ya no está vigente.", { status: 409 });
  }
  if (payload.omitir === true) {
    sesion.finalizada = true;
    return {
      resultado: { ...sesion.resultado },
      aclaracion: {
        ...sesion.aclaracion,
        necesita_aclaracion: false,
        pregunta_aclaracion: null,
        opciones_aclaracion: [],
        finalizada: true,
        motivo_fin: "omitida",
      },
      continuacion_id: continuacionId,
    };
  }
  const opcion = sesion.aclaracion.opciones_aclaracion.find(
    (item) => item.id === payload?.opcion_id
  );
  if (!opcion) {
    throw crearErrorApi("La opción seleccionada no es válida.", { status: 422 });
  }
  const proxima = crearAclaracion(sesion.aclaracion.preguntas_realizadas);
  sesion.aclaracion = proxima;
  if (!proxima.necesita_aclaracion) sesion.finalizada = true;
  return {
    resultado: { ...sesion.resultado },
    aclaracion: { ...proxima },
    continuacion_id: continuacionId,
  };
}

function mockIniciarConversacion() {
  const conversacionId = `demo-conversacion-${siguienteConversacionMock++}`;
  const sesion = {
    indice: 0,
    respuestas: [],
    turno_id: "demo-0",
  };
  conversacionesMock.set(conversacionId, sesion);
  const pregunta = MOCK_BANCO_DEMO.preguntas[0];
  return {
    estado_conversacion: "entrevistando",
    reaccion_rumbo:
      "Hola, soy Rumbo. Vamos a explorar lo que te interesa, a tu ritmo. Esta es una demo con preguntas provisionales.",
    transicion: "",
    siguiente_pregunta: pregunta,
    turno_id: sesion.turno_id,
    progreso: { respondidas: 0, total: MOCK_BANCO_DEMO.preguntas.length },
    banco: {
      version: MOCK_BANCO_DEMO.version,
      demostracion: MOCK_BANCO_DEMO.demostracion,
    },
    conversacion_id: conversacionId,
    atuendo: "neutro",
    pose: "saluda",
  };
}

function mockResponderConversacion(conversacionId, payload) {
  const sesion = conversacionesMock.get(conversacionId);
  if (!sesion) throw crearErrorApi("La conversación no está disponible.", { status: 410 });
  const pregunta = MOCK_BANCO_DEMO.preguntas[sesion.indice];
  if (payload?.turno_id !== sesion.turno_id || payload?.pregunta_id !== pregunta.id) {
    throw crearErrorApi("El turno ya no está vigente.", { status: 409 });
  }
  const respuestaLibre = String(payload.texto_libre || "").trim();
  if (detectarAlertaLocal(respuestaLibre)) {
    return {
      estado_conversacion: "apoyo",
      estado: "apoyo",
      mensaje:
        "Gracias por contarlo. Habla con una persona adulta de confianza o con el personal de apoyo de tu colegio. Si estás en peligro ahora, busca ayuda presencial inmediata.",
    };
  }
  if (/\b(duda|no entiendo|qué significa|que significa|explícame|explicame)\b/i.test(respuestaLibre)) {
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
    };
  }
  const opciones = Array.isArray(payload.opciones) ? payload.opciones : [];
  if (!opciones.length && !respuestaLibre) {
    throw crearErrorApi("Elige una alternativa o escribe una respuesta.", { status: 422 });
  }
  const alternativa = pregunta.alternativas.find((item) => item.id === opciones[0]);
  sesion.respuestas.push({
    pregunta_id: pregunta.id,
    opciones,
    texto_libre: respuestaLibre,
  });
  sesion.indice += 1;
  const siguiente = MOCK_BANCO_DEMO.preguntas[sesion.indice];
  if (!siguiente) {
    return {
      estado_conversacion: "lista_para_orientar",
      reaccion_rumbo: "Gracias por compartir tus respuestas. Aquí tienes opciones para explorar.",
      transicion: "Terminamos las preguntas de demostración.",
      progreso: { respondidas: 8, total: 8 },
      resultado: { ...MOCK_ORIENTACION_CONTRATO },
      atuendo: "tecnologia",
      pose: "celebra",
    };
  }
  sesion.turno_id = `demo-${sesion.indice}`;
  return {
    estado_conversacion: "entrevistando",
    reaccion_rumbo: alternativa
      ? "Gracias por compartirlo, podemos explorar con calma."
      : "Gracias por contármelo. Sigamos explorando.",
    transicion: "Con lo que vas contando, sigamos explorando.",
    siguiente_pregunta: siguiente,
    turno_id: sesion.turno_id,
    progreso: { respondidas: sesion.indice, total: MOCK_BANCO_DEMO.preguntas.length },
    banco: {
      version: MOCK_BANCO_DEMO.version,
      demostracion: MOCK_BANCO_DEMO.demostracion,
    },
    atuendo: "tecnologia",
    pose: "senala",
  };
}

async function mockApi(path, options = {}) {
  const method = options.method || "GET";
  if (method === "GET" && path === "/health") {
    return { status: "ok", modo: "mock" };
  }
  if (method === "POST" && path === "/api/reaccion") {
    const payload = JSON.parse(options.body || "{}");
    if (detectarAlertaLocal(payload.texto_libre)) {
      return { estado: "apoyo", mensaje: "Busca apoyo con una persona adulta de confianza." };
    }
    return {
      estado: "reaccion",
      frase: "Gracias por compartirlo. Sigamos explorando lo que te interesa.",
      etiquetas: [],
      alerta_bienestar: false,
    };
  }
  if (method === "POST" && path.startsWith("/api/orientar")) {
    const payload = JSON.parse(options.body || "{}");
    if (detectarAlertaLocal(payload.preocupacion)) {
      return {
        estado: "apoyo",
        mensaje:
          "Gracias por contarlo. Habla con una persona adulta de confianza o con el personal de apoyo de tu colegio. Si estás en peligro ahora, busca ayuda presencial inmediata.",
      };
    }
    const ofrecerAclaracion = path.includes("ofrecer_aclaracion=true");
    if (!ofrecerAclaracion) return crearMockOrientacion();
    const continuacionId = `demo-aclaracion-${Date.now()}-${Math.random()}`;
    const aclaracion = { ...MOCK_ACLARACION_INICIAL };
    const resultado = {
      ...MOCK_ORIENTACION_CONTRATO,
      caminos: MOCK_ORIENTACION_CONTRATO.caminos.map((camino) => ({ ...camino })),
    };
    aclaracionesMock.set(continuacionId, {
      resultado,
      aclaracion,
      finalizada: false,
    });
    return { resultado, aclaracion, continuacion_id: continuacionId };
  }
  if (method === "POST" && path === "/api/conversaciones") {
    return mockIniciarConversacion();
  }
  const respuestaConversacion = path.match(/^\/api\/conversaciones\/([^/]+)\/respuestas$/);
  if (method === "POST" && respuestaConversacion) {
    return mockResponderConversacion(
      decodeURIComponent(respuestaConversacion[1]),
      JSON.parse(options.body || "{}")
    );
  }
  const respuestaAclaracion = path.match(/^\/api\/orientaciones\/([^/]+)\/aclaraciones$/);
  if (method === "POST" && respuestaAclaracion) {
    return mockContinuarAclaracion(
      decodeURIComponent(respuestaAclaracion[1]),
      JSON.parse(options.body || "{}")
    );
  }
  const demo = path.match(/^\/api\/demo\/([^/?]+)$/);
  if (method === "GET" && demo) {
    const perfilId = decodeURIComponent(demo[1]);
    const perfil = MOCK_PERFILES_DEMO[perfilId];
    if (!perfil) throw crearErrorApi("Perfil demo no encontrado.", { status: 404 });
    return { ...perfil };
  }
  throw crearErrorApi("Endpoint no disponible en modo mock.", { status: 404 });
}

async function solicitar(path, options = {}, config = {}) {
  if (USA_MOCKS) {
    const clave = claveOperacion(`MOCK:${path}`, options);
    if (operacionesEnVuelo.has(clave)) return operacionesEnVuelo.get(clave);
    const peticion = mockApi(path, options);
    operacionesEnVuelo.set(clave, peticion);
    let data;
    try {
      data = await peticion;
    } finally {
      if (operacionesEnVuelo.get(clave) === peticion) {
        operacionesEnVuelo.delete(clave);
      }
    }
    if (path.startsWith("/api/orientar") || path.startsWith("/api/demo/")) {
      if (data?.resultado) {
        data = {
          ...data,
          resultado: {
            ...data.resultado,
            es_simulacion: true,
            aviso_verificacion:
              "Fixture sintético en modo mocks; no corresponde a una evaluación real.",
          },
        };
      }
      if (data?.estado === "orientacion") {
        data = {
          ...data,
          es_simulacion: true,
          aviso_verificacion:
            "Fixture sintético en modo mocks; no corresponde a una evaluación real.",
        };
      }
    }
    return verificarRespuesta(data);
  }
  return verificarRespuesta(
    await fetchJsonConReintento(urlApi(path), options, config)
  );
}

export function detectarAlertaLocal(texto) {
  return ALERTA_REGEX.test(texto || "");
}

export async function verificarSalud() {
  return solicitar("/health");
}

export async function enviarReaccion(preguntaId, textoLibre) {
  if (detectarAlertaLocal(textoLibre)) {
    return {
      estado: "apoyo",
      frase: "",
      etiquetas: [],
      alerta_bienestar: true,
      origen: "filtro_local",
    };
  }
  return solicitar("/api/reaccion", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ pregunta_id: preguntaId, texto_libre: textoLibre }),
  });
}

export async function solicitarOrientacion(solicitud, { ofrecerAclaracion = false } = {}) {
  const suffix = ofrecerAclaracion ? "?ofrecer_aclaracion=true" : "";
  const data = await solicitar(`/api/orientar${suffix}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(limpiarSolicitud(solicitud)),
  });
  return normalizarRespuestaOrientacion(data);
}

export async function continuarAclaracion(continuacionId, payload) {
  const cuerpo =
    payload?.omitir === true
      ? { pregunta_id: payload.pregunta_id, omitir: true }
      : {
          pregunta_id: payload?.pregunta_id,
          opcion_id: payload?.opcion_id,
        };
  const data = await solicitar(
    `/api/orientaciones/${encodeURIComponent(continuacionId)}/aclaraciones`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(cuerpo),
    }
  );
  return normalizarRespuestaOrientacion(data);
}

export async function cargarDemoPerfil(perfilId) {
  const data = await solicitar(`/api/demo/${encodeURIComponent(perfilId)}`);
  return normalizarRespuestaOrientacion(data);
}

export async function iniciarConversacion() {
  return solicitar("/api/conversaciones", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({}),
  });
}

export async function responderTurnoConversacion(conversacionId, payload) {
  return solicitar(
    `/api/conversaciones/${encodeURIComponent(conversacionId)}/respuestas`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        turno_id: payload.turno_id,
        pregunta_id: payload.pregunta_id,
        opciones: Array.isArray(payload.opciones) ? payload.opciones : [],
        ...(typeof payload.texto_libre === "string" && payload.texto_libre.trim()
          ? { texto_libre: payload.texto_libre.trim() }
          : {}),
      }),
    }
  );
}

export function obtenerSimulacionLocal(perfilId = null) {
  return {
    ...MOCK_ORIENTACION,
    intro: perfilId
      ? `Ejemplo simulado offline para el perfil ${perfilId}.`
      : "Ejemplo simulado offline (sin conexión al servidor).",
    es_simulacion: true,
    verificado: false,
    aviso_verificacion:
      "Modo simulación local (offline): estos caminos son un ejemplo ilustrativo y no provienen del motor real ni de la IA.",
  };
}
