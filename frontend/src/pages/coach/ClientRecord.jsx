import { useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { PlanEditor, PlanView } from '../../components/PlanView';
import { Thread } from '../../components/Thread';
import { WeightChart } from '../../components/WeightChart';
import { Avatar, ErrorNote, PageSkeleton, Tabs, useToast } from '../../components/ui';
import { api } from '../../lib/api';
import { useAuth, useFeature } from '../../lib/auth';
import { date, dateTime, shortDate } from '../../lib/format';
import { useApi } from '../../lib/useApi';

const GOAL = { lose_fat: 'Lose fat', build_muscle: 'Build muscle', get_stronger: 'Get stronger', stay_fit: 'Stay fit' };
const DIET = { veg: 'Vegetarian', eggetarian: 'Vegetarian + eggs', non_veg: 'Non-vegetarian', jain: 'Jain', vegan: 'Vegan' };

export default function ClientRecord() {
  const { id } = useParams();
  const { me } = useAuth();
  const [params, setParams] = useSearchParams();
  const tab = params.get('tab') || 'plan';
  const coaching = useFeature('coaching');
  const contestOn = useFeature('contest_prep');
  const rec = useApi(`/coach/clients/${id}`);

  if (!rec.data) return rec.error ? <ErrorNote error={rec.error} onRetry={rec.reload} /> : <PageSkeleton />;
  const d = rec.data;
  const draft = d.plans.find((p) => p.status === 'needs_review');

  return (
    <>
      <Link to={me.role === 'admin' ? '/coaching' : '/clients'} className="small muted">Back</Link>
      <div className="row" style={{ gap: 14 }}>
        <Avatar name={d.full_name} size={50} />
        <div>
          <h1 style={{ fontSize: 26 }}>{d.full_name}</h1>
          <p className="muted small" style={{ marginTop: 3 }}>
            {d.member_code}, {d.membership.membership.active ? `member until ${date(d.membership.membership.valid_until)}` : 'membership not active'}, {d.visits_30d} visits in 30 days
            {me.role === 'admin' && <>, <Link to={`/members/${id}`}>billing and account</Link></>}
          </p>
        </div>
      </div>
      <Tabs value={tab} onChange={(t) => setParams({ tab: t })} tabs={[
        { key: 'plan', label: draft && coaching ? 'Plan (review)' : 'Plan' },
        ...(coaching ? [{ key: 'messages', label: 'Messages' }] : []),
        { key: 'progress', label: coaching ? 'Progress' : 'PT sessions' }, { key: 'record', label: 'Client record' },
        ...(contestOn ? [{ key: 'contest', label: 'Contest prep' }] : []),
      ]} />
      {tab === 'plan' && <PlanTab d={d} id={id} reload={rec.reload} coaching={coaching} />}
      {tab === 'messages' && coaching && <MessagesTab id={id} />}
      {tab === 'progress' && <ProgressTab d={d} id={id} reload={rec.reload} coaching={coaching} />}
      {tab === 'record' && <RecordTab d={d} />}
      {tab === 'contest' && contestOn && <ContestTab d={d} id={id} reload={rec.reload} />}
    </>
  );
}

function PlanTab({ d, id, reload, coaching }) {
  const toast = useToast();
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  const draft = coaching ? d.plans.find((p) => p.status === 'needs_review') : null;
  const sent = d.plans.find((p) => p.status === 'sent');
  const shown = draft || sent;

  async function run(fn, ok) {
    setBusy(true);
    try {
      await fn();
      toast(ok);
      setEditing(false);
      reload();
    } catch (e) {
      toast(e.message, 'error');
    } finally {
      setBusy(false);
    }
  }

  if (!d.profile) return <div className="panel"><p className="muted">{d.full_name.split(' ')[0]} hasn't answered the plan questions yet. They're asked the next time they sign in.</p></div>;
  if (!shown && !coaching) return <div className="panel"><p className="muted">No plan yet. The member gets the starter plan when they answer the questions.</p></div>;
  if (!shown) {
    return (
      <div className="panel stack">
        <p className="muted">No plan yet.</p>
        <div><button disabled={busy} onClick={() => run(() => api.post(`/coach/clients/${id}/plans/regenerate`), 'Draft plan created')}>Draft a plan from their answers</button></div>
      </div>
    );
  }

  return (
    <section className="panel stack-lg">
      <div className="row-between">
        <div>
          {draft ? (
            <>
              <span className="badge warn">Draft, not sent yet</span>
              <p className="small muted" style={{ marginTop: 8 }}>
                {draft.source === 'autopilot' ? 'Drafted from their answers' : 'Saved by a coach'} on {dateTime(draft.created_at)}.
                {draft.flags.length > 0 && <> Flags: <strong style={{ color: 'var(--warn)' }}>{draft.flags.join(', ')}</strong>.</>}
              </p>
            </>
          ) : (
            <>
              <span className="badge good">Sent {date(sent.sent_at)}</span>
              <p className="small muted" style={{ marginTop: 8 }}>{sent.source === 'autopilot' ? 'Sent by Autopilot.' : 'Sent by a coach.'} Refresh due {date(sent.refresh_due)}.</p>
            </>
          )}
        </div>
        {!editing && coaching && (
          <div className="row">
            <button className="ghost small" disabled={busy} onClick={() => run(() => api.post(`/coach/clients/${id}/plans/regenerate`), 'New draft created from their latest answers')}>Redraft</button>
            <button className="secondary small" onClick={() => setEditing(true)}>Edit</button>
            {draft && <button className="quiet small" disabled={busy} onClick={() => run(() => api.post(`/coach/plans/${draft.id}/discard`), 'Draft discarded')}>Discard</button>}
            {draft && <button className="small" disabled={busy} onClick={() => run(() => api.post(`/coach/plans/${draft.id}/send`), 'Plan sent. They got a message.')}>Send to {d.full_name.split(' ')[0]}</button>}
          </div>
        )}
      </div>
      {draft?.flags.length > 0 && !editing && (
        <div className="alert warn">Check the training against their flags before sending. Exercises that load painful joints were already left out; adjust anything else that doesn't suit them.</div>
      )}
      {editing ? (
        <PlanEditor data={shown.data} busy={busy} onCancel={() => setEditing(false)}
          onSave={(body) => run(() => api.post(`/coach/clients/${id}/plans`, body), 'Draft saved. Review it, then send.')} />
      ) : (
        <PlanView data={shown.data} />
      )}
    </section>
  );
}

function MessagesTab({ id }) {
  const thread = useApi(`/coach/clients/${id}/messages`, { poll: 15000 });
  if (!thread.data) return thread.error ? <ErrorNote error={thread.error} /> : <PageSkeleton />;
  return (
    <section className="panel">
      <Thread messages={thread.data} mine="coach" placeholder="Reply to your client"
        onSend={async (body) => { await api.post(`/coach/clients/${id}/messages`, { body }); await thread.reload(true); }} />
    </section>
  );
}

function ProgressTab({ d, id, reload, coaching }) {
  const toast = useToast();
  const [s, setS] = useState({ duration_minutes: 60, weight_kg: '', notes: '' });
  async function log(e) {
    e.preventDefault();
    try {
      await api.post(`/coach/clients/${id}/sessions`, { duration_minutes: Number(s.duration_minutes), weight_kg: s.weight_kg === '' ? null : Number(s.weight_kg), notes: s.notes });
      toast('Session logged');
      setS({ duration_minutes: 60, weight_kg: '', notes: '' });
      reload();
    } catch (err) {
      toast(err.message, 'error');
    }
  }
  return (
    <>
      {coaching && (
        <section className="panel stack">
          <h3>Weight from weekly check-ins</h3>
          <WeightChart checkins={d.checkins} />
        </section>
      )}
      <div className={coaching ? 'grid-2' : ''}>
        {coaching && <section className="panel stack">
          <h3>Weekly check-ins</h3>
          {d.checkins.length === 0 ? <p className="muted">No check-ins yet.</p> : (
            <div className="list">
              {d.checkins.map((c) => (
                <div className="list-row" key={c.id}>
                  <span className="grow">
                    <strong>{shortDate(c.week_of)}: {c.weight_kg} kg, {c.workouts_done} of {c.workouts_planned} workouts</strong>
                    <span>{c.note || 'No note'}</span>
                  </span>
                  {c.replied_at ? <span className="badge">Replied</span> : <span className="badge warn">Awaiting reply</span>}
                </div>
              ))}
            </div>
          )}
        </section>}
        <section className="panel stack">
          <h3>Personal training sessions</h3>
          <form className="stack" onSubmit={log}>
            <div className="form-grid">
              <label className="field">Minutes<input type="number" min="1" max="300" value={s.duration_minutes} onChange={(e) => setS({ ...s, duration_minutes: e.target.value })} required /></label>
              <label className="field">Body weight (kg)<input type="number" step="0.1" value={s.weight_kg} onChange={(e) => setS({ ...s, weight_kg: e.target.value })} /></label>
            </div>
            <label className="field">What you did<textarea rows={2} value={s.notes} onChange={(e) => setS({ ...s, notes: e.target.value })} placeholder="Squat 60 kg x 8 x 3, form improving" style={{ minHeight: 64 }} /></label>
            <div className="form-actions"><button className="small">Log session</button></div>
          </form>
          <div className="list">
            {d.pt_sessions.map((p, i) => (
              <div className="list-row" key={i}>
                <span className="grow"><strong>{shortDate(p.session_date)}, {p.duration_minutes} min{p.weight_kg ? `, ${p.weight_kg} kg` : ''}</strong><span>{p.notes || '—'} ({p.trainer_name})</span></span>
              </div>
            ))}
          </div>
        </section>
      </div>
    </>
  );
}

function RecordTab({ d }) {
  const p = d.profile;
  if (!p) return <div className="panel muted">No answers yet.</div>;
  const rows = [
    ['Age', `${p.age}`], ['Sex', p.sex], ['Height', `${p.height_cm} cm`], ['Weight', `${p.weight_kg} kg`],
    ['Goal', GOAL[p.goal]], ['Experience', p.experience], ['Training days', `${p.days_per_week} a week`], ['Diet', DIET[p.diet]],
    ['Health', p.conditions.length ? p.conditions.join(', ').replace(/_/g, ' ') : 'Nothing reported'],
    ['Pain', p.pains.length ? p.pains.join(', ').replace(/_/g, ' ') : 'Nothing reported'],
  ];
  return (
    <section className="panel">
      <table>
        <tbody>
          {rows.map(([k, v]) => (
            <tr key={k}><td className="muted" style={{ width: 180 }}>{k}</td><td style={{ textTransform: k === 'Sex' || k === 'Experience' ? 'capitalize' : 'none' }}>{v}</td></tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function ContestTab({ d, id, reload }) {
  const toast = useToast();
  const c = d.contest;
  const [f, setF] = useState({
    division: c?.division || d.divisions[0], show_date: c?.show_date || '', activity: c?.activity || 'Training 4 to 5 days a week',
    body_fat: c?.body_fat ?? '', rules_notes: c?.rules_notes || '', shared_with_member: c?.shared_with_member || false,
  });
  async function save(e) {
    e.preventDefault();
    try {
      await api.put(`/coach/clients/${id}/contest`, { ...f, body_fat: f.body_fat === '' ? null : Number(f.body_fat) });
      toast(f.shared_with_member ? 'Timeline saved and shared' : 'Timeline drafted. Only coaches can see it.');
      reload();
    } catch (err) {
      toast(err.message, 'error');
    }
  }
  return (
    <div className="grid-2">
      <form className="panel stack" onSubmit={save}>
        <h3>Contest prep</h3>
        <div className="form-grid">
          <label className="field">Division<select value={f.division} onChange={(e) => setF({ ...f, division: e.target.value })}>{d.divisions.map((x) => <option key={x}>{x}</option>)}</select></label>
          <label className="field">Show date<input type="date" value={f.show_date} onChange={(e) => setF({ ...f, show_date: e.target.value })} required /></label>
          <label className="field">Activity<input value={f.activity} onChange={(e) => setF({ ...f, activity: e.target.value })} /></label>
          <label className="field">Body fat % <span className="hint">Optional</span><input type="number" step="0.1" min="0" max="60" value={f.body_fat} onChange={(e) => setF({ ...f, body_fat: e.target.value })} /></label>
        </div>
        <label className="field">Division rules for this show <span className="hint">Paste from the federation's current rulebook. Rules change each season.</span>
          <textarea rows={5} value={f.rules_notes} onChange={(e) => setF({ ...f, rules_notes: e.target.value })} maxLength={4000} />
        </label>
        <label className="check"><input type="checkbox" checked={f.shared_with_member} onChange={(e) => setF({ ...f, shared_with_member: e.target.checked })} />Show the timeline to {d.full_name.split(' ')[0]}</label>
        <div className="form-actions"><button>{c ? 'Update timeline' : 'Draft the timeline'}</button></div>
      </form>
      <section className="panel stack">
        <h3>Timeline</h3>
        {!c ? <p className="muted">Pick the division and show date to draft a week-by-week timeline. You review it before the client sees it.</p> : (
          <div className="timeline">
            {c.schedule.map((s) => (
              <div className="timeline-item" key={s.title}>
                <time dateTime={s.date}>{shortDate(s.date)}</time>
                <div><strong>{s.title}</strong><p className="small muted">{s.detail}</p></div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
