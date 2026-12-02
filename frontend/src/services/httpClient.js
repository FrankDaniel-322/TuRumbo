import { API_BASE_URL } from "./config";

const operacionesEnVuelo = new Map();

const MENSAJES_HTTP = {
  409: "La solicitud ya fue procesada o el turno dejó de estar vigente.",
  410: "Esta sesión ya no está disponible. Conservamos la información vigente.",
  422: "Revisa los campos enviados y evita incluir datos personales.",
  503: "No pudimos preparar una orientación verificada. Intenta nuevamente.",
};

function crearError(mensaje, {
  status = null,
  code = null,
  tipoError = null,
  endpointUnavailable = false,
} = {}) {
  const error = new Error(mensaje);
  error.status = status;
  error.code = code;
  error.tipoError = tipoError;
  error.endpointUnavailable = endpointUnavailable;
  return error;
}

function clasificarError(status, code) {
  if (status === 422 || code === "ENTRADA_INVALIDA") return "validacion";
  if (status === 503 || code === "ORIENTACION_NO_DISPONIBLE") return "no_disponible";
  if (status === 409) return "conflicto";
  if (status === 410) return "expirada";
  if ([404, 405, 501].includes(status)) return "no_implementado";
  return null;
}

function claveOperacion(url, options) {
  return `${options.method || "GET"}:${url}:${options.body || ""}`;
}

export async function deduplicarOperacion(clave, operacion) {
  if (operacionesEnVuelo.has(clave)) return operacionesEnVuelo.get(clave);
  const peticion = Promise.resolve().then(operacion);
  operacionesEnVuelo.set(clave, peticion);
  try {
    return await peticion;
  } finally {
    if (operacionesEnVuelo.get(clave) === peticion) {
      operacionesEnVuelo.delete(clave);
    }
  }
}

async function esperar(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function ejecutarFetch(url, options, timeoutMs) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await fetch(url, { ...options, signal: controller.signal });
    const body = await response.json().catch(() => null);
    if (!response.ok) {
      const code = body?.codigo || null;
      const tipoError = clasificarError(response.status, code);
      throw crearError(
        MENSAJES_HTTP[response.status] || "No se pudo completar la solicitud.",
        {
          status: response.status,
          code,
          tipoError,
          endpointUnavailable: [404, 405, 501].includes(response.status),
        }
      );
    }
    if (body?.estado === "error") {
      const code = body.codigo || null;
      const status = code === "ENTRADA_INVALIDA" ? 422
        : code === "ORIENTACION_NO_DISPONIBLE" ? 503 : null;
      throw crearError(
        MENSAJES_HTTP[status] || "No se pudo completar la solicitud.",
        { status, code, tipoError: clasificarError(status, code) }
      );
    }
    return body;
  } catch (error) {
    if (error?.name === "AbortError") {
      throw crearError(
        "La solicitud tardó demasiado tiempo. Intenta nuevamente.",
        { code: "TIMEOUT", tipoError: "timeout" }
      );
    }
    if (error instanceof TypeError && !error.tipoError) {
      throw crearError(
        "No se pudo conectar con el servidor de TuRumbo. Verifica tu conexión.",
        { code: "NETWORK", tipoError: "red" }
      );
    }
    throw error;
  } finally {
    clearTimeout(timer);
  }
}

export async function solicitarHttp(path, options = {}, {
  timeoutMs = 15000,
  reintentos = 0,
} = {}) {
  if (!API_BASE_URL) {
    const error = crearError(
      "Configura VITE_API_BASE_URL o activa VITE_USE_MOCKS=true para desarrollo.",
      { code: "API_BASE_URL_MISSING", tipoError: "configuracion" }
    );
    throw error;
  }

  const method = (options.method || "GET").toUpperCase();
  const url = `${API_BASE_URL}${path}`;
  const clave = claveOperacion(url, { ...options, method });
  const maxReintentos = method === "GET"
    ? Math.max(0, Math.min(1, reintentos))
    : 0;
  return deduplicarOperacion(clave, async () => {
    for (let intento = 0; ; intento += 1) {
      try {
        return await ejecutarFetch(url, { ...options, method }, timeoutMs);
      } catch (error) {
        const transitorio = error?.tipoError === "red" || error?.status >= 500;
        if (!transitorio || intento >= maxReintentos) throw error;
        await esperar(350 * (intento + 1));
      }
    }
  });
}

export { clasificarError };
