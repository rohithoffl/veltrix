import { useEffect, useMemo, useState } from 'react';
import QRCode from 'qrcode';
import { useNavigate } from 'react-router-dom';
import { api } from '../lib/api';
import { useAuth } from '../lib/auth';
import { date } from '../lib/format';
import { useApi } from '../lib/useApi';
import { Icon } from './Icon';
import { PlanFields, emptyPayment, toPaymentBody } from './PaymentForm';
import { PhotoCapture } from './PhotoCapture';
import { Modal, Segmented, useToast } from './ui';

const QUOTES = [
  'Small steps every day add up to big changes.',
  'The hardest part is showing up. You just did.',
  'Strong is built one rep at a time.',
  'Progress, not perfection.',
  'Your future self will thank you for today.',
  'Every workout counts, even the short ones.',
  'Consistency beats intensity. Keep showing up.',
  'You don’t have to be extreme, just consistent.',
];

const today = () => new Date().toLocaleDateString('en-CA');
const num = (v) => (v === '' || v === null || v === undefined ? null : Number(v));

const BODY = [
  ['height_cm', 'Height', 'cm', 100, 250], ['weight_kg', 'Weight', 'kg', 25, 300], ['body_fat_pct', 'Body fat', '%', 2, 70],
  ['chest_cm', 'Chest', 'cm', 40, 200], ['waist_cm', 'Waist', 'cm', 40, 200], ['hips_cm', 'Hips', 'cm', 40, 200],
  ['arm_cm', 'Arm', 'cm', 10, 80], ['thigh_cm', 'Thigh', 'cm', 20, 120],
];

function Chips({ options, value, onChange, multi = false }) {
  const pressed = (k) => (multi ? value.includes(k) : value === k);
  const toggle = (k) => (multi ? onChange(value.includes(k) ? value.filter((x) => x !== k) : [...value, k]) : onChange(k));
  return (
    <div className="chips">
      {Object.entries(options).map(([k, label]) => (
        <button type="button" key={k} className="chip" aria-pressed={pressed(k)} onClick={() => toggle(k)}>{label}</button>
      ))}
    </div>
  );
}

const Label = ({ children }) => <span className="small" style={{ color: 'var(--text-2)', fontWeight: 500 }}>{children}</span>;

const blank = {
  full_name: '', phone: '', sex: '', age: '', whatsapp_opt_in: false, fitness: true,
  height_cm: '', weight_kg: '', body_fat_pct: '', chest_cm: '', waist_cm: '', hips_cm: '', arm_cm: '', thigh_cm: '',
  goal: '', experience: '', days_per_week: 4, diet: '', conditions: [], pains: [], notes: '',
  start: today(), take_payment: true,
};

/**
 * Onboards a client at the gym (owner or trainer): photo, details, body measurements, fitness profile and
 * the first membership. Ends with a welcome card to send on WhatsApp.
 */
export function AddMemberModal({ onClose, onDone, initial }) {
  const toast = useToast();
  const plans = useApi('/gym/plans');
  const q = useApi('/coaching/questions');
  const [f, setF] = useState({ ...blank, ...(initial || {}) });
  const [pay, setPay] = useState({ ...emptyPayment, starts_on: today() });
  const [photo, setPhoto] = useState(null);
  const [camera, setCamera] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [created, setCreated] = useState(null);
  const set = (k) => (v) => setF({ ...f, [k]: v?.target ? v.target.value : v });

  useEffect(() => setPay((p) => ({ ...p, starts_on: f.start })), [f.start]);

  async function submit(e) {
    e.preventDefault();
    if (f.fitness && (!f.sex || !f.goal || !f.experience || !f.diet)) {
      setError('Pick sex, goal, experience and diet, or switch off "Fitness details".');
      return;
    }
    setBusy(true);
    setError('');
    try {
      const body = { full_name: f.full_name.trim(), phone: f.phone, joined_on: f.start || null, whatsapp_opt_in: f.whatsapp_opt_in };
      const m = Object.fromEntries(BODY.map(([k]) => [k, num(f[k])]));
      if (f.fitness) {
        body.profile = {
          age: Number(f.age), sex: f.sex, height_cm: Number(f.height_cm), weight_kg: Number(f.weight_kg), goal: f.goal,
          experience: f.experience, days_per_week: Number(f.days_per_week), diet: f.diet, conditions: f.conditions,
          pains: f.pains, notes: f.notes.trim(),
        };
      }
      if (Object.values(m).some((v) => v !== null)) body.measurement = { ...m, measured_on: f.start || null };
      if (f.take_payment) Object.assign(body, toPaymentBody({ ...pay, starts_on: f.start }));
      const res = await api.post('/members', body);
      if (photo) {
        await api.put(`/members/${res.id}/photo`, { data_url: photo })
          .catch((err) => toast(`Saved, but the photo didn't upload: ${err.message}`, 'error'));
      }
      onDone?.(res);
      setCreated({ ...res, name: f.full_name.trim(), phone: f.phone.replace(/\D/g, '').slice(-10), photo });
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  if (created) return <WelcomeCard member={created} onClose={onClose} />;

  return (
    <Modal title="Onboard a client" subtitle="Their photo, body measurements, health details and membership, all in one go." onClose={onClose}>
      <form className="stack-lg" onSubmit={submit}>
        <section className="stack">
          <div className="row" style={{ gap: 18, alignItems: 'flex-start' }}>
            <button type="button" className="quiet photo-slot" onClick={() => setCamera(true)} aria-label={photo ? 'Retake photo' : 'Take photo'}>
              {photo ? <img src={photo} alt="Client" /> : <span className="stack-sm" style={{ alignItems: 'center' }}><Icon name="camera" size={26} className="" /><span className="tiny">Take photo</span></span>}
            </button>
            <div className="stack grow" style={{ minWidth: 220 }}>
              <label className="field">Full name<input value={f.full_name} onChange={set('full_name')} required maxLength={100} autoFocus /></label>
              <label className="field">
                Mobile number
                <span className="phone-field"><span className="prefix">+91</span><input type="tel" inputMode="numeric" value={f.phone} onChange={set('phone')} required /></span>
              </label>
            </div>
          </div>
          <label className="check"><input type="checkbox" checked={f.whatsapp_opt_in} onChange={(e) => set('whatsapp_opt_in')(e.target.checked)} />They agreed to get membership updates on WhatsApp (ask them)</label>
        </section>

        <section className="stack">
          <div className="row-between">
            <h3>Fitness details</h3>
            <label className="check small"><input type="checkbox" checked={f.fitness} onChange={(e) => set('fitness')(e.target.checked)} />Fill in now</label>
          </div>
          {!f.fitness ? (
            <p className="small muted">They'll answer the questions themselves when they first sign in.</p>
          ) : (
            <>
              <div className="form-grid">
                <div className="stack-sm"><Label>Sex</Label><Segmented label="Sex" value={f.sex} onChange={set('sex')} options={[{ value: 'female', label: 'Female' }, { value: 'male', label: 'Male' }]} /></div>
                <label className="field">Age<input type="number" min="14" max="90" value={f.age} onChange={set('age')} required /></label>
              </div>
              <div className="stack-sm">
                <Label>Body measurements <span className="faint">(height and weight needed; the rest optional)</span></Label>
                <div className="measure-grid">
                  {BODY.map(([k, label, unit, min, max]) => (
                    <label className="field" key={k}>{label} <span className="hint">{unit}</span>
                      <input type="number" inputMode="decimal" step="0.1" min={min} max={max} value={f[k]} onChange={set(k)}
                        required={f.fitness && (k === 'height_cm' || k === 'weight_kg')} />
                    </label>
                  ))}
                </div>
              </div>
              {q.data && (
                <>
                  <div className="stack-sm"><Label>Goal</Label><Chips options={q.data.goals} value={f.goal} onChange={set('goal')} /></div>
                  <div className="stack-sm"><Label>Experience</Label><Chips options={q.data.experience} value={f.experience} onChange={set('experience')} /></div>
                  <div className="form-grid">
                    <label className="field">Training days a week
                      <select value={f.days_per_week} onChange={set('days_per_week')}>{[2, 3, 4, 5, 6].map((d) => <option key={d} value={d}>{d} days</option>)}</select>
                    </label>
                  </div>
                  <div className="stack-sm"><Label>Food</Label><Chips options={q.data.diets} value={f.diet} onChange={set('diet')} /></div>
                  <div className="stack-sm"><Label>Health conditions</Label><Chips multi options={q.data.conditions} value={f.conditions} onChange={set('conditions')} /></div>
                  <div className="stack-sm"><Label>Pain or old injuries</Label><Chips multi options={q.data.pains} value={f.pains} onChange={set('pains')} /></div>
                </>
              )}
              <label className="field">Notes for coaches <span className="hint">Injury details, medicines, allergies, what they want</span>
                <textarea rows={2} value={f.notes} onChange={set('notes')} maxLength={1000} style={{ minHeight: 64 }} />
              </label>
            </>
          )}
        </section>

        <section className="stack">
          <div className="row-between">
            <h3>Membership</h3>
            <label className="check small"><input type="checkbox" checked={f.take_payment} onChange={(e) => set('take_payment')(e.target.checked)} />Give a membership now</label>
          </div>
          <label className="field" style={{ maxWidth: 260 }}>Start date<input type="date" value={f.start} onChange={set('start')} required /></label>
          {f.take_payment ? <PlanFields plans={plans.data || []} value={pay} onChange={setPay} hideStart />
            : <p className="small muted">Add a membership later from their page.</p>}
        </section>

        {error && <div className="alert error">{error}</div>}
        <div className="form-actions">
          <button type="button" className="ghost" onClick={onClose}>Cancel</button>
          <button disabled={busy || (f.take_payment && !pay.plan_id)}>{busy ? 'Saving…' : 'Save client'}</button>
        </div>
      </form>
      {camera && <PhotoCapture onClose={() => setCamera(false)} onDone={(d) => { setPhoto(d); setCamera(false); }} />}
    </Modal>
  );
}

/** The card shown once a client is saved: welcome text, membership, quote, app link, gym code and PIN. */
export function WelcomeCard({ member, onClose }) {
  const { me } = useAuth();
  const toast = useToast();
  const navigate = useNavigate();
  const [qr, setQr] = useState(null);
  const quote = useMemo(() => QUOTES[Math.floor(Math.random() * QUOTES.length)], []);
  const gym = member.gym || { code: me.gym.code, name: me.gym.name };
  const first = member.name.split(' ')[0];
  const sub = member.payment?.subscription;
  const link = `${window.location.origin}/g/${gym.code}?welcome=1&phone=${member.phone}`;
  useEffect(() => { QRCode.toDataURL(link, { margin: 1, width: 360 }).then(setQr).catch(() => {}); }, [link]);

  const lines = [
    `Welcome to ${gym.name}, ${first}! 🎉`,
    '',
    ...(sub ? [`Membership: ${member.payment.description}`, `From ${date(sub.starts_on)} to ${date(sub.ends_on)}`] : []),
    `Member ID: ${member.member_code}`,
    ...(member.share ? [`Your invoice: ${member.share.url}`] : []),
    '',
    `Get the app: ${link}`,
    `Gym code: ${gym.code}`,
    `Sign in with your mobile number${member.pin ? ` and PIN ${member.pin}` : ' and PIN'}.`,
    '',
    `"${quote}"`,
    '',
    'Tip: open the link and tap "Add to Home Screen" so the app is one tap away.',
  ];
  const message = lines.join('\n');

  return (
    <Modal title={`Welcome, ${first}!`} subtitle={`${member.name} is now a member of ${gym.name}.`} onClose={onClose}>
      <div className="stack-lg">
        <div className="welcome-card">
          <div className="row" style={{ gap: 16, alignItems: 'center' }}>
            {member.photo ? <img className="member-photo" src={member.photo} alt={member.name} style={{ width: 72, height: 72 }} /> : null}
            <div>
              <h2 style={{ fontSize: 24 }}>{member.name}</h2>
              <p className="muted small">Member ID {member.member_code}</p>
            </div>
          </div>
          {sub ? (
            <div className="welcome-membership">
              <span className="small muted">Membership</span>
              <strong>{member.payment.description}</strong>
              <span>{date(sub.starts_on)} to {date(sub.ends_on)}</span>
            </div>
          ) : <p className="small muted">No membership yet. Add one from their page.</p>}
          <blockquote className="welcome-quote">“{quote}”</blockquote>
        </div>

        <div className="grid-2" style={{ alignItems: 'start' }}>
          <div className="stack">
            <div><span className="small muted">App link</span><p style={{ wordBreak: 'break-all' }}><a href={link} target="_blank" rel="noreferrer">{link.replace(/^https?:\/\//, '')}</a></p></div>
            <div className="row" style={{ gap: 24 }}>
              <div><span className="small muted">Gym code</span><div className="dots" style={{ fontSize: 26 }}>{gym.code}</div></div>
              {member.pin && <div><span className="small muted">PIN</span><div className="dots ember" style={{ fontSize: 26 }}>{member.pin}</div></div>}
            </div>
            <p className="tiny muted">The PIN is shown only once. They can change it in the app under Account.</p>
          </div>
          {qr && <div className="stack-sm" style={{ alignItems: 'center' }}><img src={qr} alt="QR code for the app link" style={{ width: 168, borderRadius: 14, background: '#fff', padding: 8 }} /><span className="tiny muted">Scan with their phone now</span></div>}
        </div>

        <div className="form-actions" style={{ flexWrap: 'wrap' }}>
          <button type="button" className="ghost" onClick={() => navigator.clipboard.writeText(message).then(() => toast('Welcome message copied'))}>Copy message</button>
          <button type="button" className="secondary" onClick={() => { onClose(); navigate(`/members/${member.id}`); }}>Open their page</button>
          {member.share && (
            <a className="btn secondary" href={member.share.whatsapp_url} target="_blank" rel="noreferrer">
              <Icon name="download" size={18} className="" />Send invoice only
            </a>
          )}
          <a className="btn" href={`https://wa.me/91${member.phone}?text=${encodeURIComponent(message)}`} target="_blank" rel="noreferrer">
            <Icon name="whatsapp" size={18} className="" />Send welcome{member.share ? ' + invoice' : ''} on WhatsApp
          </a>
        </div>
      </div>
    </Modal>
  );
}
