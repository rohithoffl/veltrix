import { useEffect, useState } from 'react';

/** Tells people when their phone is offline, and keeps the message friendly when the network is slow. */
export function ConnectionBanner() {
  const [online, setOnline] = useState(() => (typeof navigator === 'undefined' ? true : navigator.onLine));
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const on = () => setOnline(true);
    const off = () => setOnline(false);
    window.addEventListener('online', on);
    window.addEventListener('offline', off);
    const conn = navigator.connection;
    const check = () => setSlow(Boolean(conn && (conn.saveData || /(^|-)2g$/.test(conn.effectiveType || ''))));
    check();
    conn?.addEventListener?.('change', check);
    return () => {
      window.removeEventListener('online', on);
      window.removeEventListener('offline', off);
      conn?.removeEventListener?.('change', check);
    };
  }, []);
  if (online && !slow) return null;
  return (
    <div className={`alert ${online ? 'warn' : 'error'} connection-banner`} role="status" aria-live="polite">
      {online ? 'Your connection is slow. Things may take a little longer.' : "You're offline. We'll reconnect when your internet is back."}
    </div>
  );
}
