import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { Icon } from '../../components/Icon';
import { RecordPaymentModal } from '../../components/PaymentForm';
import { Avatar, ErrorNote, Modal, PageSkeleton, useToast } from '../../components/ui';
import { api, openPdf } from '../../lib/api';
import { METHOD_LABEL, ago, date, dateTime, paiseExact } from '../../lib/format';
import { useApi } from '../../lib/useApi';

const GOAL = { lose_fat: 'Lose fat', build_muscle: 'Build muscle', get_stronger: 'Get stronger', stay_fit: 'Stay fit' };

export default function MemberDetail() {
  const { id } = useParams();
  const toast = useToast();
  const m = useApi(`/members/${id}`);
  const staff = useApi('/staff');
  const [paying, setPaying] = useState(false);
  const [pin, setPin] = useState(null);
  const [confirmOff, setConfirmOff] = useState(false);

  if (!m.data) return m.error ? <ErrorNote error={m.error} onRetry={m.reload} /> : <PageSkeleton />;
  const d = m.data;
  const mem = d.status.membership;
  const coaches = (staff.data || []).filter((s) => s.active);

  async function act(fn, ok) {
    try {
      await fn();
      if (ok) toast(ok);
      m.reload();
    } catch (e) {
      toast(e.message, 'error');
    }
  }

  return (
    <>
      <Link to="/members" className="small muted">Back to members</Link>
      <section className="panel raised">
        <div className="row-between" style={{ alignItems: 'flex-start' }}>
          <div className="row" style={{ gap: 16 }}>
            <Avatar name={d.full_name} size={56} />
            <div>
              <h1 style={{ fontSize: 26 }}>{d.full_name}</h1>
              <p className="muted" style={{ marginTop: 4 }}>
                {d.member_code}, joined {date(d.joined_on)}{d.phone ? <>, <a href={`tel:+91${d.phone}`}>+91 {d.phone.slice(0, 5)} {d.phone.slice(5)}</a></> : null}
              </p>
              <div className="row" style={{ marginTop: 10 }}>
                {!d.active && <span className="badge bad">Deactivated</span>}
                {mem.active ? <span className="badge good">Active until {date(mem.valid_until)}</span>
                  : mem.valid_until ? <span className="badge warn">Starts soon, until {date(mem.valid_until)}</span>
                    : <span className="badge bad">{mem.expired_on ? `Expired ${date(mem.expired_on)}` : 'No membership yet'}</span>}
                {d.status.pt.active && <span className="badge orchid">PT until {date(d.status.pt.valid_until)}</span>}
              </div>
            </div>
          </div>
          <div className="row">
            {d.active && <button onClick={() => setPaying(true)}>Record payment</button>}
          </div>
        </div>
        <div className="grid-3" style={{ marginTop: 22 }}>
          <div><span className="small muted">Visits in 30 days</span><div className="dots" style={{ fontSize: 34, marginTop: 6 }}>{d.visits_30d}</div></div>
          <div><span className="small muted">Current streak</span><div className="dots ember" style={{ fontSize: 34, marginTop: 6 }}>{d.current_streak || 0}</div></div>
          <div><span className="small muted">Last app sign-in</span><div style={{ fontSize: 18, marginTop: 10 }}>{ago(d.last_login_at)}</div></div>
        </div>
      </section>

      <div className="grid-2">
        <section className="panel stack">
          <h3>Coach</h3>
          <label className="field">
            Assigned coach
            <select value={d.coach_id || ''} onChange={(e) => act(() => api.put(`/members/${id}/coach`, { trainer_id: e.target.value || null }), 'Coach updated')}>
              <option value="">Owner (no trainer assigned)</option>
              {coaches.map((c) => <option key={c.id} value={c.id}>{c.full_name}{c.role === 'admin' ? ' (owner)' : ''}</option>)}
            </select>
          </label>
          {d.profile ? (
            <p className="small muted">Goal: {GOAL[d.profile.goal]}, {d.profile.days_per_week} days a week, {d.profile.experience}. <Link to={`/clients/${id}`}>Open coaching record</Link></p>
          ) : (
            <p className="small muted">They haven't answered the plan questions yet. They'll be asked when they next sign in.</p>
          )}
        </section>
        <section className="panel stack">
          <h3>Account</h3>
          <p className="small muted">They sign in with their mobile number and PIN. {d.consent_at ? `Agreed to data storage on ${date(d.consent_at)}.` : 'Added at the front desk.'}</p>
          <div className="row">
            <button className="secondary" onClick={() => act(async () => setPin((await api.post(`/members/${id}/reset-pin`)).pin))}>Reset PIN</button>
            {d.active ? (
              <button className="danger" onClick={() => setConfirmOff(true)}>Deactivate</button>
            ) : (
              <button className="secondary" onClick={() => act(() => api.patch(`/members/${id}`, { active: true }), 'Member reactivated')}>Reactivate</button>
            )}
          </div>
        </section>
      </div>

      <section className="panel flush">
        <div className="panel-pad"><h3>Payments and invoices</h3></div>
        {d.payments.length === 0 ? <p className="panel-pad muted">No payments yet.</p> : (
          <div className="table-wrap">
            <table>
              <thead><tr><th>Date</th><th>For</th><th>Method</th><th className="right">Amount</th><th>Invoice</th></tr></thead>
              <tbody>
                {d.payments.map((p) => (
                  <tr key={p.id}>
                    <td className="nowrap">{dateTime(p.paid_at || p.created_at)}</td>
                    <td>{p.description}{p.status !== 'paid' && <span className="badge warn" style={{ marginLeft: 8 }}>{p.status.replace(/_/g, ' ')}</span>}</td>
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

      <section className="panel flush">
        <div className="panel-pad"><h3>Plan history</h3></div>
        {d.subscriptions.length === 0 ? <p className="panel-pad muted">No plans yet.</p> : (
          <div className="table-wrap">
            <table>
              <thead><tr><th>Plan</th><th>From</th><th>Until</th><th>Status</th><th /></tr></thead>
              <tbody>
                {d.subscriptions.map((s) => (
                  <tr key={s.id}>
                    <td>{s.plan_name}</td>
                    <td className="nowrap">{date(s.starts_on)}</td>
                    <td className="nowrap">{date(s.ends_on)}</td>
                    <td>{s.status === 'cancelled' ? <span className="badge bad">Cancelled</span> : <span className="badge">Paid</span>}</td>
                    <td className="right">{s.status === 'active' && (
                      <button className="quiet small" onClick={() => window.confirm(`Cancel ${s.plan_name} (${date(s.starts_on)} to ${date(s.ends_on)})? Refund the money separately if needed.`) &&
                        act(() => api.post(`/billing/subscriptions/${s.id}/cancel`), 'Plan cancelled')}>Cancel</button>
                    )}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {paying && <RecordPaymentModal member={d} onClose={() => setPaying(false)} onDone={() => m.reload()} />}
      {pin && (
        <Modal title="New PIN" subtitle={`Share it with ${d.full_name.split(' ')[0]}. It is shown only once.`} narrow onClose={() => setPin(null)}>
          <div className="stack">
            <div className="panel row-between" style={{ background: 'var(--bg-deep)' }}>
              <span className="muted">PIN</span><span className="dots" style={{ fontSize: 40 }}>{pin}</span>
            </div>
            <p className="small muted">Their old PIN no longer works and they've been signed out on every device.</p>
            <div className="form-actions"><button onClick={() => setPin(null)}>Done</button></div>
          </div>
        </Modal>
      )}
      {confirmOff && (
        <Modal title={`Deactivate ${d.full_name}?`} narrow onClose={() => setConfirmOff(false)}>
          <div className="stack">
            <p className="muted">They'll be signed out and can't sign in or check in. Their history stays, and you can reactivate them any time.</p>
            <div className="form-actions">
              <button className="ghost" onClick={() => setConfirmOff(false)}>Keep active</button>
              <button className="danger" onClick={() => { setConfirmOff(false); act(() => api.patch(`/members/${id}`, { active: false }), 'Member deactivated'); }}>Deactivate</button>
            </div>
          </div>
        </Modal>
      )}
    </>
  );
}
