/**
 * Unified API Configuration
 * Dynamically resolves the backend API URL.
 * When running in the browser and NEXT_PUBLIC_API_URL is not explicitly set,
 * returns "" (empty string) so requests use same-origin relative paths.
 * Next.js reverse-proxy rewrites route them directly to the backend.
 * This completely prevents CORS preflight failures and cookie/SameSite mismatches.
 */

export function getApiBase(): string {
  if (process.env.NEXT_PUBLIC_API_URL) {
    return process.env.NEXT_PUBLIC_API_URL.replace(/\/$/, "");
  }
  if (typeof window !== "undefined") {
    return "";
  }
  return (process.env.INTERNAL_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
}

export const API_BASE = getApiBase();
export const API = getApiBase();
