import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Icon } from '../../components/Icon';
import { ErrorNote, PageHead, PageSkeleton, useToast } from '../../components/ui';
import { api, openPdf } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { METHOD_LABEL, date, dateTime, paiseExact, rupees } from '../../lib/format';
import { payOnline } from '../../lib/razorpay';
import { useApi } from '../../lib/useApi';

export default function Account() {
  const { me } = useAuth();
  return (
    <>
      <PageHead title="Account" sub={`${me.full_name}${me.member_code ? `, member ${me.member_code}` : ''} at ${me.gym.name}`} />
      {me.role === 'member' && <Membership />}
      <ChangeSecret />
      {me.role === 'member' && (
        <section className="panel row-between">
          <span><strong>Your answers</strong><span className="small muted" style={{ display: 'block' }}>Changed weight, goal or diet? Update your answers to get a fresh plan.</span></span>
          <Link className="btn secondary" to="/welcome">Update answers</Link>
        </section>
      )}
    </>
  );
}

function Membership() {
  const { me } = useAuth();
  const toast = useToast();
  const b = useApi('/billing/me');
  const [busy, setBusy] = useState(null);
  if (!b.data) return b.error ? <ErrorNote error={b.error} onRetry={b.reload} /> : <PageSkeleton />;
  const m = b.data.status.membership;

  async function buy(plan) {
    setBusy(plan.id);
    try {
      const order = await api.post('/billing/checkout', { plan_id: plan.id });
      await payOnline(order, {
        name: me.gym.name,
        onPaid: () => { toast('Payment received. Your membership updates in a few seconds.'); setTimeout(() => b.reload(), 4000); },
        onFailed: (msg) => toast(msg, 'error'),
        onClosed: () => setBusy(null),
      });
    } catch (e) {
      toast(e.message, 'error');
      setBusy(null);
    }
  }

  return (
    <>
      <section className="panel raised stack">
        <div className="row-between">
          <h3>Membership</h3>
          {m.active ? <span className="badge good">Active</span> : <span className="badge bad">Not active</span>}
        </div>
        {m.active ? (
          <p><strong>{m.plan_name}</strong>, valid until {date(m.valid_until)}. <span className="muted">{m.days_left} days left.</span></p>
        ) : (
          <p className="muted">{m.expired_on ? `Ended on ${date(m.expired_on)}.` : 'No membership yet.'} Renew at the front desk{me.payments_enabled ? ' or below' : ''}.</p>
        )}
        {b.data.status.pt.active && <p className="small">Personal training until {date(b.data.status.pt.valid_until)}.</p>}
        {me.payments_enabled && (
          <div className="grid-2">
            {b.data.plans.map((p) => (
              <div key={p.id} className="panel row-between" style={{ background: 'var(--bg-deep)' }}>
                <span><strong>{p.name}</strong><span className="small muted" style={{ display: 'block' }}>{p.duration_days} days, {rupees(p.charge_paise / 100)}</span></span>
                <button className="small" disabled={busy !== null} onClick={() => buy(p)}>{busy === p.id ? 'Opening…' : 'Pay'}</button>
              </div>
            ))}
          </div>
        )}
      </section>
      <section className="panel flush">
        <div className="panel-pad"><h3>Payments and invoices</h3></div>
        {b.data.payments.length === 0 ? <p className="panel-pad muted">No payments yet.</p> : (
          <div className="table-wrap">
            <table>
              <thead><tr><th>Date</th><th>For</th><th>Method</th><th className="right">Amount</th><th>Invoice</th></tr></thead>
              <tbody>
                {b.data.payments.map((p) => (
                  <tr key={p.id}>
                    <td className="nowrap">{dateTime(p.paid_at)}</td>
                    <td>{p.description}</td>
                    <td>{METHOD_LABEL[p.method]}</td>
                    <td className="right num nowrap">{paiseExact(p.amount_paise)}</td>
                    <td>{p.invoice_id ? (
                      <button className="quiet small" onClick={() => openPdf(`/billing/invoices/${p.invoice_id}.pdf`, `${p.invoice_number}.pdf`).catch((e) => toast(e.message, 'error'))}>
                        <Icon name="download" size={15} className="" />{p.invoice_number}
                      </button>
                    ) : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}

function ChangeSecret() {
  const { me, signIn } = useAuth();
  const toast = useToast();
  const isPin = me.secret_kind === 'pin';
  const [f, setF] = useState({ current: '', next: '', again: '' });
  const [busy, setBusy] = useState(false);
  const word = isPin ? 'PIN' : 'password';
  async function save(e) {
    e.preventDefault();
    if (f.next !== f.again) {
      toast(`The two new ${word}s don't match`, 'error');
      return;
    }
    setBusy(true);
    try {
      const res = await api.post('/auth/change-secret', { current: f.current, new: f.next });
      await signIn(res.access_token);
      toast(`${isPin ? 'PIN' : 'Password'} changed. Other devices have been signed out.`);
      setF({ current: '', next: '', again: '' });
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      setBusy(false);
    }
  }
  const props = isPin ? { inputMode: 'numeric', maxLength: 6, className: 'pin-field' } : { minLength: 8 };
  const clean = (v) => (isPin ? v.replace(/\D/g, '') : v);
  return (
    <form className="panel stack" onSubmit={save}>
      <h3>Change your {word}</h3>
      <div className="form-grid">
        <label className="field">Current {word}<input type="password" {...props} value={f.current} onChange={(e) => setF({ ...f, current: clean(e.target.value) })} required autoComplete="current-password" /></label>
        <label className="field">New {word} {isPin && <span className="hint">4 to 6 digits</span>}<input type="password" {...props} value={f.next} onChange={(e) => setF({ ...f, next: clean(e.target.value) })} required autoComplete="new-password" /></label>
        <label className="field">New {word} again<input type="password" {...props} value={f.again} onChange={(e) => setF({ ...f, again: clean(e.target.value) })} required autoComplete="new-password" /></label>
      </div>
      <div className="form-actions"><button disabled={busy}>{busy ? 'Saving…' : `Change ${word}`}</button></div>
    </form>
  );
}
