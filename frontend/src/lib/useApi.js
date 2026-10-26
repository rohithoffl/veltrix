import { useCallback, useEffect, useRef, useState } from 'react';
import { api } from './api';

/** Loads a GET endpoint. Pass null to skip. Returns { data, error, loading, reload, setData }. */
export function useApi(path, { poll } = {}) {
  const [state, setState] = useState({ data: null, error: null, loading: Boolean(path) });
  const ctrl = useRef(null);

  const load = useCallback(
    (quiet = false) => {
      if (!path) return Promise.resolve();
      ctrl.current?.abort();
      const c = new AbortController();
      ctrl.current = c;
      if (!quiet) setState((s) => ({ ...s, loading: true }));
      return api
        .get(path, { signal: c.signal })
        .then((data) => setState({ data, error: null, loading: false }))
        .catch((error) => {
          if (error.name !== 'AbortError') setState((s) => ({ ...s, error, loading: false }));
        });
    },
    [path],
  );

  useEffect(() => {
    load();
    return () => ctrl.current?.abort();
  }, [load]);

  useEffect(() => {
    if (!poll || !path) return undefined;
    const t = setInterval(() => {
      if (document.visibilityState === 'visible') load(true);
    }, poll);
    return () => clearInterval(t);
  }, [poll, path, load]);

  const setData = useCallback((fn) => setState((s) => ({ ...s, data: typeof fn === 'function' ? fn(s.data) : fn })), []);
  return { ...state, reload: load, setData };
}
