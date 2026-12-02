const env = import.meta.env;

export const API_BASE_URL = String(
  env.VITE_API_BASE_URL || env.VITE_API_URL || ""
)
  .trim()
  .replace(/\/+$/, "");

export const USA_MOCKS = env.VITE_USE_MOCKS === "true";
export const HYBRID_FALLBACK =
  !USA_MOCKS && env.VITE_HYBRID_FALLBACK === "true";
export const OFRECER_ACLARACION = env.VITE_OFRECER_ACLARACION !== "false";

export const TIMEOUTS = {
  orientar: 60000,
  aclaraciones: 35000,
  reaccion: 15000,
  conversaciones: 90000,
  demo: 15000,
  health: 90000,
};
