import { useMemo, useState } from 'react';
import { Empty, ErrorNote, PageHead, PageSkeleton, Segmented, useToast } from '../../components/ui';
import { PayByUpi } from '../../components/PayByUpi';
import { api } from '../../lib/api';
import { date, rupees } from '../../lib/format';
import { useApi } from '../../lib/useApi';

const STATUS = { requested: 'Waiting for the desk', closed: 'Collected and paid', cancelled: 'Cancelled' };

function MyRequests({ onChanged }) {
  const mine = useApi('/shop/orders/mine', { poll: 30000 });
  const toast = useToast();
  const [pay, setPay] = useState(null);
  if (!mine.data) return mine.error ? <ErrorNote error={mine.error} onRetry={mine.reload} /> : null;
  if (mine.data.length === 0) return null;
  async function cancel(id) {
    try {
      await api.post(`/shop/orders/${id}/cancel`);
      toast('Request cancelled');
      mine.reload();
      onChanged?.();
    } catch (e) {
      toast(e.message, 'error');
      mine.reload();
    }
  }
  return (
    <section className="stack">
      <h3>My requests</h3>
      {mine.data.map((o) => (
        <div key={o.id} className="panel stack-sm">
          <div className="row-between">
            <strong>{rupees(o.total_paise / 100)}</strong>
            <span className={`badge ${o.status === 'requested' ? 'orchid' : ''}`}>{STATUS[o.status]}</span>
          </div>
          <span className="small muted">{o.lines.map((l) => `${l.qty} x ${l.name}`).join(', ')}</span>
          <span className="tiny faint">{date(o.created_at)}</span>
          {o.status === 'requested' && (
            <div className="row">
              <button className="secondary small" onClick={() => setPay(o)}>Pay by scanning</button>
              <button className="quiet small" onClick={() => cancel(o.id)}>Cancel</button>
            </div>
          )}
        </div>
      ))}
      {pay && <PayByUpi amount={pay.total_paise / 100} note="Store" then="Pay now or when you collect. The desk hands over your items and records the payment." onClose={() => setPay(null)} />}
    </section>
  );
}

export default function Shop() {
  const toast = useToast();
  const items = useApi('/shop/items');
  const sections = useApi('/shop/sections');
  const [cart, setCart] = useState({});
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [section, setSection] = useState(null);
  const [mineKey, setMineKey] = useState(0);
  const { count, total } = useMemo(() => (items.data || []).reduce((a, i) => {
    const q = cart[i.id] || 0;
    return { count: a.count + q, total: a.total + q * i.price_inr };
  }, { count: 0, total: 0 }), [items.data, cart]);

  if (!items.data || !sections.data) return items.error ? <ErrorNote error={items.error} onRetry={items.reload} /> : <PageSkeleton />;
  const tabs = sections.data;
  const current = section || tabs[0]?.key;
  const shown = items.data.filter((i) => i.section === current);
  const change = (item, d) => setCart((c) => {
    const q = Math.max(0, Math.min(item.stock, (c[item.id] || 0) + d));
    const next = { ...c };
    if (q === 0) delete next[item.id];
    else next[item.id] = q;
    return next;
  });

  async function send() {
    setBusy(true);
    try {
      await api.post('/shop/orders', { items: Object.entries(cart).map(([item_id, qty]) => ({ item_id, qty })), note });
      setCart({});
      setNote('');
      setMineKey((k) => k + 1);
      toast('Request sent. The desk has been told.');
      items.reload();
    } catch (e) {
      toast(e.message, 'error');
      items.reload();
    } finally {
      setBusy(false);
    }
  }

  const groups = shown.reduce((g, i) => ({ ...g, [i.category]: [...(g[i.category] || []), i] }), {});
  return (
    <>
      <PageHead title="Shop" sub="Choose what you want and send a request. The desk hands it over and you pay there, or scan to pay." />
      {tabs.length > 1 && <Segmented label="Shop section" value={current} onChange={setSection} options={tabs.map((t) => ({ value: t.key, label: t.label }))} />}
      {shown.length === 0 && <Empty title="Nothing here right now">Please check back later.</Empty>}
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
      <MyRequests key={mineKey} onChanged={items.reload} />
      {count > 0 && (
        <div className="panel raised stack-sm" style={{ position: 'sticky', bottom: 96, zIndex: 5, boxShadow: 'var(--shadow)' }}>
          <input aria-label="Note for the desk" placeholder="Note for the desk (optional)" maxLength={200} value={note} onChange={(e) => setNote(e.target.value)} />
          <div className="row-between">
            <span><strong>{count} item{count > 1 ? 's' : ''}</strong><span className="muted" style={{ marginLeft: 8 }}>{rupees(total)}</span></span>
            <button onClick={send} disabled={busy}>{busy ? 'Sending…' : 'Send request'}</button>
          </div>
        </div>
      )}
    </>
  );
}
