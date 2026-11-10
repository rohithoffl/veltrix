import { useState } from 'react';
import { Link } from 'react-router-dom';
import { MyFacilitiesCard } from '../../components/Facilities';
import { Icon } from '../../components/Icon';
import { ErrorNote, PageHead, PageSkeleton, useToast } from '../../components/ui';
import { api, openPdf } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { METHOD_LABEL, date, dateTime, paiseExact, rupees } from '../../lib/format';
import { PayByUpi } from '../../components/PayByUpi';
import { payOnline } from '../../lib/razorpay';
import { useApi } from '../../lib/useApi';

export default function Account() {
  const { me } = useAuth();
  return (
    <>
      <PageHead title="Account" sub={`${me.full_name}${me.member_code ? `, member ${me.member_code}` : ''} at ${me.gym.name}`} />
      {me.role === 'member' && <Membership />}
      {me.role === 'member' && (me.features || []).includes('facilities') && <MyFacilitiesCard />}
      {me.role === 'member' && <SimpleScreensPref />}
      {me.role === 'member' && <WhatsAppPref />}
      {me.role === 'member' && <LeaderboardPref />}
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
  const [chosen, setChosen] = useState({});
  const [upi, setUpi] = useState(null);
  if (!b.data) return b.error ? <ErrorNote error={b.error} onRetry={b.reload} /> : <PageSkeleton />;
  const m = b.data.status.membership;
  const memberships = b.data.plans.filter((p) => p.kind === 'membership');
  const pt = b.data.plans.filter((p) => p.kind === 'pt');
  const activities = b.data.plans.filter((p) => p.kind === 'activity');
  const st = b.data.status;

  async function buy(plan) {
    setBusy(plan.id);
    try {
      const order = await api.post('/billing/checkout', { plan_id: plan.id, offer_id: chosen[plan.id] || null });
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
      {upi && <PayByUpi amount={upi.amount} note={upi.plan.name} then="After you pay, show the confirmation to the front desk. They will confirm it and start your membership." onClose={() => setUpi(null)} />}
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
        {st.pt.active && (
          <p className="small">
            Personal training until {date(st.pt.valid_until)}
            {st.pt.sessions_total ? `: ${st.pt.sessions_left} of ${st.pt.sessions_total} sessions left` : ''}
            {st.pt.trainer_name ? ` with ${st.pt.trainer_name}` : ''}.
          </p>
        )}
        {(st.activities || []).map((a) => (
          <p className="small" key={a.activity}>{a.activity} until {date(a.valid_until)}{a.sessions_total ? `: ${a.sessions_left} of ${a.sessions_total} classes left` : ''}.</p>
        ))}
      </section>
      {[['Memberships', memberships], ['Personal training', pt], ['Classes and activities', activities]].map(([title, list]) => list.length > 0 && (
        <section key={title} className="stack">
          <h3>{title}</h3>
          <div className="grid-2">
            {list.map((p) => {
              const offer = p.offers.find((o) => o.id === chosen[p.id]);
              return (
                <div key={p.id} className="panel stack-sm">
                  <div className="row-between" style={{ alignItems: 'flex-start' }}>
                    <span>
                      <strong>{p.name}</strong>
                      <span className="small muted" style={{ display: 'block' }}>{p.length}{p.bonus ? ` + ${p.bonus}` : ''}</span>
                    </span>
                    <span style={{ textAlign: 'right' }}>
                      <strong className="num" style={{ fontSize: 20 }}>{rupees(offer ? offer.price_inr : p.charge_paise / 100)}</strong>
                      {offer && offer.price_inr < p.price_inr && <span className="tiny faint" style={{ display: 'block', textDecoration: 'line-through' }}>{rupees(p.price_inr)}</span>}
                    </span>
                  </div>
                  {p.benefits.length > 0 && (
                    <ul style={{ margin: 0, paddingLeft: 18, color: 'var(--text-2)', fontSize: 14 }}>
                      {p.benefits.map((x) => <li key={x}>{x}</li>)}
                    </ul>
                  )}
                  {p.offers.length > 0 && (
                    <div className="chips">
                      {p.offers.map((o) => (
                        <button key={o.id} type="button" className="chip" aria-pressed={chosen[p.id] === o.id}
                          onClick={() => setChosen({ ...chosen, [p.id]: chosen[p.id] === o.id ? undefined : o.id })}
                          title={o.description || undefined}>
                          {o.name}: {o.label}{o.valid_until ? `, till ${date(o.valid_until, { day: 'numeric', month: 'short' })}` : ''}
                        </button>
                      ))}
                    </div>
                  )}
                  {me.payments_enabled ? (
                    <button className="small" style={{ alignSelf: 'flex-start' }} disabled={busy !== null} onClick={() => buy(p)}>
                      {busy === p.id ? 'Opening…' : `Pay ${rupees(offer ? offer.price_inr : p.charge_paise / 100)}`}
                    </button>
                  ) : (
                    <span className="tiny faint">Pay at the front desk{p.offers.length ? ' and mention the offer' : ''}, or scan to pay.</span>
                  )}
                  <button className="secondary small" style={{ alignSelf: 'flex-start' }} onClick={() => setUpi({ plan: p, amount: offer ? offer.price_inr : p.charge_paise / 100 })}>Pay by UPI</button>
                </div>
              );
            })}
          </div>
        </section>
      ))}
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

function WhatsAppPref() {
  const { me, setMe } = useAuth();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  async function toggle(e) {
    const on = e.target.checked;
    setBusy(true);
    try {
      await api.put('/auth/me/whatsapp', { opt_in: on });
      setMe({ ...me, whatsapp_opt_in: on });
      toast(on ? 'WhatsApp updates turned on' : 'WhatsApp updates turned off');
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="panel">
      <label className="check">
        <input type="checkbox" checked={Boolean(me.whatsapp_opt_in)} disabled={busy} onChange={toggle} />
        <span><strong>WhatsApp updates</strong><br /><span className="small muted">A welcome message and a reminder before your membership ends. No promotions.</span></span>
      </label>
    </section>
  );
}

function LeaderboardPref() {
  const pref = useApi('/me/preferences');
  const toast = useToast();
  if (!pref.data) return null;
  const shown = pref.data.leaderboard !== 'hidden';
  async function toggle(e) {
    try {
      pref.setData(await api.put('/me/preferences', { leaderboard: e.target.checked ? 'first_name' : 'hidden' }));
      toast(e.target.checked ? "You'll appear on the leaderboard by first name." : "You're hidden from the leaderboard and the gym TV.");
    } catch (err) {
      toast(err.message, 'error');
    }
  }
  return (
    <section className="panel stack">
      <h3>Leaderboard</h3>
      <label className="check">
        <input type="checkbox" checked={shown} onChange={toggle} />
        <span>Show me on the gym leaderboard and TV<br /><span className="small muted">By first name only. Your badges and records stay yours either way.</span></span>
      </label>
    </section>
  );
}

function SimpleScreensPref() {
  const { me, reload } = useAuth();
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  async function choose(e) {
    const ui_mode = e.target.value;
    setBusy(true);
    try {
      await api.put('/auth/me/ui-mode', { ui_mode });
      await reload();
      toast('Saved');
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="panel stack-sm">
      <label className="field">
        <strong>How the app looks</strong>
        <select value={me.ui_mode || 'auto'} onChange={choose} disabled={busy}>
          <option value="auto">Automatic (simple screens if you are 40 or older)</option>
          <option value="simple">Simple screens: big text, only what you need</option>
          <option value="full">Full screens: everything</option>
        </select>
      </label>
    </section>
  );
}
