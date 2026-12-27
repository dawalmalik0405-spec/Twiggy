// Vite exposes VITE_ settings to every browser. Never put secrets here.
export const API_BASE_URL = (
  import.meta.env.VITE_API_URL?.trim() ||
  (import.meta.env.PROD
    ? "/api"
    : globalThis.location?.hostname === "127.0.0.1"
      ? "http://127.0.0.1:8000/api"
      : "http://localhost:8000/api")
).replace(/\/+$/, "");
