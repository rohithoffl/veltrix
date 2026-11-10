import { useState } from 'react';
import { DeleteButton, Empty, Modal, Segmented, Skeleton, useToast } from '../../components/ui';
import { api } from '../../lib/api';
import { date } from '../../lib/format';
import { useApi } from '../../lib/useApi';

const iso = (d) => d.toLocaleDateString('en-CA');

function thisMonth() {
  const now = new Date();
  const start = new Date(now.getFullYear(), now.getMonth(), 1);
  const end = new Date(now.getFullYear(), now.getMonth() + 1, 0);
  const name = start.toLocaleDateString('en-IN', { month: 'long' });
  return { name: `16 workouts in ${name}`, kind: 'counted_days', target: 16, starts_on: iso(start), ends_on: iso(end), reward_text: '', active: true };
}

/** Monthly challenges: members see their progress and the leaderboard; finishers earn 100 XP. */
export function Challenges() {
  const list = useApi('/gym/challenges');
  const toast = useToast();
  const [edit, setEdit] = useState(null);
  const today = iso(new Date());

  async function save(e) {
    e.preventDefault();
    const body = { ...edit, target: Number(edit.target) };
    delete body.id;
    delete body.completed;
    delete body.tenant_id;
    delete body.created_at;
    try {
      if (edit.id) await api.put(`/gym/challenges/${edit.id}`, body);
      else await api.post('/gym/challenges', body);
      toast('Challenge saved');
      setEdit(null);
      list.reload();
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  return (
    <section className="panel flush">
      <div className="panel-pad row-between">
        <p className="small muted" style={{ maxWidth: 620 }}>
          A goal for everyone this month, like "16 workouts in November". Members see their progress and the leaderboard in the
          app and on the gym TV (Floor → Open TV screen). Finishing earns 100 XP; add a reward to hand out at the desk.
        </p>
        <button className="small" onClick={() => setEdit(thisMonth())}>New challenge</button>
      </div>
      {!list.data ? <Skeleton height={160} /> : list.data.length === 0 ? <Empty title="No challenges yet">Start one for this month.</Empty> : (
        <div className="table-wrap">
          <table>
            <thead><tr><th>Challenge</th><th>Goal</th><th>Runs</th><th>Reward</th><th className="right">Finished</th><th>Status</th></tr></thead>
            <tbody>
              {list.data.map((c) => {
                const live = c.active && c.starts_on <= today && c.ends_on >= today;
                return (
                  <tr key={c.id} className="clickable" onClick={() => setEdit({ ...c })}>
                    <td>{c.name}</td>
                    <td className="nowrap">{c.target} {c.kind === 'visits' ? 'visits' : 'counted workouts'}</td>
                    <td className="nowrap small">{date(c.starts_on, { day: 'numeric', month: 'short' })} to {date(c.ends_on, { day: 'numeric', month: 'short' })}</td>
                    <td className="muted small">{c.reward_text || '—'}</td>
                    <td className="right num">{c.completed}</td>
                    <td>{live ? <span className="badge good">Live</span> : !c.active ? <span className="badge">Off</span> : c.starts_on > today ? <span className="badge orchid">Starts later</span> : <span className="badge">Ended</span>}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {edit && (
        <Modal title={edit.id ? `Edit ${edit.name}` : 'New challenge'} narrow onClose={() => setEdit(null)}>
          <form className="stack" onSubmit={save}>
            <label className="field">Name<input value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} required minLength={2} maxLength={60} /></label>
            <div className="stack-sm">
              <span className="small" style={{ color: 'var(--text-2)', fontWeight: 500 }}>Count</span>
              <Segmented label="Count" value={edit.kind} onChange={(k) => setEdit({ ...edit, kind: k })}
                options={[{ value: 'counted_days', label: 'Counted workouts' }, { value: 'visits', label: 'Visits' }]} />
              <span className="tiny muted">{edit.kind === 'counted_days' ? 'Days that counted towards their streak (15 min in the app and 4 workouts).' : 'Any check-in counts.'}</span>
            </div>
            <label className="field">Goal<input type="number" min="1" max="31" value={edit.target} onChange={(e) => setEdit({ ...edit, target: e.target.value })} required /></label>
            <div className="form-grid">
              <label className="field">Starts<input type="date" value={edit.starts_on} onChange={(e) => setEdit({ ...edit, starts_on: e.target.value })} required /></label>
              <label className="field">Ends<input type="date" value={edit.ends_on} min={edit.starts_on} onChange={(e) => setEdit({ ...edit, ends_on: e.target.value })} required /></label>
            </div>
            <label className="field">Reward <span className="hint">Optional, handed out at the desk</span>
              <input value={edit.reward_text} onChange={(e) => setEdit({ ...edit, reward_text: e.target.value })} maxLength={160} placeholder="A free protein shake" />
            </label>
            <label className="check"><input type="checkbox" checked={edit.active} onChange={(e) => setEdit({ ...edit, active: e.target.checked })} />On</label>
            <div className="form-actions">{edit.id && <span className="delete-slot"><DeleteButton path={`/gym/challenges/${edit.id}`} what="this challenge" onDone={() => { setEdit(null); list.reload(); }} /></span>}<button type="button" className="ghost" onClick={() => setEdit(null)}>Cancel</button><button>Save challenge</button></div>
          </form>
        </Modal>
      )}
    </section>
  );
}
