import { MOCK_ORIENTACION } from "../data/mockOrientacion";

const API_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";
const DEFAULT_TIMEOUT_MS = 20000;
const MAX_RETRIES = 1;
const ALERTA_REGEX = /(matarme|suicid|quitarme la vida|hacerme da[ñn]o|autolesi|no quiero vivir|me pegan|me golpean|abus)/i;
const ATUENDOS_POR_AREA = {
  Tecnología: "tecnologia",
  Ingeniería: "ingenieria",
  Salud: "salud",
  Negocios: "negocios",
  "Sociales y comunicación": "sociales",
  "Arte y diseño": "arte",
  Industria: "industria",
  Servicios: "servicios",
};

export function detectarAlertaLocal(texto) {
  return ALERTA_REGEX.test(texto || "");
}

export function normalizarRespuestaOrientacion(data) {
  if (data?.estado === "apoyo") {
    return data;
  }

  if (!Array.isArray(data?.caminos)) {
    return data;
  }

  const contieneCatalogo = data.caminos.some((camino) => camino?.datos_catalogo);
  if (!contieneCatalogo) {
    return data;
  }

  const explicaciones = Array.isArray(data.textos?.explicaciones)
    ? data.textos.explicaciones
    : [];
  const caminos = data.caminos.map((camino) => {
    const catalogo = camino.datos_catalogo || {};
    const evidencias = catalogo.evidencias;
    const explicacion = explicaciones.find(
      (item) => item.carrera_id === camino.carrera_id
    );

    return {
      ...camino,
      carrera: catalogo.nombre,
      tipo: catalogo.tipo,
      area: catalogo.area,
      atuendo: ATUENDOS_POR_AREA[catalogo.area] || null,
      requisitos: catalogo.requisitos,
      duracion_anios: catalogo.duracion_anios,
      pension_min: catalogo.pension_mensual_min_soles_ref,
      pension_max: catalogo.pension_mensual_max_soles_ref,
      opcion_publica: catalogo.opcion_publica_o_gratuita,
      costo_total_min: catalogo.costo_total_min_est,
      costo_total_max: catalogo.costo_total_max_est,
      salidas: catalogo.salidas_laborales,
      evidencias,
      sueldo: catalogo.sueldo ?? null,
      alertas: Array.isArray(evidencias?.alertas) ? evidencias.alertas : [],
      asequibilidad: evidencias?.asequibilidad ?? null,
      por_que_tu: explicacion?.por_que_tu,
      siguiente_paso: explicacion?.siguiente_paso,
    };
  });
  const familia = data.textos?.familia;

  return {
    ...data,
    caminos,
    perfil: {
      resumen: data.perfil?.resumen || "",
      intereses: data.perfil?.intereses || [],
      region: data.perfil?.region || "",
    },
    intro: data.textos?.intro || data.intro || "",
    respuesta_preocupacion: data.textos?.respuesta_preocupacion || null,
    familia:
      typeof familia === "string"
        ? {
            titulo: "Para conversar en casa",
            caminos: [],
            por_que: familia,
            cierre: "Esta herramienta orienta, no decide.",
          }
        : data.familia,
    cierre: data.textos?.cierre || data.cierre,
    verificado: Boolean(data.verificado),
    respaldo: Boolean(data.respaldo),
  };
}

function esperar(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function fetchJsonConReintento(
  url,
  options = {},
  { timeoutMs = DEFAULT_TIMEOUT_MS, reintentos = MAX_RETRIES } = {}
) {
  let ultimoError = null;

  for (let intento = 0; intento <= reintentos; intento += 1) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);

    try {
      const res = await fetch(url, {
        ...options,
        signal: controller.signal,
      });

      if (!res.ok) {
        let detalle = `El servidor respondió con código ${res.status}.`;
        try {
          const body = await res.json();
          if (body?.detail && typeof body.detail === "string") {
            detalle = body.detail;
          }
        } catch {
          // Ignora cuerpo no JSON en respuestas de error HTTP
        }
        const err = new Error(detalle);
        err.status = res.status;
        err.noReintentar = res.status >= 400 && res.status < 500;
        throw err;
      }

      return await res.json();
    } catch (err) {
      if (err?.name === "AbortError") {
        ultimoError = new Error(
          "La solicitud tardó demasiado tiempo. Verifica tu conexión o si el backend está encendido."
        );
        ultimoError.code = "TIMEOUT";
      } else if (err instanceof TypeError) {
        ultimoError = new Error(
          "No se pudo conectar con el servidor de TuRumbo. Verifica que el backend esté activo."
        );
        ultimoError.code = "NETWORK";
      } else {
        ultimoError = err;
      }

      if (ultimoError?.noReintentar || intento === reintentos) {
        throw ultimoError;
      }
      await esperar(350);
    } finally {
      clearTimeout(timer);
    }
  }

  throw ultimoError || new Error("No se pudo completar la solicitud.");
}

export async function enviarReaccion(preguntaId, textoLibre) {
  if (detectarAlertaLocal(textoLibre)) {
    return {
      frase: "",
      etiquetas: [],
      alerta_bienestar: true,
      origen: "filtro_local",
    };
  }

  return fetchJsonConReintento(`${API_URL}/api/reaccion`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ pregunta_id: preguntaId, texto_libre: textoLibre }),
  });
}

export async function solicitarOrientacion(respuestas) {
  const data = await fetchJsonConReintento(`${API_URL}/api/orientar`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(respuestas),
  });
  return normalizarRespuestaOrientacion(data);
}

export async function cargarDemoPerfil(perfilId) {
  const data = await fetchJsonConReintento(
    `${API_URL}/api/demo/${encodeURIComponent(perfilId)}`
  );
  return normalizarRespuestaOrientacion(data);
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
