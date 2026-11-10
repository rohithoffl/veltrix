import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { Icon } from '../../components/Icon';
import { MemberRewardsPanel } from '../../components/Achievements';
import { MemberFacilitiesPanel } from '../../components/Facilities';
import { MemberPhoto } from '../../components/MemberPhoto';
import { RecordPaymentModal } from '../../components/PaymentForm';
import { PhotoCapture } from '../../components/PhotoCapture';
import { RecordsPanel } from '../../components/Records';
import { ErrorNote, Modal, PageSkeleton, useToast } from '../../components/ui';
import { api, openPdf } from '../../lib/api';
import { METHOD_LABEL, ago, date, dateTime, paiseExact } from '../../lib/format';
import { useApi } from '../../lib/useApi';
import { useAuth } from '../../lib/auth';

const GOAL = { lose_fat: 'Lose fat', build_muscle: 'Build muscle', get_stronger: 'Get stronger', stay_fit: 'Stay fit' };

export default function MemberDetail() {
  const { id } = useParams();
  const toast = useToast();
  const { me } = useAuth();
  const owner = me.role === 'admin';
  const m = useApi(`/members/${id}`);
  const staff = useApi(owner ? '/staff' : null);
  const [paying, setPaying] = useState(false);
  const [pin, setPin] = useState(null);
  const [confirmOff, setConfirmOff] = useState(false);
  const [confirmErase, setConfirmErase] = useState(false);
  const [camera, setCamera] = useState(false);
  const [photoVersion, setPhotoVersion] = useState(0);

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
            <button type="button" className="quiet photo-slot" style={{ width: 84, height: 84, borderStyle: d.has_photo ? 'solid' : 'dashed' }}
              onClick={() => setCamera(true)} aria-label={d.has_photo ? 'Retake photo' : 'Take photo'} title={d.has_photo ? 'Retake photo' : 'Take photo'}>
              {d.has_photo ? <MemberPhoto id={id} name={d.full_name} size={84} version={photoVersion} /> : <Icon name="camera" size={24} className="" />}
            </button>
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
                {d.status.pt.active && (
                  <span className="badge orchid">
                    PT until {date(d.status.pt.valid_until)}
                    {d.status.pt.sessions_total ? `, ${d.status.pt.sessions_left} of ${d.status.pt.sessions_total} sessions left` : ''}
                    {d.status.pt.trainer_name ? `, ${d.status.pt.trainer_name}` : ''}
                  </span>
                )}
                {(d.status.activities || []).map((a) => <span key={a.activity} className="badge">{a.activity} until {date(a.valid_until)}</span>)}
              </div>
            </div>
          </div>
          <div className="row">
            {d.phone && (
              <a className="btn secondary" href={`https://wa.me/91${d.phone}`} target="_blank" rel="noreferrer"><Icon name="whatsapp" size={16} className="" />WhatsApp</a>
            )}
            {owner && d.active && <button onClick={() => setPaying(true)}>Record payment</button>}
          </div>
        </div>
        <div className="grid-3" style={{ marginTop: 22 }}>
          <div><span className="small muted">Visits in 30 days</span><div className="dots" style={{ fontSize: 34, marginTop: 6 }}>{d.visits_30d}</div></div>
          <div>
            <span className="small muted">Current streak</span>
            <div className="dots ember" style={{ fontSize: 34, marginTop: 6 }}>{d.current_streak || 0}</div>
            <StreakBadge st={d.streak} />
          </div>
          <div><span className="small muted">Last app sign-in</span><div style={{ fontSize: 18, marginTop: 10 }}>{ago(d.last_login_at)}</div></div>
        </div>
      </section>

      <div className="grid-2">
        <ProfilePanel profile={d.profile} />
        <Measurements id={id} />
      </div>

      <MemberRewardsPanel memberId={id} />
      <RecordsPanel memberId={id} />

      <div className="grid-2">
        <section className="panel stack">
          <h3>Coach</h3>
          {!owner ? (
            <p>{d.coach_name ? <>Coached by <strong>{d.coach_name}</strong>.</> : 'No trainer assigned yet. The owner assigns coaches.'}</p>
          ) : <label className="field">
            Assigned coach
            <select value={d.coach_id || ''} onChange={(e) => act(() => api.put(`/members/${id}/coach`, { trainer_id: e.target.value || null }), 'Coach updated')}>
              <option value="">Owner (no trainer assigned)</option>
              {coaches.map((c) => <option key={c.id} value={c.id}>{c.full_name}{c.role === 'admin' ? ' (owner)' : ''}</option>)}
            </select>
          </label>}
          {d.profile ? (
            <p className="small muted">Goal: {GOAL[d.profile.goal]}, {d.profile.days_per_week} days a week, {d.profile.experience}. <Link to={`/clients/${id}`}>Open coaching record</Link></p>
          ) : (
            <p className="small muted">They haven't answered the plan questions yet. They'll be asked when they next sign in.</p>
          )}
        </section>
        {owner && <section className="panel stack">
          <h3>Account</h3>
          <p className="small muted">They sign in with their mobile number and PIN. {d.consent_at ? `Agreed to data storage on ${date(d.consent_at)}.` : 'Added at the front desk.'}</p>
          <div className="row">
            <button className="secondary" onClick={() => act(async () => setPin((await api.post(`/members/${id}/reset-pin`)).pin))}>Reset PIN</button>
            {d.active ? (
              <button className="danger" onClick={() => setConfirmOff(true)}>Deactivate</button>
            ) : (
              <button className="secondary" onClick={() => act(() => api.patch(`/members/${id}`, { active: true }), 'Member reactivated')}>Reactivate</button>
            )}
            {d.full_name !== 'Former member' && <button className="quiet" onClick={() => setConfirmErase(true)}>Erase data</button>}
          </div>
        </section>}
      </div>

      {owner && <section className="panel flush">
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
      </section>}

      {(me.features || []).includes('facilities') && (
        <section className="panel stack">
          <h3>Steam, sauna and more</h3>
          <MemberFacilitiesPanel memberId={id} />
        </section>
      )}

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
                    <td className="right">{owner && s.status === 'active' && (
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

      {camera && (
        <PhotoCapture onClose={() => setCamera(false)} onDone={(dataUrl) => {
          setCamera(false);
          act(async () => { await api.put(`/members/${id}/photo`, { data_url: dataUrl }); setPhotoVersion((v) => v + 1); }, 'Photo saved');
        }} />
      )}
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
      {confirmErase && (
        <Modal title={`Erase ${d.full_name}'s data?`} narrow onClose={() => setConfirmErase(false)}>
          <div className="stack">
            <p className="muted">Use this when a member asks you to delete their data. Their name, phone, photo, measurements, plans, check-ins and messages are removed for good and they can no longer sign in. Invoices and payments stay, because the gym must keep its financial records. This can't be undone.</p>
            <div className="form-actions">
              <button className="ghost" onClick={() => setConfirmErase(false)}>Cancel</button>
              <button className="danger" onClick={() => { setConfirmErase(false); act(() => api.post(`/members/${id}/erase`, { confirm: true }), 'Member data erased'); }}>Erase for good</button>
            </div>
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

const STREAK = {
  done: ['Trained today', 'good'],
  resting: ['Resting', ''],
  due: ['Must train today', 'warn'],
  frozen: ['Freeze covering today', 'orchid'],
};

function StreakBadge({ st }) {
  if (!st || !STREAK[st.status]) return null;
  const [label, tone] = STREAK[st.status];
  return <span className={`badge ${tone}`} style={{ marginTop: 6 }}>{label}{st.status === 'resting' && st.keep_by ? `, train by ${date(st.keep_by, { weekday: 'short' })}` : ''}</span>;
}

const DIET = { veg: 'Vegetarian', eggetarian: 'Eggetarian', non_veg: 'Non-vegetarian', jain: 'Jain', vegan: 'Vegan' };
const EXP = { beginner: 'Beginner', intermediate: 'Intermediate', advanced: 'Advanced' };
const CONDITION = { high_bp: 'High blood pressure', diabetes: 'Diabetes', heart: 'Heart condition', asthma: 'Asthma', thyroid: 'Thyroid', pcos: 'PCOS / PCOD', pregnant: 'Pregnant or recently gave birth', surgery: 'Recent surgery' };
const PAIN = { knee: 'Knee', lower_back: 'Lower back', shoulder: 'Shoulder', wrist: 'Wrist or elbow', neck: 'Neck', hip: 'Hip' };

function ProfilePanel({ profile: p }) {
  if (!p) {
    return (
      <section className="panel stack">
        <h3>Fitness profile</h3>
        <p className="small muted">Not filled in yet. They'll answer the questions when they first sign in.</p>
      </section>
    );
  }
  const rows = [
    ['Sex, age', `${p.sex === 'female' ? 'Female' : 'Male'}, ${p.age}`],
    ['Height, weight', `${Number(p.height_cm)} cm, ${Number(p.weight_kg)} kg`],
    ['Goal', `${GOAL[p.goal]}, ${p.days_per_week} days a week, ${EXP[p.experience]}`],
    ['Food', DIET[p.diet]],
    ['Health', p.conditions.length ? p.conditions.map((c) => CONDITION[c] || c).join(', ') : 'Nothing reported'],
    ['Pain or injuries', p.pains.length ? p.pains.map((c) => PAIN[c] || c).join(', ') : 'None'],
  ];
  return (
    <section className="panel stack">
      <h3>Fitness profile</h3>
      <dl className="facts">
        {rows.map(([k, v]) => <div key={k}><dt>{k}</dt><dd className={k === 'Health' && p.conditions.length ? 'warn' : ''}>{v}</dd></div>)}
      </dl>
      {p.notes && <div className="alert info"><span><strong>Notes:</strong> {p.notes}</span></div>}
    </section>
  );
}

const M_FIELDS = [
  ['weight_kg', 'Weight', 'kg'], ['body_fat_pct', 'Body fat', '%'], ['waist_cm', 'Waist', 'cm'], ['chest_cm', 'Chest', 'cm'],
  ['hips_cm', 'Hips', 'cm'], ['arm_cm', 'Arm', 'cm'], ['thigh_cm', 'Thigh', 'cm'], ['height_cm', 'Height', 'cm'],
];

function Measurements({ id }) {
  const list = useApi(`/members/${id}/measurements`);
  const toast = useToast();
  const [adding, setAdding] = useState(false);
  const [f, setF] = useState({});
  const rows = list.data || [];
  const shown = M_FIELDS.filter(([k]) => rows.some((r) => r[k] !== null));
  const first = rows[rows.length - 1];
  const last = rows[0];

  async function save(e) {
    e.preventDefault();
    const body = Object.fromEntries(Object.entries(f).filter(([, v]) => v !== '').map(([k, v]) => [k, k === 'notes' || k === 'measured_on' ? v : Number(v)]));
    try {
      await api.post(`/members/${id}/measurements`, body);
      toast('Measurements saved');
      setAdding(false);
      setF({});
      list.reload();
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  return (
    <section className="panel stack">
      <div className="row-between">
        <h3>Body measurements</h3>
        <button className="secondary small" onClick={() => setAdding(true)}>Add measurement</button>
      </div>
      {rows.length === 0 ? <p className="small muted">None recorded yet.</p> : (
        <>
          {rows.length > 1 && (
            <div className="row" style={{ gap: 18 }}>
              {shown.slice(0, 3).map(([k, label, unit]) => {
                if (first[k] === null || last[k] === null) return null;
                const diff = Math.round((last[k] - first[k]) * 10) / 10;
                return <span key={k} className="small"><span className="muted">{label} since {date(first.measured_on, { day: 'numeric', month: 'short' })}:</span> <strong className={diff < 0 ? 'good' : ''}>{diff > 0 ? '+' : ''}{diff} {unit}</strong></span>;
              })}
            </div>
          )}
          <div className="table-wrap">
            <table>
              <thead><tr><th>Date</th>{shown.map(([k, label, unit]) => <th key={k} className="right">{label} ({unit})</th>)}<th>By</th></tr></thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.id}>
                    <td className="nowrap">{date(r.measured_on)}</td>
                    {shown.map(([k]) => <td key={k} className="right num">{r[k] ?? '—'}</td>)}
                    <td className="muted small">{r.recorded_by_name || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
      {adding && (
        <Modal title="Add measurements" subtitle="Fill in what you measured today. Empty boxes are skipped." narrow onClose={() => setAdding(false)}>
          <form className="stack" onSubmit={save}>
            <div className="measure-grid" style={{ gridTemplateColumns: 'repeat(2, minmax(0, 1fr))' }}>
              {M_FIELDS.map(([k, label, unit]) => (
                <label className="field" key={k}>{label} <span className="hint">{unit}</span>
                  <input type="number" inputMode="decimal" step="0.1" value={f[k] ?? ''} onChange={(e) => setF({ ...f, [k]: e.target.value })} />
                </label>
              ))}
            </div>
            <label className="field">Notes<input value={f.notes ?? ''} onChange={(e) => setF({ ...f, notes: e.target.value })} maxLength={500} /></label>
            <div className="form-actions"><button type="button" className="ghost" onClick={() => setAdding(false)}>Cancel</button><button>Save</button></div>
          </form>
        </Modal>
      )}
    </section>
  );
}
