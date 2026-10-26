import { useCallback, useEffect, useState } from 'react';
import { api } from '../api';
import { payWithRazorpay } from '../razorpay';

export default function Memberships({ token }) {
  const [info, setInfo] = useState(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => {
    api('/memberships/me', { token }).then(setInfo).catch((e) => setError(e.message));
  }, [token]);

  useEffect(() => {
    load();
  }, [load]);

  async function renew() {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const order = await api('/memberships/checkout', { method: 'POST', token });
      await payWithRazorpay({
        order,
        description: `Membership: ${info?.days ?? 30} days`,
        onSuccess: () => {
          setNotice('Payment received. Your membership will update in a few seconds.');
          setTimeout(load, 4000);
        },
        onFailure: (msg) => setError(msg),
        onDismiss: () => setBusy(false),
      });
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  if (!info) return <p>{error || 'Loading…'}</p>;

  return (
    <div className="card">
      <h2>Membership</h2>
      <p>
        Status:{' '}
        <strong style={{ color: info.active ? '#059669' : '#b91c1c' }}>
          {info.active ? 'Active' : 'Not active'}
        </strong>
      </p>
      <p>Valid until: <strong>{info.valid_until || '—'}</strong></p>
      <p className="muted">Renew for {info.days} days at ₹{info.price_inr}.</p>
      {error && <p className="error">{error}</p>}
      {notice && <p className="notice">{notice}</p>}
      <button className="accent" onClick={renew} disabled={busy}>
        Renew for ₹{info.price_inr}
      </button>
    </div>
  );
}
