import { useEffect, useMemo, useState } from 'react';
import { api } from '../lib/api';
import { date, paiseExact, rupees } from '../lib/format';
import { useApi } from '../lib/useApi';
import { Modal, Segmented, useToast } from './ui';

const METHODS = [
  { value: 'upi', label: 'UPI' },
  { value: 'cash', label: 'Cash' },
  { value: 'card', label: 'Card' },
  { value: 'bank', label: 'Bank' },
];

export function PlanFields({ plans, value, onChange, hideStart = false }) {
  const plan = plans.find((p) => p.id === value.plan_id);
  const offers = plan?.offers || [];
  const offer = offers.find((o) => o.id === value.offer_id);
  const listed = offer ? offer.price_inr : plan?.price_inr;
  const [quote, setQuote] = useState(null);

  useEffect(() => {
    if (!value.plan_id) {
      setQuote(null);
      return undefined;
    }
    let live = true;
    const qs = new URLSearchParams();
    if (value.offer_id) qs.set('offer_id', value.offer_id);
    if (value.starts_on) qs.set('starts_on', value.starts_on);
    api.get(`/gym/plans/${value.plan_id}/quote${qs.toString() ? `?${qs}` : ''}`)
      .then((q) => live && setQuote(q)).catch(() => live && setQuote(null));
    return () => { live = false; };
  }, [value.plan_id, value.offer_id, value.starts_on]);

  const pick = (planId, offerId) => {
    const p = plans.find((x) => x.id === planId);
    const o = p?.offers.find((x) => x.id === offerId);
    onChange({ ...value, plan_id: planId, offer_id: o ? o.id : '', amount_inr: p ? String(o ? o.price_inr : p.price_inr) : '' });
  };

  return (
    <>
      <label className="field">
        Package
        <select value={value.plan_id} onChange={(e) => pick(e.target.value, '')} required>
          <option value="">Choose a package</option>
          {['membership', 'pt', 'activity'].map((kind) => (
            <optgroup key={kind} label={{ membership: 'Memberships', pt: 'Personal training (add-on)', activity: 'Classes and activities (add-on)' }[kind]}>
              {plans.filter((p) => p.kind === kind).map((p) => (
                <option key={p.id} value={p.id}>{p.name}, {rupees(p.price_inr)} (GST included)</option>
              ))}
            </optgroup>
          ))}
        </select>
      </label>
      {plan && <p className="small muted">{plan.length}{plan.bonus ? ` + ${plan.bonus}` : ''}{plan.benefits.length ? `. Includes ${plan.benefits.join(', ')}.` : '.'}</p>}
      {offers.length > 0 && (
        <div className="stack-sm">
          <span className="small" style={{ color: 'var(--text-2)', fontWeight: 500 }}>Offer</span>
          <div className="chips">
            <button type="button" className="chip" aria-pressed={!value.offer_id} onClick={() => pick(plan.id, '')}>No offer</button>
            {offers.map((o) => (
              <button type="button" key={o.id} className="chip" aria-pressed={value.offer_id === o.id} onClick={() => pick(plan.id, o.id)}>
                {o.name}: {o.label}
              </button>
            ))}
          </div>
        </div>
      )}
      {quote && (
        <div className="alert info">
          <span>
            {rupees(quote.price_inr)}{quote.discount_inr > 0 && <span className="muted"> (was {rupees(quote.list_price_inr)})</span>}.
            {' '}{quote.ends_on
              ? <>Runs from <strong>{date(quote.starts_on)}</strong> to <strong>{date(quote.ends_on)}</strong></>
              : <>Starting today it runs until <strong>{date(quote.ends_on_if_started_today)}</strong></>}
            {quote.bonus_label && <>, including {quote.bonus_label}</>}.
          </span>
        </div>
      )}
      <div className="form-grid">
        <label className="field">
          Amount received (₹)
          <input type="number" inputMode="numeric" min="0" value={value.amount_inr} onChange={(e) => onChange({ ...value, amount_inr: e.target.value })} required />
          {plan && Number(value.amount_inr) !== listed && value.amount_inr !== '' && (
            <span className="hint">Extra discount of {rupees(listed - Number(value.amount_inr))}</span>
          )}
        </label>
        {!hideStart && <label className="field">
          Starts on <span className="hint">Leave empty to continue after the current plan</span>
          <input type="date" value={value.starts_on} onChange={(e) => onChange({ ...value, starts_on: e.target.value })} />
        </label>}
      </div>
      <div className="stack-sm">
        <span className="small" style={{ color: 'var(--text-2)', fontWeight: 500 }}>Paid by</span>
        <Segmented label="Paid by" value={value.method} onChange={(m) => onChange({ ...value, method: m })} options={METHODS} />
      </div>
      {value.method !== 'cash' && (
        <label className="field">
          Reference <span className="hint">UPI transaction ID or card slip number (optional)</span>
          <input value={value.reference} onChange={(e) => onChange({ ...value, reference: e.target.value })} maxLength={120} />
        </label>
      )}
    </>
  );
}

export const emptyPayment = { plan_id: '', offer_id: '', amount_inr: '', starts_on: '', method: 'upi', reference: '' };

export function toPaymentBody(v) {
  return {
    plan_id: v.plan_id,
    offer_id: v.offer_id || null,
    method: v.method,
    amount_inr: v.amount_inr === '' ? null : Number(v.amount_inr),
    reference: v.reference,
    starts_on: v.starts_on || null,
  };
}

function StoreFields({ items, cart, setCart, value, onChange }) {
  const total = items.reduce((sum, i) => sum + (cart[i.id] || 0) * i.price_inr, 0);
  const set = (id, n) => setCart({ ...cart, [id]: Math.max(0, n) });
  if (!items.length) return <p className="muted">No items in the store yet. Add them in Store.</p>;
  return (
    <>
      <div className="list" role="group" aria-label="Items">
        {items.map((i) => {
          const n = cart[i.id] || 0;
          return (
            <div className="list-row" key={i.id}>
              <span className="grow">{i.name}<span className="tiny faint" style={{ display: 'block' }}>{rupees(i.price_inr)}, {i.stock} in stock</span></span>
              <span className="row" style={{ gap: 6, flexWrap: 'nowrap' }}>
                <button type="button" className="secondary small icon" aria-label={`One less ${i.name}`} disabled={!n} onClick={() => set(i.id, n - 1)}>−</button>
                <span className="num" style={{ minWidth: 22, textAlign: 'center' }}>{n}</span>
                <button type="button" className="secondary small icon" aria-label={`One more ${i.name}`} disabled={n >= i.stock} onClick={() => set(i.id, n + 1)}>+</button>
              </span>
            </div>
          );
        })}
      </div>
      <div className="row-between"><span className="muted">Total</span><strong className="num" style={{ fontSize: 20 }}>{paiseExact(total * 100)}</strong></div>
      <div className="stack-sm">
        <span className="small" style={{ color: 'var(--text-2)', fontWeight: 500 }}>Paid by</span>
        <Segmented label="Paid by" value={value.method} onChange={(m) => onChange({ ...value, method: m })} options={METHODS} />
      </div>
      {value.method !== 'cash' && (
        <label className="field">
          Reference <span className="hint">Optional</span>
          <input value={value.reference} onChange={(e) => onChange({ ...value, reference: e.target.value })} maxLength={120} />
        </label>
      )}
    </>
  );
}

/**
 * Records a payment taken at the desk: a membership or PT package for a member, or a store purchase
 * for a member or a walk-in. Pass `member` to fix the member, or let the owner search.
 */
export function RecordPaymentModal({ member, onClose, onDone, initialKind = 'plan' }) {
  const toast = useToast();
  const plans = useApi('/gym/plans');
  const [kind, setKind] = useState(initialKind);
  const store = useApi(kind === 'store' ? '/shop/items' : null);
  const [cart, setCart] = useState({});
  const [sale, setSale] = useState({ method: 'cash', reference: '', walkIn: false, customer_name: '' });
  const [who, setWho] = useState(member || null);
  const [q, setQ] = useState('');
  const [results, setResults] = useState([]);
  const [v, setV] = useState(emptyPayment);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (who || q.trim().length < 2) {
      setResults([]);
      return undefined;
    }
    const t = setTimeout(() => {
      api.get(`/members?q=${encodeURIComponent(q.trim())}&page_size=8`).then((r) => setResults(r.items)).catch(() => {});
    }, 250);
    return () => clearTimeout(t);
  }, [q, who]);

  const lines = Object.entries(cart).filter(([, n]) => n > 0).map(([item_id, qty]) => ({ item_id, qty }));

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      if (kind === 'store') {
        const res = await api.post('/billing/store-sale', {
          member_id: sale.walkIn ? null : who?.id, customer_name: sale.walkIn ? sale.customer_name : '',
          items: lines, method: sale.method, reference: sale.reference,
        });
        toast(`Store sale recorded: ${paiseExact(res.amount_paise)}.`);
        onDone?.(res);
        onClose();
        return;
      }
      const res = await api.post('/billing/payments', { member_id: who.id, ...toPaymentBody(v) });
      toast(`Payment recorded. ${who.full_name} is covered until ${date(res.subscription.ends_on)}. Invoice ${res.invoice.number}.`);
      onDone?.(res);
      onClose();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  const planList = useMemo(() => plans.data || [], [plans.data]);
  return (
    <Modal title="Record a payment" subtitle={kind === 'store' ? 'Shakes, drinks and snacks paid at the desk. Stock goes down straight away.' : 'For cash, UPI, card or bank payments taken at the desk. An invoice is created automatically.'} narrow tone="stone" onClose={onClose}>
      <form className="stack" onSubmit={submit}>
        <Segmented label="Payment for" value={kind} onChange={setKind}
          options={[{ value: 'plan', label: 'Membership or PT' }, { value: 'store', label: 'Store purchase' }]} />
        {kind === 'store' && !member && (
          <label className="check"><input type="checkbox" checked={sale.walkIn} onChange={(e) => setSale({ ...sale, walkIn: e.target.checked })} />Not a member (walk-in)</label>
        )}
        {kind === 'store' && sale.walkIn && !member ? (
          <label className="field">Name <span className="hint">Optional</span>
            <input value={sale.customer_name} onChange={(e) => setSale({ ...sale, customer_name: e.target.value })} maxLength={60} placeholder="For your records" />
          </label>
        ) : who ? (
          <div className="row-between panel" style={{ padding: '12px 14px', borderRadius: 14 }}>
            <span><strong>{who.full_name}</strong> <span className="muted small">{who.member_code}</span></span>
            {!member && <button type="button" className="quiet small" onClick={() => setWho(null)}>Change</button>}
          </div>
        ) : (
          <label className="field">
            Member
            <input autoFocus placeholder="Search by name, member ID or last 4 digits of phone" value={q} onChange={(e) => setQ(e.target.value)} />
            {results.length > 0 && (
              <div className="list panel" style={{ padding: '4px 12px', borderRadius: 14 }}>
                {results.map((r) => (
                  <button type="button" key={r.id} className="quiet" style={{ justifyContent: 'space-between', width: '100%', color: 'var(--text)' }} onClick={() => setWho(r)}>
                    <span>{r.full_name}</span>
                    <span className="muted small">{r.member_code}</span>
                  </button>
                ))}
              </div>
            )}
          </label>
        )}
        {kind === 'store'
          ? (store.data ? <StoreFields items={store.data} cart={cart} setCart={setCart} value={sale} onChange={setSale} /> : <p className="muted">Loading items…</p>)
          : <PlanFields plans={planList} value={v} onChange={setV} />}
        {error && <div className="alert error">{error}</div>}
        <div className="form-actions">
          <button type="button" className="ghost" onClick={onClose}>Cancel</button>
          {kind === 'store'
            ? <button disabled={busy || !lines.length || (!sale.walkIn && !who)}>{busy ? 'Saving…' : 'Record sale'}</button>
            : <button disabled={busy || !who || !v.plan_id}>{busy ? 'Saving…' : 'Record payment'}</button>}
        </div>
      </form>
    </Modal>
  );
}
