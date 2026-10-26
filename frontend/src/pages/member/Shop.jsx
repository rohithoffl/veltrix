import { useMemo, useState } from 'react';
import { ErrorNote, PageHead, PageSkeleton, useToast } from '../../components/ui';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { rupees } from '../../lib/format';
import { payOnline } from '../../lib/razorpay';
import { useApi } from '../../lib/useApi';

export default function Shop() {
  const { me } = useAuth();
  const toast = useToast();
  const items = useApi('/shop/items');
  const [cart, setCart] = useState({});
  const [busy, setBusy] = useState(false);
  const { count, total } = useMemo(() => (items.data || []).reduce((a, i) => {
    const q = cart[i.id] || 0;
    return { count: a.count + q, total: a.total + q * i.price_inr };
  }, { count: 0, total: 0 }), [items.data, cart]);

  if (!items.data) return items.error ? <ErrorNote error={items.error} onRetry={items.reload} /> : <PageSkeleton />;
  const change = (item, d) => setCart((c) => {
    const q = Math.max(0, Math.min(item.stock, (c[item.id] || 0) + d));
    const next = { ...c };
    if (q === 0) delete next[item.id];
    else next[item.id] = q;
    return next;
  });

  async function checkout() {
    setBusy(true);
    try {
      const order = await api.post('/shop/checkout', { items: Object.entries(cart).map(([item_id, qty]) => ({ item_id, qty })) });
      await payOnline(order, {
        name: me.gym.name,
        onPaid: () => { setCart({}); toast('Paid. Collect your items from the fridge.'); setTimeout(() => items.reload(), 4000); },
        onFailed: (m) => toast(m, 'error'),
        onClosed: () => setBusy(false),
      });
    } catch (e) {
      toast(e.message, 'error');
      setBusy(false);
      items.reload();
    }
  }

  const groups = items.data.reduce((g, i) => ({ ...g, [i.category]: [...(g[i.category] || []), i] }), {});
  return (
    <>
      <PageHead title="Fridge store" sub="Pay in the app, then take your items from the fridge." />
      {!me.payments_enabled && <div className="alert info">In-app payments aren't switched on at this gym yet. Pay at the front desk for now.</div>}
      {items.data.length === 0 && <p className="muted">The fridge is empty right now.</p>}
      {Object.entries(groups).map(([cat, list]) => (
        <section key={cat} className="stack">
          <h3>{cat}</h3>
          <div className="grid-3">
            {list.map((i) => {
              const q = cart[i.id] || 0;
              return (
                <div key={i.id} className="panel row-between" style={{ opacity: i.stock ? 1 : 0.5 }}>
                  <span><strong>{i.name}</strong><span className="small muted" style={{ display: 'block' }}>{rupees(i.price_inr)}, {i.stock ? `${i.stock} left` : 'sold out'}</span></span>
                  {i.stock === 0 ? null : q === 0 ? (
                    <button className="secondary small" onClick={() => change(i, 1)}>Add</button>
                  ) : (
                    <span className="stepper-num" style={{ borderRadius: 999 }}>
                      <button aria-label={`One less ${i.name}`} onClick={() => change(i, -1)}>−</button>
                      <span className="num" style={{ minWidth: 26, textAlign: 'center', fontWeight: 600 }}>{q}</span>
                      <button aria-label={`One more ${i.name}`} onClick={() => change(i, 1)} disabled={q >= i.stock}>+</button>
                    </span>
                  )}
                </div>
              );
            })}
          </div>
        </section>
      ))}
      {count > 0 && (
        <div className="panel raised row-between" style={{ position: 'sticky', bottom: 96, zIndex: 5, boxShadow: 'var(--shadow)' }}>
          <span><strong>{count} item{count > 1 ? 's' : ''}</strong><span className="muted" style={{ marginLeft: 8 }}>{rupees(total)}</span></span>
          <button onClick={checkout} disabled={busy || !me.payments_enabled}>{busy ? 'Opening…' : `Pay ${rupees(total)}`}</button>
        </div>
      )}
    </>
  );
}
