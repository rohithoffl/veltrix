import { useState } from 'react';
import { WeightChart } from '../../components/WeightChart';
import { ErrorNote, PageHead, PageSkeleton, useToast } from '../../components/ui';
import { api } from '../../lib/api';
import { shortDate } from '../../lib/format';
import { useApi } from '../../lib/useApi';
import { TickScrubber } from '../../components/TickScrubber';

export default function Progress() {
  const toast = useToast();
  const list = useApi('/coaching/checkins');
  const profile = useApi('/coaching/profile');
  const [f, setF] = useState({ weight_kg: '', workouts_done: '', note: '' });
  const [busy, setBusy] = useState(false);
  if (!list.data) return list.error ? <ErrorNote error={list.error} onRetry={list.reload} /> : <PageSkeleton />;
  const planned = profile.data?.days_per_week || 3;
  const latest = list.data[0];

  async function save(e) {
    e.preventDefault();
    setBusy(true);
    try {
      await api.post('/coaching/checkins', { weight_kg: Number(f.weight_kg), workouts_done: Number(f.workouts_done), note: f.note });
      toast('Saved. Your coach can see it and will reply in Messages.');
      setF({ weight_kg: '', workouts_done: '', note: '' });
      list.reload();
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHead title="Progress" sub="A quick weekly check-in keeps your coach in the loop." />
      <div className="grid-2">
        <form className="panel stack" onSubmit={save}>
          <h3>How did this week go?</h3>
          <div className="form-grid">
            <label className="field">Weight today (kg)<input type="number" step="0.1" min="30" max="250" inputMode="decimal" placeholder={latest ? String(latest.weight_kg) : ''} value={f.weight_kg} onChange={(e) => setF({ ...f, weight_kg: e.target.value })} required /></label>
            <TickScrubber label={`Workouts done (of ${planned} planned)`} min={0} max={14} required value={f.workouts_done} onChange={(v) => setF({ ...f, workouts_done: v })} />
          </div>
          <label className="field">Anything your coach should know? <span className="hint">Training only</span>
            <textarea rows={3} value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} maxLength={1000} /></label>
          <div className="form-actions"><button disabled={busy}>{busy ? 'Saving…' : 'Save check-in'}</button></div>
        </form>
        <section className="panel stack">
          <h3>Your weight</h3>
          <WeightChart checkins={list.data} />
          {latest && list.data.length > 1 && (
            <p className="small muted">
              {(() => {
                const first = list.data[list.data.length - 1];
                const diff = Math.round((latest.weight_kg - first.weight_kg) * 10) / 10;
                return `${diff === 0 ? 'No change' : `${diff > 0 ? '+' : ''}${diff} kg`} since ${shortDate(first.week_of)}.`;
              })()}
            </p>
          )}
        </section>
      </div>
      <section className="panel flush">
        <div className="panel-pad"><h3>Past check-ins</h3></div>
        {list.data.length === 0 ? <p className="panel-pad muted">Your first check-in shows up here.</p> : (
          <div className="table-wrap">
            <table>
              <thead><tr><th>Week of</th><th className="right">Weight</th><th className="right">Workouts</th><th>Note</th><th>Coach</th></tr></thead>
              <tbody>
                {list.data.map((c) => (
                  <tr key={c.id}>
                    <td className="nowrap">{shortDate(c.week_of)}</td>
                    <td className="right num">{c.weight_kg} kg</td>
                    <td className="right num">{c.workouts_done} of {c.workouts_planned}</td>
                    <td className="muted">{c.note || '—'}</td>
                    <td>{c.replied_at ? <span className="badge good">Replied</span> : <span className="faint small">Not yet</span>}</td>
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
