import { useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { GymBrand } from '../../components/GymLogo';
import { LogoUploader } from '../../components/LogoUploader';
import { ThemePicker, themeBody } from '../../components/ThemePicker';
import { Empty, ErrorNote, Modal, PageSkeleton, Tabs, useToast } from '../../components/ui';
import { api, getToken, setToken } from '../../lib/api';
import { RETURN_KEY } from '../../lib/support';
import { ago, date, dateTime, rupees, shortDate } from '../../lib/format';
import { useApi } from '../../lib/useApi';
import { GymInvoices } from './VxInvoices';

const LIFECYCLE = { trial: ['On trial', 'orchid'], subscribed: ['Subscribed', 'good'], suspended: ['Suspended', 'bad'], closed: ['Closed', ''] };
const HEALTH = { trial: 'Trial running', trial_ended: 'Trial has ended', paying: 'Paid up', overdue: 'Payment overdue', suspended: 'Suspended', closed: 'Closed' };
const todayIso = () => new Date().toLocaleDateString('en-CA');

function Stat({ label, value, sub }) {
  return (
    <div className="panel stack-sm">
      <span className="small muted">{label}</span>
      <strong className="num" style={{ fontSize: 28, letterSpacing: '-0.02em' }}>{value}</strong>
      {sub && <span className="tiny muted">{sub}</span>}
    </div>
  );
}

export default function GymDetail() {
  const { id } = useParams();
  const [params] = useSearchParams();
  const startInvoice = params.get('invoice');  // set right after onboarding: opens the new-invoice form
  const [tab, setTab] = useState(startInvoice ? 'invoices' : 'tracker');
  const g = useApi(`/platform/gyms/${id}`);
  if (!g.data) return g.error ? <ErrorNote error={g.error} onRetry={g.reload} /> : <PageSkeleton />;
  const gym = g.data;
  const [label, tone] = LIFECYCLE[gym.lifecycle] || [gym.lifecycle, ''];
  return (
    <>
      <div className="row-between" style={{ flexWrap: 'wrap', gap: 14 }}>
        <div className="stack-sm">
          <Link to="/gyms" className="small muted">All gyms</Link>
          <GymBrand gym={gym} size={48} />
          <span className="small muted">{gym.code}, since {date(gym.created_at)}</span>
        </div>
        <div className="stack-sm" style={{ alignItems: 'flex-end' }}>
          <span className={`badge ${tone}`}>{label}</span>
          <span className="small muted">{HEALTH[gym.health] || gym.health}{gym.using ? ', in use' : ', not used this week'}</span>
        </div>
      </div>
      <Tabs value={tab} onChange={setTab} tabs={[
        { key: 'tracker', label: 'Tracker' }, { key: 'subscription', label: 'Trial and billing' }, { key: 'invoices', label: 'Invoices' }, { key: 'features', label: 'Features' },
        { key: 'details', label: 'Details and branding' }, { key: 'support', label: 'Support' }]} />
      {tab === 'tracker' && <Tracker id={id} />}
      {tab === 'subscription' && <Subscription gym={gym} reload={g.reload} />}
      {tab === 'invoices' && <GymInvoices gym={gym} reload={g.reload} startKind={startInvoice && ['trial', 'subscription'].includes(startInvoice) ? startInvoice : null} />}
      {tab === 'features' && <Features gym={gym} reload={g.reload} />}
      {tab === 'details' && <Details gym={gym} reload={g.reload} />}
      {tab === 'support' && <Support gym={gym} />}
    </>
  );
}

// ------------------------------------------------------------------ tracker

function Tracker({ id }) {
  const t = useApi(`/platform/gyms/${id}/tracker?days=30`);
  if (!t.data) return t.error ? <ErrorNote error={t.error} onRetry={t.reload} /> : <PageSkeleton />;
  const d = t.data;
  const series = d.usage.series.map((x) => ({ ...x, label: shortDate(x.day) }));
  return (
    <div className="stack-lg">
      <div className="kpi-strip">
        <Stat label="Members" value={d.people.members} sub={`${d.people.members_login_7d} signed in this week, ${d.people.members_login_30d} this month`} />
        <Stat label="Staff" value={d.people.staff} sub={`${d.people.staff_login_7d} signed in this week`} />
        <Stat label="Gym visits (30 days)" value={d.floor.sessions} sub={`${d.floor.people} people, ${d.floor.app_minutes} minutes in the app`} />
        <Stat label="Paid by members (30 days)" value={rupees(d.member_payments.paid_inr)} sub={d.member_payments.problems ? `${d.member_payments.problems} payments need a look` : `${d.member_payments.paid_count} payments`} />
      </div>

      <section className="panel stack">
        <div className="row-between"><h3>App usage and speed, last 30 days</h3></div>
        <div className="kpi-strip">
          <Stat label="Requests" value={d.usage.requests} />
          <Stat label="Errors" value={`${d.usage.error_rate_pct}%`} sub={`${d.usage.errors} failed`} />
          <Stat label="Average response" value={d.usage.avg_ms ? `${d.usage.avg_ms} ms` : '—'} sub={`slowest ${d.usage.max_ms || 0} ms`} />
          <Stat label="Slow requests" value={d.usage.slow} sub="over 1.5 seconds" />
        </div>
        {series.length === 0 ? <Empty title="No usage recorded yet">{d.note}</Empty> : (
          <div className="chart-box">
            <ResponsiveContainer>
              <AreaChart data={series} margin={{ top: 8, right: 4, left: -8, bottom: 0 }}>
                <CartesianGrid vertical={false} strokeOpacity={0.2} />
                <XAxis dataKey="label" tickLine={false} axisLine={false} fontSize={12} />
                <YAxis tickLine={false} axisLine={false} fontSize={12} width={44} />
                <Tooltip />
                <Area type="monotone" dataKey="requests" name="Requests" stroke="var(--a)" fill="var(--a)" fillOpacity={0.18} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        )}
        <p className="tiny muted">{d.note}</p>
      </section>

      <div className="grid-2" style={{ alignItems: 'start' }}>
        <section className="panel stack">
          <h3>What this gym paid Veltrix</h3>
          {d.veltrix_payments.length === 0 ? <p className="muted">No payments recorded.</p> : (
            <div className="list">
              {d.veltrix_payments.map((p) => (
                <div className="list-row" key={p.id}>
                  <span className="grow small">{rupees(p.amount_inr)} by {p.method}{p.reference ? `, ${p.reference}` : ''}
                    {p.period_to && <span className="tiny muted" style={{ display: 'block' }}>covers {date(p.period_from)} to {date(p.period_to)}</span>}</span>
                  <span className="tiny muted nowrap">{date(p.paid_on)}</span>
                </div>
              ))}
            </div>
          )}
        </section>
        <section className="panel stack">
          <h3>Security events</h3>
          {d.security_events.length === 0 ? <p className="muted">Nothing unusual.</p> : (
            <div className="list">
              {d.security_events.slice(0, 10).map((e, i) => (
                <div className="list-row" key={i}><span className="grow small">{e.kind.replace(/_/g, ' ')}<span className="tiny muted" style={{ display: 'block' }}>{e.detail}</span></span><span className="tiny muted nowrap">{ago(e.created_at)}</span></div>
              ))}
            </div>
          )}
        </section>
      </div>

      <section className="panel stack">
        <h3>Recent activity log</h3>
        <div className="list">
          {d.activity_log.length === 0 && <p className="muted">Nothing yet.</p>}
          {d.activity_log.map((a, i) => (
            <div className="list-row" key={i}><span className="grow small">{a.action.replace(/[._]/g, ' ')}</span><span className="tiny muted nowrap">{dateTime(a.created_at)}</span></div>
          ))}
        </div>
      </section>
    </div>
  );
}

// ------------------------------------------------------------------ trial, subscription and what the gym pays

function DeleteGym({ gym, onClose }) {
  const toast = useToast();
  const navigate = useNavigate();
  const [code, setCode] = useState('');
  const [busy, setBusy] = useState(false);
  async function go(e) {
    e.preventDefault();
    setBusy(true);
    try {
      await api.del(`/platform/gyms/${gym.id}`, { body: { confirm_code: code } });
      toast(`${gym.name} deleted`);
      navigate('/gyms');
    } catch (err) {
      toast(err.message, 'error');
      setBusy(false);
    }
  }
  return (
    <Modal title={`Delete ${gym.name}`} narrow onClose={onClose}>
      <form className="stack" onSubmit={go}>
        <p>This permanently removes the gym with all its members, payments, invoices, packages and photos. Invoices you issued to this gym stay in your Invoices list for your records. It cannot be undone. Make sure you have a backup.</p>
        <label className="field">Type the gym code <strong>{gym.code}</strong> to confirm
          <input value={code} onChange={(e) => setCode(e.target.value)} autoComplete="off" />
        </label>
        <div className="form-actions">
          <button type="button" className="ghost" onClick={onClose}>Cancel</button>
          <button className="danger" disabled={busy || code.trim().toLowerCase() !== gym.code}>{busy ? 'Deleting…' : 'Delete for good'}</button>
        </div>
      </form>
    </Modal>
  );
}

function Subscription({ gym, reload }) {
  const toast = useToast();
  const pays = useApi(`/platform/gyms/${gym.id}/payments`);
  const [busy, setBusy] = useState(false);
  const [sub, setSub] = useState({ plan: 'standard', tier: 'pro', monthly_fee_inr: gym.monthly_fee_inr || '', paid_until: gym.paid_until || '' });
  const [days, setDays] = useState(7);
  const [erase, setErase] = useState(false);
  const [pay, setPay] = useState({ amount_inr: gym.monthly_fee_inr || '', paid_on: todayIso(), period_from: '', period_to: '', method: 'upi', reference: '', note: '' });

  async function act(action, extra = {}, okText = 'Done') {
    setBusy(true);
    try {
      await api.post(`/platform/gyms/${gym.id}/lifecycle`, { action, ...extra });
      toast(okText);
      reload();
    } catch (e) {
      toast(e.message, 'error');
    } finally {
      setBusy(false);
    }
  }

  async function record(e) {
    e.preventDefault();
    setBusy(true);
    try {
      await api.post(`/platform/gyms/${gym.id}/payments`, {
        amount_inr: Number(pay.amount_inr), paid_on: pay.paid_on || null, period_from: pay.period_from || null,
        period_to: pay.period_to || null, method: pay.method, reference: pay.reference, note: pay.note,
      });
      toast('Payment recorded');
      pays.reload();
      reload();
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      setBusy(false);
    }
  }

  const trial = gym.lifecycle === 'trial';
  return (
    <div className="stack-lg">
      <section className="panel stack">
        <h3>Where this gym stands</h3>
        <p>
          {trial && <>On trial{gym.trial_ends_on || gym.pro_until ? <> until <strong>{date(gym.trial_ends_on || gym.pro_until)}</strong>{gym.trial_days_left !== null && gym.trial_days_left !== undefined ? ` (${gym.trial_days_left} days left)` : ''}</> : ', no end date'}.</>}
          {gym.lifecycle === 'subscribed' && <>Subscribed since {date(gym.subscribed_on)}, {rupees(gym.monthly_fee_inr)} a month{gym.paid_until ? `, paid until ${date(gym.paid_until)}` : ''}.</>}
          {gym.lifecycle === 'suspended' && 'Suspended. Nobody at this gym can sign in.'}
          {gym.lifecycle === 'closed' && 'Closed.'}
        </p>

        {trial && (
          <div className="row" style={{ alignItems: 'flex-end' }}>
            <label className="field" style={{ maxWidth: 140 }}>Add days<input type="number" min="1" max="365" value={days} onChange={(e) => setDays(e.target.value)} /></label>
            <button className="secondary" disabled={busy} onClick={() => act('extend_trial', { days: Number(days) }, 'Trial extended')}>Extend trial</button>
          </div>
        )}
        {gym.lifecycle === 'closed' || gym.lifecycle === 'suspended' ? (
          <div className="row">
            <button disabled={busy} onClick={() => act('reactivate', {}, 'Gym reactivated')}>Reactivate</button>
            {gym.lifecycle === 'closed' && <button className="danger" disabled={busy} onClick={() => setErase(true)}>Delete gym and all its data</button>}
          </div>
        ) : (
          <div className="row">
            {!trial && <button className="secondary" disabled={busy} onClick={() => act('start_trial', { days: 14 }, 'Trial started')}>Start a new trial</button>}
            <button className="ghost" disabled={busy} onClick={() => window.confirm('Suspend this gym? Everyone there is signed out and cannot sign in until you reactivate.') && act('suspend', {}, 'Gym suspended')}>Suspend</button>
            <button className="ghost" disabled={busy} onClick={() => window.confirm('Close this gym? Everyone is signed out. You can reactivate it later.') && act('close', {}, 'Gym closed')}>Close</button>
          </div>
        )}
      </section>

      {erase && <DeleteGym gym={gym} onClose={() => setErase(false)} />}
      {trial && (
        <section className="panel stack">
          <div><h3>Confirm the subscription</h3><p className="small muted" style={{ marginTop: 4 }}>Moves this gym from the Trial list to the paid list, and sets what it pays each month.</p></div>
          <form className="stack" onSubmit={(e) => { e.preventDefault(); act('subscribe', { plan: sub.plan, tier: sub.tier, monthly_fee_inr: Number(sub.monthly_fee_inr || 0), paid_until: sub.paid_until || null }, 'Subscription confirmed'); }}>
            <div className="form-grid">
              <label className="field">Plan name<input value={sub.plan} onChange={(e) => setSub({ ...sub, plan: e.target.value })} maxLength={40} /></label>
              <label className="field">Features
                <select value={sub.tier} onChange={(e) => setSub({ ...sub, tier: e.target.value })}><option value="pro">Pro</option><option value="free">Free</option></select></label>
              <label className="field">Monthly fee (₹)<input type="number" min="0" value={sub.monthly_fee_inr} onChange={(e) => setSub({ ...sub, monthly_fee_inr: e.target.value })} required /></label>
              <label className="field">Paid until<input type="date" value={sub.paid_until} onChange={(e) => setSub({ ...sub, paid_until: e.target.value })} /></label>
            </div>
            <div className="form-actions"><button disabled={busy}>Confirm subscription</button></div>
          </form>
        </section>
      )}

      <section className="panel stack">
        <h3>Record a payment from this gym</h3>
        <form className="stack" onSubmit={record}>
          <div className="form-grid">
            <label className="field">Amount (₹)<input type="number" min="1" value={pay.amount_inr} onChange={(e) => setPay({ ...pay, amount_inr: e.target.value })} required /></label>
            <label className="field">Received on<input type="date" value={pay.paid_on} onChange={(e) => setPay({ ...pay, paid_on: e.target.value })} /></label>
            <label className="field">Covers from<input type="date" value={pay.period_from} onChange={(e) => setPay({ ...pay, period_from: e.target.value })} /></label>
            <label className="field">Covers until <span className="hint">Also moves "paid until"</span><input type="date" value={pay.period_to} min={pay.period_from || undefined} onChange={(e) => setPay({ ...pay, period_to: e.target.value })} /></label>
            <label className="field">Method
              <select value={pay.method} onChange={(e) => setPay({ ...pay, method: e.target.value })}>
                {['upi', 'bank', 'cash', 'card', 'razorpay', 'other'].map((m) => <option key={m} value={m}>{m}</option>)}
              </select></label>
            <label className="field">Reference<input value={pay.reference} onChange={(e) => setPay({ ...pay, reference: e.target.value })} maxLength={120} placeholder="UTR or receipt number" /></label>
          </div>
          <div className="form-actions"><button disabled={busy}>Record payment</button></div>
        </form>
        {pays.data && pays.data.length > 0 && (
          <div className="table-wrap">
            <table>
              <thead><tr><th>Received</th><th>Covers</th><th>Method</th><th>Reference</th><th className="right">Amount</th></tr></thead>
              <tbody>{pays.data.map((p) => (
                <tr key={p.id}><td>{date(p.paid_on)}</td><td className="muted small">{p.period_to ? `${date(p.period_from)} to ${date(p.period_to)}` : '—'}</td><td>{p.method}</td><td className="muted small">{p.reference || '—'}</td><td className="right num">{rupees(p.amount_inr)}</td></tr>
              ))}</tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}

// ------------------------------------------------------------------ feature switches

function Features({ gym, reload }) {
  const toast = useToast();
  const [busy, setBusy] = useState(null);
  const groups = gym.module_states.reduce((acc, m) => ({ ...acc, [m.group]: [...(acc[m.group] || []), m] }), {});

  async function set(key, value) {
    setBusy(key);
    try {
      await api.put(`/platform/gyms/${gym.id}/modules`, { modules: { [key]: value } });
      reload();
    } catch (e) {
      toast(e.message, 'error');
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="stack-lg">
      <section className="panel stack">
        <h3>Features for {gym.name}</h3>
        <p className="small muted">
          By default a gym gets what its plan includes ({gym.effective_tier === 'pro' ? 'Pro' : 'Free'} right now). Switch a feature on or off here for this gym alone, for example the fridge store, swimming or zumba.
          Switching one off hides it for everyone at the gym and blocks it on the server.
        </p>
      </section>
      {Object.entries(groups).map(([group, list]) => (
        <section className="panel flush" key={group}>
          <div className="panel-pad"><h3>{group}</h3></div>
          <div className="list">
            {list.map((m) => (
              <div className="list-row" key={m.key}>
                <span className="grow">{m.label}
                  <span className="tiny muted" style={{ display: 'block' }}>{m.on ? 'On' : 'Off'}{m.override === null || m.override === undefined ? ', following the plan' : m.override ? ', switched on for this gym' : ', switched off for this gym'}</span>
                </span>
                <select aria-label={`${m.label} setting`} value={m.override === null || m.override === undefined ? 'plan' : m.override ? 'on' : 'off'}
                  disabled={busy === m.key} style={{ width: 170 }}
                  onChange={(e) => set(m.key, e.target.value === 'plan' ? null : e.target.value === 'on')}>
                  <option value="plan">Follow the plan</option><option value="on">Always on</option><option value="off">Always off</option>
                </select>
              </div>
            ))}
          </div>
        </section>
      ))}
    </div>
  );
}

// ------------------------------------------------------------------ business details and branding

function Details({ gym, reload }) {
  const toast = useToast();
  const b = gym.business;
  const [f, setF] = useState({
    name: gym.name, phone: b.phone || '', address: b.address || '', gstin: b.gstin || '', gst_rate: b.gst_rate, prices_include_gst: b.prices_include_gst,
    invoice_prefix: b.invoice_prefix || '', autopilot_plans: b.autopilot_plans, streak_rest_days: b.streak_rest_days ?? 1,
    tier: gym.tier, pro_until: gym.pro_until || '', platform_notes: gym.platform_notes || '',
    look: { key: gym.theme, a: gym.theme_a || null, b: gym.theme_b || null },
  });
  const [busy, setBusy] = useState(false);

  async function save(e) {
    e.preventDefault();
    setBusy(true);
    try {
      await api.patch(`/platform/gyms/${gym.id}`, {
        name: f.name, phone: f.phone, address: f.address, gstin: f.gstin.trim().toUpperCase(), gst_rate: Number(f.gst_rate),
        prices_include_gst: f.prices_include_gst, invoice_prefix: f.invoice_prefix.trim().toUpperCase() || undefined,
        autopilot_plans: f.autopilot_plans, streak_rest_days: Number(f.streak_rest_days), tier: f.tier, platform_notes: f.platform_notes,
        ...themeBody(f.look), ...(f.pro_until ? { pro_until: f.pro_until } : { clear_pro_until: true }),
      });
      toast('Gym updated');
      reload();
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="stack-lg">
      <section className="panel stack">
        <h3>Logo</h3>
        <LogoUploader base={`/platform/gyms/${gym.id}`} gym={gym} onChanged={reload} />
      </section>
      <form className="panel stack" onSubmit={save}>
        <h3>Business details</h3>
        <div className="form-grid">
          <label className="field">Gym name<input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} required minLength={2} maxLength={120} /></label>
          <label className="field">Phone<input value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} maxLength={30} /></label>
          <label className="field">GSTIN <span className="hint">Empty = receipts without GST</span><input value={f.gstin} onChange={(e) => setF({ ...f, gstin: e.target.value.toUpperCase() })} maxLength={15} /></label>
          <label className="field">Default GST (%)<input type="number" min="0" max="28" step="0.01" value={f.gst_rate} onChange={(e) => setF({ ...f, gst_rate: e.target.value })} /></label>
          <label className="field">Invoice prefix<input value={f.invoice_prefix} onChange={(e) => setF({ ...f, invoice_prefix: e.target.value.toUpperCase() })} maxLength={8} /></label>
          <label className="field">Rest days a week in streaks<input type="number" min="0" max="3" value={f.streak_rest_days} onChange={(e) => setF({ ...f, streak_rest_days: e.target.value })} /></label>
        </div>
        <label className="field">Address<input value={f.address} onChange={(e) => setF({ ...f, address: e.target.value })} maxLength={300} /></label>
        <label className="check"><input type="checkbox" checked={f.prices_include_gst} onChange={(e) => setF({ ...f, prices_include_gst: e.target.checked })} />Package prices include GST</label>
        <label className="check"><input type="checkbox" checked={f.autopilot_plans} onChange={(e) => setF({ ...f, autopilot_plans: e.target.checked })} />Send plans to members automatically</label>
        <hr className="divider" />
        <div className="form-grid">
          <label className="field">Plan features
            <select value={f.tier} onChange={(e) => setF({ ...f, tier: e.target.value })}><option value="free">Free</option><option value="pro">Pro</option></select></label>
          {f.tier === 'pro' && <label className="field">Pro until <span className="hint">Empty = no end date</span><input type="date" value={f.pro_until} onChange={(e) => setF({ ...f, pro_until: e.target.value })} /></label>}
        </div>
        <div className="stack-sm">
          <span className="small" style={{ color: 'var(--text-2)', fontWeight: 500 }}>Colour scheme <span className="faint">(only the Veltrix team can change this)</span></span>
          <ThemePicker value={f.look} onChange={(look) => setF({ ...f, look })} />
        </div>
        <label className="field">Notes<textarea value={f.platform_notes} onChange={(e) => setF({ ...f, platform_notes: e.target.value })} maxLength={2000} /></label>
        <div className="form-actions"><button disabled={busy}>{busy ? 'Saving…' : 'Save changes'}</button></div>
      </form>
    </div>
  );
}

// ------------------------------------------------------------------ support: open the gym as its owner

function Support({ gym }) {
  const toast = useToast();
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const navigate = useNavigate();

  async function open(e) {
    e.preventDefault();
    setBusy(true);
    try {
      const res = await api.post(`/platform/gyms/${gym.id}/impersonate`, { reason });
      // Keep the team session for this tab only, so "Back to Veltrix" can restore it.
      sessionStorage.setItem(RETURN_KEY, getToken() || '');
      setToken(res.access_token);
      window.location.assign('/');
    } catch (err) {
      toast(err.message, 'error');
      setBusy(false);
    }
  }

  return (
    <section className="panel stack">
      <h3>Open {gym.name} as its owner</h3>
      <p className="small muted">
        For helping an owner with a problem. The session lasts 30 minutes, cannot change the owner's password, and is recorded with your reason
        (the gym's owner can see support access happened in the activity log).
      </p>
      <form className="stack" onSubmit={open}>
        <label className="field">Why are you opening it?<input value={reason} onChange={(e) => setReason(e.target.value)} required minLength={3} maxLength={300} placeholder="e.g. Helping set up GST on packages" /></label>
        <div className="form-actions"><button disabled={busy || reason.trim().length < 3}>{busy ? 'Opening…' : 'Open as owner'}</button></div>
      </form>
      <button className="quiet small" style={{ alignSelf: 'flex-start' }} onClick={() => navigate('/gyms')}>Back to all gyms</button>
    </section>
  );
}
