import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { LogoMark } from '../../components/Logo';
import { ErrorNote, PageSkeleton } from '../../components/ui';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { useApi } from '../../lib/useApi';

function Stepper({ value, onChange, min, max, step = 1, label, unit }) {
  const n = Number(value);
  const set = (v) => onChange(Math.min(max, Math.max(min, Math.round(v * 10) / 10)));
  return (
    <label className="field">
      {label}
      <span className="stepper-num">
        <button type="button" aria-label={`Less ${label}`} onClick={() => set(n - step)}>−</button>
        <input type="number" inputMode="decimal" value={value} min={min} max={max} step={step} onChange={(e) => onChange(e.target.value)} aria-label={label} />
        <button type="button" aria-label={`More ${label}`} onClick={() => set(n + step)}>+</button>
        {unit && <span className="small muted" style={{ padding: '0 12px 0 4px' }}>{unit}</span>}
      </span>
    </label>
  );
}

function Choice({ options, value, onChange, multi = false }) {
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

export default function Onboarding() {
  const { me, reload, setMe } = useAuth();
  const navigate = useNavigate();
  const q = useApi('/coaching/questions');
  const existing = useApi('/coaching/profile');
  const [step, setStep] = useState(0);
  const [f, setF] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  if (!q.data || existing.loading) return <div className="onboard"><PageSkeleton /></div>;
  const form = f || (existing.data ? { ...existing.data } : {
    age: 25, sex: '', height_cm: 165, weight_kg: 65, goal: '', experience: '', days_per_week: 3, diet: '', conditions: [], pains: [],
  });
  const set = (k) => (v) => setF({ ...form, [k]: v });
  const first = me.full_name.split(' ')[0];

  async function submit() {
    setBusy(true);
    setError('');
    try {
      const res = await api.put('/coaching/profile', {
        ...form, age: Number(form.age), height_cm: Number(form.height_cm), weight_kg: Number(form.weight_kg), days_per_week: Number(form.days_per_week),
      });
      setMe({ ...me, has_profile: true });
      await reload();
      navigate(res.status === 'sent' ? '/plan?new=1' : '/home', { replace: true });
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  const steps = [
    {
      title: `Hi ${first}, tell us about you`,
      sub: 'Your plan is built from this. It takes about a minute.',
      ok: form.sex,
      body: (
        <>
          <div className="form-grid">
            <Stepper label="Age" value={form.age} onChange={set('age')} min={14} max={90} />
            <Stepper label="Height" unit="cm" value={form.height_cm} onChange={set('height_cm')} min={120} max={230} />
            <Stepper label="Weight" unit="kg" value={form.weight_kg} onChange={set('weight_kg')} min={30} max={250} step={0.5} />
          </div>
          <div className="stack-sm"><span className="small" style={{ fontWeight: 500, color: 'var(--text-2)' }}>Sex <span className="faint">(used for calorie maths)</span></span>
            <Choice options={{ female: 'Female', male: 'Male' }} value={form.sex} onChange={set('sex')} /></div>
        </>
      ),
    },
    {
      title: 'What are you training for?',
      sub: 'Pick the one that matters most right now.',
      ok: form.goal && form.experience,
      body: (
        <>
          <div className="stack-sm"><span className="small" style={{ fontWeight: 500, color: 'var(--text-2)' }}>Goal</span><Choice options={q.data.goals} value={form.goal} onChange={set('goal')} /></div>
          <div className="stack-sm"><span className="small" style={{ fontWeight: 500, color: 'var(--text-2)' }}>Training experience</span><Choice options={q.data.experience} value={form.experience} onChange={set('experience')} /></div>
          <label className="field">Training days per week: {form.days_per_week}
            <input type="range" min="2" max="6" value={form.days_per_week} onChange={(e) => set('days_per_week')(e.target.value)} />
          </label>
        </>
      ),
    },
    {
      title: 'How do you eat?',
      sub: 'Meals are built from home-style Indian food.',
      ok: form.diet,
      body: <Choice options={q.data.diets} value={form.diet} onChange={set('diet')} />,
    },
    {
      title: 'Anything your coach should know?',
      sub: 'If anything applies, a coach checks your plan before you get it. Skip if nothing does.',
      ok: true,
      body: (
        <>
          <div className="stack-sm"><span className="small" style={{ fontWeight: 500, color: 'var(--text-2)' }}>Do any of these apply to you?</span><Choice multi options={q.data.conditions} value={form.conditions} onChange={set('conditions')} /></div>
          <div className="stack-sm"><span className="small" style={{ fontWeight: 500, color: 'var(--text-2)' }}>Any pain right now?</span><Choice multi options={q.data.pains} value={form.pains} onChange={set('pains')} /></div>
        </>
      ),
    },
  ];
  const s = steps[step];
  const last = step === steps.length - 1;

  return (
    <div className="onboard">
      <div className="row-between"><LogoMark size={34} /><span className="small muted">{step + 1} of {steps.length}</span></div>
      <div className="onboard-step">{steps.map((_, i) => <span key={i} className={i <= step ? 'done' : ''} />)}</div>
      <div><h1>{s.title}</h1><p className="muted" style={{ marginTop: 8 }}>{s.sub}</p></div>
      <div className="stack-lg">{s.body}</div>
      <ErrorNote error={error ? { message: error } : null} />
      <div className="row-between">
        {step > 0 ? <button className="ghost" onClick={() => setStep(step - 1)}>Back</button> : <span />}
        {last ? (
          <button onClick={submit} disabled={busy}>{busy ? 'Building your plan…' : 'Make my plan'}</button>
        ) : (
          <button onClick={() => setStep(step + 1)} disabled={!s.ok}>Continue</button>
        )}
      </div>
    </div>
  );
}
