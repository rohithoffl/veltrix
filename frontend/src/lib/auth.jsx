import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { api, getToken, setToken } from './api';

const AuthContext = createContext(null);

function tokenKind(token) {
  try {
    const part = token.split('.')[1].replace(/-/g, '+').replace(/_/g, '/');
    const payload = JSON.parse(atob(part + '='.repeat((4 - (part.length % 4)) % 4)));
    if (payload.exp * 1000 < Date.now()) return null;
    return payload.knd;
  } catch {
    return null;
  }
}

export function AuthProvider({ children }) {
  const [me, setMe] = useState(null);
  const [status, setStatus] = useState(() => (getToken() && tokenKind(getToken()) ? 'loading' : 'signed-out'));

  const loadMe = useCallback(async () => {
    const token = getToken();
    const kind = token && tokenKind(token);
    if (!kind) {
      setToken(null);
      setMe(null);
      setStatus('signed-out');
      return;
    }
    try {
      const data = await api.get(kind === 'platform' ? '/auth/platform/me' : '/auth/me');
      setMe(data);
      setStatus('signed-in');
    } catch (e) {
      if (e.status === 401 || e.status === 403) {
        setToken(null);
        setMe(null);
        setStatus('signed-out');
      } else {
        setStatus('offline');
      }
    }
  }, []);

  useEffect(() => {
    if (status === 'loading') loadMe();
  }, [status, loadMe]);

  useEffect(() => {
    const out = () => {
      setMe(null);
      setStatus('signed-out');
    };
    window.addEventListener('veltrix:signed-out', out);
    return () => window.removeEventListener('veltrix:signed-out', out);
  }, []);

  const signIn = useCallback(
    async (token) => {
      setToken(token);
      setStatus('loading');
      await loadMe();
    },
    [loadMe],
  );

  const signOut = useCallback(() => {
    setToken(null);
    setMe(null);
    setStatus('signed-out');
  }, []);

  const value = useMemo(() => ({ me, status, signIn, signOut, reload: loadMe, setMe }), [me, status, signIn, signOut, loadMe]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  return useContext(AuthContext);
}

/** True when the signed-in person's gym tier includes `feature` (see backend app/tiers.py). */
export function useFeature(feature) {
  const ctx = useContext(AuthContext);
  return Boolean(ctx?.me?.features?.includes(feature));
}
