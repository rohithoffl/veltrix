export const TOKEN_KEY = 'veltrix_token';
export const TENANT_KEY = 'veltrix_tenant';

// Reads the token payload. The signature is checked by the server, not here.
export function decodeToken(token) {
  if (!token) return null;
  try {
    const part = token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/');
    const padded = part + '='.repeat((4 - (part.length % 4)) % 4);
    return JSON.parse(atob(padded));
  } catch {
    return null;
  }
}

export function isExpired(payload) {
  return !payload || payload.exp * 1000 < Date.now();
}
