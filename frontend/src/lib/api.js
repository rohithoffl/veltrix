export const API_URL = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/$/, '');
export const TOKEN_KEY = 'veltrix.session';
export const GYM_KEY = 'veltrix.gym';
export const EXPIRED_KEY = 'veltrix.expired';

/** True once, after a session ended by itself (expired, or signed out elsewhere), so sign-in can say why. */
export function takeExpiredNotice() {
  try {
    const v = sessionStorage.getItem(EXPIRED_KEY);
    sessionStorage.removeItem(EXPIRED_KEY);
    return Boolean(v);
  } catch {
    return false;
  }
}

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

export function getToken() {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setToken(token) {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    /* private mode: session lasts until the tab closes */
  }
}

async function request(path, { method = 'GET', body, raw = false, signal } = {}) {
  const headers = {};
  const token = getToken();
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (token) headers.Authorization = `Bearer ${token}`;

  let res;
  try {
    res = await fetch(`${API_URL}${path}`, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
      signal,
    });
  } catch (e) {
    if (e.name === 'AbortError') throw e;
    throw new ApiError("Can't reach Veltrix right now. Check your internet connection and try again.", 0);
  }

  if (res.status === 401 && token) {
    // The session ended (expired, signed out elsewhere, or the account changed). Return to sign-in.
    setToken(null);
    try { sessionStorage.setItem(EXPIRED_KEY, '1'); } catch { /* ignore */ }
    window.dispatchEvent(new Event('veltrix:signed-out'));
  }

  if (raw && res.ok) return res;

  let data = null;
  try {
    data = await res.json();
  } catch {
    /* empty or non-JSON response */
  }
  if (!res.ok) {
    let message = `Something went wrong (${res.status}). Please try again.`;
    if (res.status === 403) message = "You don't have permission to do that.";
    if (res.status === 429) message = 'Too many tries. Please wait a minute and try again.';
    if (typeof data?.detail === 'string') message = data.detail;
    throw new ApiError(message, res.status);
  }
  return data;
}

export const api = {
  get: (path, opts) => request(path, { ...opts, method: 'GET' }),
  post: (path, body, opts) => request(path, { ...opts, method: 'POST', body: body ?? {} }),
  put: (path, body, opts) => request(path, { ...opts, method: 'PUT', body }),
  patch: (path, body, opts) => request(path, { ...opts, method: 'PATCH', body }),
  del: (path, opts) => request(path, { ...opts, method: 'DELETE' }),
};

/** Opens a PDF from an authenticated endpoint in a new tab (falls back to download on iOS). */
export async function openPdf(path, filename = 'document.pdf') {
  const win = window.open('', '_blank');
  try {
    const res = await request(path, { raw: true });
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    if (win) {
      win.location.href = url;
    } else {
      const a = document.createElement('a');
      a.href = url;
      a.download = filename;
      a.click();
    }
    setTimeout(() => URL.revokeObjectURL(url), 60_000);
  } catch (e) {
    win?.close();
    throw e;
  }
}
