/**
 * Centralized API client for QuotaForge with HttpOnly cookie auth and CSRF support.
 */

let _csrfToken = "";

export function setCsrfToken(token) {
  _csrfToken = token || "";
}

export function getCsrfToken() {
  return _csrfToken;
}

export async function apiFetch(path, options = {}) {
  const method = (options.method || "GET").toUpperCase();
  const headers = new Headers(options.headers || {});

  if (!(options.body instanceof FormData) && !headers.has("Content-Type") && method !== "GET") {
    headers.set("Content-Type", "application/json");
  }
  if (["POST", "PUT", "PATCH", "DELETE"].includes(method) && _csrfToken) {
    headers.set("X-CSRF-Token", _csrfToken);
  }

  const res = await fetch(path, {
    ...options,
    method,
    headers,
    credentials: "include",
  });

  if (!res.ok) {
    let errMsg = `Request failed (${res.status})`;
    let errCode = "request_error";
    try {
      const data = await res.json();
      if (data?.detail?.error?.message) {
        errMsg = data.detail.error.message;
        errCode = data.detail.error.code || errCode;
      } else if (data?.detail?.message) {
        errMsg = data.detail.message;
        errCode = data.detail.code || errCode;
      } else if (typeof data?.detail === "string") {
        errMsg = data.detail;
      }
    } catch {
      // Ignore JSON parse error
    }
    const err = new Error(errMsg);
    err.status = res.status;
    err.code = errCode;
    throw err;
  }

  const contentType = res.headers.get("content-type") || "";
  if (contentType.includes("text/csv")) {
    return res.text();
  }
  return res.json();
}
