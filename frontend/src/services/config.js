const env = import.meta.env;

export const API_BASE_URL = String(
  env.VITE_API_BASE_URL || env.VITE_API_URL || ""
)
  .trim()
  .replace(/\/+$/, "");

export const USA_MOCKS = env.VITE_USE_MOCKS === "true" || !API_BASE_URL;
export const HYBRID_FALLBACK =
  !USA_MOCKS && env.VITE_HYBRID_FALLBACK !== "false";
export const OFRECER_ACLARACION =
  USA_MOCKS && env.VITE_OFRECER_ACLARACION !== "false"
    ? true
    : env.VITE_OFRECER_ACLARACION === "true";

export const TIMEOUTS = {
  orientar: 35000,
  aclaraciones: 35000,
  reaccion: 15000,
  conversaciones: 15000,
  demo: 15000,
  health: 8000,
};
