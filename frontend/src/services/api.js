import { MOCK_ORIENTACION } from "../data/mockOrientacion";

const API_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";
const ALERTA_REGEX = /(matarme|suicid|quitarme la vida|hacerme da[ñn]o|autolesi|no quiero vivir|me pegan|me golpean|abus)/i;

export function detectarAlertaLocal(texto) {
  return ALERTA_REGEX.test(texto || "");
}

export async function enviarReaccion(preguntaId, textoLibre) {
  if (detectarAlertaLocal(textoLibre)) {
    return { frase: "", etiquetas: [], alerta_bienestar: true };
  }
  try {
    const res = await fetch(`${API_URL}/api/reaccion`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ pregunta_id: preguntaId, texto_libre: textoLibre }),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return await res.json();
  } catch {
    return {
      frase: "¡Buen punto! Tomo en cuenta eso que nos cuentas.",
      etiquetas: ["curiosidad", "creatividad"],
      alerta_bienestar: false,
    };
  }
}

export async function solicitarOrientacion(respuestas) {
  try {
    const res = await fetch(`${API_URL}/api/orientar`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(respuestas),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return await res.json();
  } catch {
    await new Promise((r) => setTimeout(r, 700));
    return MOCK_ORIENTACION;
  }
}

export async function cargarDemoPerfil(perfilId) {
  try {
    const res = await fetch(`${API_URL}/api/demo/${perfilId}`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return await res.json();
  } catch {
    await new Promise((r) => setTimeout(r, 500));
    return {
      ...MOCK_ORIENTACION,
      intro: `Resultado demo para el perfil ${perfilId} (simulación local).`,
    };
  }
}