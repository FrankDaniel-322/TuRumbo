import {
  API_BASE_URL,
  HYBRID_FALLBACK,
  OFRECER_ACLARACION,
  TIMEOUTS,
  USA_MOCKS,
} from "./config";
import { deduplicarOperacion, solicitarHttp } from "./httpClient";
import {
  limpiarSolicitud,
  normalizarRespuestaOrientacion,
} from "./normalizers";
import { crearErrorMock, solicitarMock } from "./mocks";
import {
  MENSAJE_APOYO_OFICIAL,
  MOCK_ORIENTACION_CONTRATO,
} from "../data/mockContratos";

const ALERTA_REGEX =
  /(matarme|suicid|quitarme la vida|hacerme da[ñn]o|autolesi|no quiero vivir|me pegan|me golpean|abus)/i;
const JSON_HEADERS = { "Content-Type": "application/json" };

function timeoutPara(path) {
  if (path.startsWith("/api/orientar")) return TIMEOUTS.orientar;
  if (path.startsWith("/api/orientaciones/")) return TIMEOUTS.aclaraciones;
  if (path === "/api/salud") return TIMEOUTS.health;
  if (path.startsWith("/api/reaccion")) return TIMEOUTS.reaccion;
  if (/^\/api\/conversaciones\/[^/]+\/(orientar|aclaraciones)$/.test(path)) {
    return TIMEOUTS.orientar;
  }
  if (path.startsWith("/api/conversaciones")) return TIMEOUTS.conversaciones;
  if (path.startsWith("/api/demo/")) return TIMEOUTS.demo;
  return 15000;
}

function marcarResultadoMock(data) {
  if (!data || typeof data !== "object") return data;
  const aviso =
    "Fixture sintético en modo mocks; no corresponde a una evaluación real.";
  if (data.resultado && typeof data.resultado === "object") {
    return {
      ...data,
      origen_mock: true,
      resultado: {
        ...data.resultado,
        es_simulacion: true,
        aviso_verificacion: aviso,
      },
    };
  }
  if (data.estado === "orientacion") {
    return { ...data, es_simulacion: true, aviso_verificacion: aviso };
  }
  if (data.resultado?.estado === "orientacion") {
    return {
      ...data,
      origen_mock: true,
      resultado: {
        ...data.resultado,
        es_simulacion: true,
        aviso_verificacion: aviso,
      },
    };
  }
  return data;
}

async function solicitar(path, options = {}, {
  permitirFallback = false,
  timeoutMs = timeoutPara(path),
  reintentos = 0,
} = {}) {
  const method = (options.method || "GET").toUpperCase();
  if (USA_MOCKS) {
    const body = options.body || "";
    const data = await deduplicarOperacion(
      `${method}:MOCK:${path}:${body}`,
      () => solicitarMock(path, options)
    );
    return marcarResultadoMock(data);
  }

  try {
    return await solicitarHttp(path, options, { timeoutMs, reintentos });
  } catch (error) {
    if (!permitirFallback || !HYBRID_FALLBACK || !error?.endpointUnavailable) {
      throw error;
    }
    const data = await deduplicarOperacion(
      `${method}:HYBRID:${path}:${options.body || ""}`,
      () => solicitarMock(path, options)
    );
    return {
      ...marcarResultadoMock(data),
      origen_mock: true,
    };
  }
}

export { API_BASE_URL, HYBRID_FALLBACK, OFRECER_ACLARACION, USA_MOCKS };
export { limpiarSolicitud, normalizarRespuestaOrientacion };

export function detectarAlertaLocal(texto) {
  return ALERTA_REGEX.test(texto || "");
}

export async function verificarSalud() {
  return solicitar("/api/salud", {}, { permitirFallback: true, reintentos: 1 });
}

export async function enviarReaccion(preguntaId, textoLibre) {
  if (detectarAlertaLocal(textoLibre)) {
    return {
      estado: "apoyo",
      mensaje: MENSAJE_APOYO_OFICIAL,
      frase: MENSAJE_APOYO_OFICIAL,
      etiquetas: [],
      alerta_bienestar: true,
      origen: "filtro_local",
    };
  }
  return solicitar(
    "/api/reaccion",
    {
      method: "POST",
      headers: JSON_HEADERS,
      body: JSON.stringify({ pregunta_id: preguntaId, texto_libre: textoLibre }),
    }
  );
}

export async function solicitarOrientacion(
  solicitud,
  { ofrecerAclaracion = OFRECER_ACLARACION } = {}
) {
  const ofrecer = ofrecerAclaracion === true && OFRECER_ACLARACION;
  const path = `/api/orientar${ofrecer ? "?ofrecer_aclaracion=true" : ""}`;
  const data = await solicitar(
    path,
    {
      method: "POST",
      headers: JSON_HEADERS,
      body: JSON.stringify(limpiarSolicitud(solicitud)),
    },
    { permitirFallback: ofrecer }
  );
  return normalizarRespuestaOrientacion(data);
}

export async function continuarAclaracion(continuacionId, payload) {
  const cuerpo =
    payload?.omitir === true
      ? { pregunta_id: payload.pregunta_id, omitir: true }
      : { pregunta_id: payload?.pregunta_id, opcion_id: payload?.opcion_id };
  const data = await solicitar(
    `/api/orientaciones/${encodeURIComponent(continuacionId)}/aclaraciones`,
    {
      method: "POST",
      headers: JSON_HEADERS,
      body: JSON.stringify(cuerpo),
    },
    { permitirFallback: true }
  );
  return normalizarRespuestaOrientacion(data);
}

export async function cargarDemoPerfil(perfilId) {
  const data = await solicitar(
    `/api/demo/${encodeURIComponent(perfilId)}`,
    {},
    { permitirFallback: true, reintentos: 1 }
  );
  return normalizarRespuestaOrientacion(data);
}

export async function cargarPanelTutor() {
  return solicitar("/api/tutor", {}, { reintentos: 1 });
}

export async function iniciarConversacion() {
  return solicitar(
    "/api/conversaciones",
    { method: "POST" },
    { permitirFallback: true }
  );
}

export async function obtenerEstadoConversacion(conversacionId) {
  const estado = await solicitar(
    `/api/conversaciones/${encodeURIComponent(conversacionId)}`,
    {},
    { permitirFallback: true, reintentos: 1 }
  );
  if (!estado?.resultado || typeof estado.resultado !== "object") return estado;

  return {
    ...estado,
    resultado: normalizarRespuestaOrientacion({
      conversacion_id: estado.conversacion_id || conversacionId,
      resultado: estado.resultado,
      aclaracion: estado.aclaracion,
      origen_mock: estado.origen_mock,
    }),
  };
}

export async function responderTurnoConversacion(conversacionId, payload) {
  return solicitar(
    `/api/conversaciones/${encodeURIComponent(conversacionId)}/respuestas`,
    {
      method: "POST",
      headers: JSON_HEADERS,
      body: JSON.stringify({
        turno_id: payload.turno_id,
        pregunta_id: payload.pregunta_id,
        opciones: Array.isArray(payload.opciones) ? payload.opciones : [],
        ...(payload.omitir === true ? { omitir: true } : {}),
        ...(typeof payload.texto_libre === "string" && payload.texto_libre.trim()
          ? { texto_libre: payload.texto_libre.trim() }
          : {}),
        ...(payload.notas && typeof payload.notas === "object"
          ? { notas: payload.notas }
          : {}),
      }),
    },
    { permitirFallback: true }
  );
}

export async function orientarConversacion(
  conversacionId,
  { habilitarAclaraciones = OFRECER_ACLARACION } = {}
) {
  const query = `?habilitar_aclaraciones=${habilitarAclaraciones}`;
  const data = await solicitar(
    `/api/conversaciones/${encodeURIComponent(conversacionId)}/orientar${query}`,
    { method: "POST" },
    { permitirFallback: true }
  );
  return normalizarRespuestaOrientacion(data);
}

export async function continuarAclaracionConversacion(conversacionId, payload) {
  const cuerpo =
    payload?.omitir === true
      ? { pregunta_id: payload.pregunta_id, omitir: true }
      : { pregunta_id: payload?.pregunta_id, opcion_id: payload?.opcion_id };
  const data = await solicitar(
    `/api/conversaciones/${encodeURIComponent(conversacionId)}/aclaraciones`,
    {
      method: "POST",
      headers: JSON_HEADERS,
      body: JSON.stringify(cuerpo),
    },
    { permitirFallback: true }
  );
  return normalizarRespuestaOrientacion(data);
}

export function obtenerSimulacionLocal() {
  return {
    ...MOCK_ORIENTACION_CONTRATO,
    caminos: MOCK_ORIENTACION_CONTRATO.caminos.map((camino) => ({ ...camino })),
    intro: "Ejemplo simulado offline (sin conexión al servidor).",
    es_simulacion: true,
    verificado: false,
    aviso_verificacion:
      "Modo simulación local (offline): este ejemplo usa datos ficticios de demostración y no proviene de una evaluación real.",
  };
}

export { crearErrorMock };
