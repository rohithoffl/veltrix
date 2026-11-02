import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { ErrorNote, Modal, PageHead, PageSkeleton, Person, Segmented, useToast } from '../../components/ui';
import { useAuth } from '../../lib/auth';
import { api } from '../../lib/api';
import { ago, shortDate } from '../../lib/format';
import { useApi } from '../../lib/useApi';

export default function Today() {
  const { me } = useAuth();
  const navigate = useNavigate();
  const toast = useToast();
  const trainer = me.role === 'trainer';
  const [scope, setScope] = useState('gym');
  const t = useApi(`/coach/today?scope=${scope}`, { poll: 45000 });
  const [replying, setReplying] = useState(null);
  const [text, setText] = useState('');

  if (!t.data) return t.error ? <ErrorNote error={t.error} onRetry={t.reload} /> : <PageSkeleton />;
  const k = t.data.kpi;

  async function reply(e) {
    e.preventDefault();
    try {
      await api.post(`/coach/checkins/${replying.id}/reply`, { body: text });
      toast(`Reply sent to ${replying.full_name.split(' ')[0]}`);
      setReplying(null);
      setText('');
      t.reload();
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  const tiles = [
    [scope === 'gym' ? 'Members' : 'My clients', k.clients], ['Plans to review', k.needs_review, k.needs_review > 0],
    ['Unread messages', k.unread_messages, k.unread_messages > 0], ['Check-ins to answer', k.checkins_to_answer, k.checkins_to_answer > 0],
  ];

  return (
    <>
      <PageHead title="Coaching" sub={scope === 'gym' ? 'Coaching across every member of the gym.' : 'The members assigned to you, and what they need.'}>
        {trainer && <Segmented label="Whose members" value={scope} onChange={setScope} options={[{ value: 'gym', label: 'Whole gym' }, { value: 'mine', label: 'My clients' }]} />}
        {!trainer && <Link className="btn secondary" to="/clients">All clients</Link>}
      </PageHead>
      <section className="kpi-strip">
        {tiles.map(([label, v, hot]) => (
          <div className="kpi" key={label}><span className="label">{label}</span><span className={`value ${hot ? 'ember' : ''}`}>{v}</span></div>
        ))}
      </section>
      <p className="small muted">Autopilot sent {k.autopilot_sent_7d} plans in the last 7 days without needing you. {k.refresh_due > 0 && `${k.refresh_due} plans are due a refresh.`}</p>

      <div className="grid-2">
        <section className="panel stack">
          <div><h3>Plans to review</h3><p className="small muted" style={{ marginTop: 4 }}>These members reported pain or a health condition, so their plan waits for you.</p></div>
          {t.data.needs_review.length === 0 ? <p className="muted">Nothing waiting. Autopilot sent every plan it could.</p> : (
            <div className="list">
              {t.data.needs_review.map((r) => (
                <div className="list-row" key={r.id}>
                  <span className="grow"><Person name={r.full_name} sub={r.flags.join(', ') || 'Coach draft'} /></span>
                  <button className="small" onClick={() => navigate(`/clients/${r.user_id}?tab=plan`)}>Review</button>
                </div>
              ))}
            </div>
          )}
        </section>
        <section className="panel stack">
          <div><h3>Unread messages</h3></div>
          {t.data.unread.length === 0 ? <p className="muted">You're all caught up.</p> : (
            <div className="list">
              {t.data.unread.map((r) => (
                <div className="list-row" key={r.user_id}>
                  <span className="grow"><Person name={r.full_name} sub={`${r.unread} new, ${ago(r.last_at)}`} /></span>
                  <button className="secondary small" onClick={() => navigate(`/clients/${r.user_id}?tab=messages`)}>Reply</button>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>

      <section className="panel flush">
        <div className="panel-pad"><h3>Check-ins to answer</h3><p className="small muted" style={{ marginTop: 4 }}>Weekly check-ins from the last 2 weeks without a reply.</p></div>
        {t.data.checkins.length === 0 ? <p className="panel-pad muted">No check-ins waiting.</p> : (
          <div className="table-wrap">
            <table>
              <thead><tr><th>Client</th><th>Week of</th><th>Check-in</th><th>Note</th><th /></tr></thead>
              <tbody>
                {t.data.checkins.map((c) => (
                  <tr key={c.id}>
                    <td><Link to={`/clients/${c.user_id}?tab=progress`} style={{ color: 'inherit' }}><Person name={c.full_name} sub={c.member_code} /></Link></td>
                    <td className="nowrap">{shortDate(c.week_of)}</td>
                    <td className="nowrap">{c.weight_kg} kg, {c.workouts_done} of {c.workouts_planned} workouts</td>
                    <td className="muted">{c.note || '—'}</td>
                    <td className="right"><button className="secondary small" onClick={() => setReplying(c)}>Reply</button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {replying && (
        <Modal title={`Reply to ${replying.full_name}`} subtitle={`Week of ${shortDate(replying.week_of)}: ${replying.weight_kg} kg, ${replying.workouts_done} of ${replying.workouts_planned} workouts.${replying.note ? ` "${replying.note}"` : ''}`} narrow onClose={() => setReplying(null)}>
          <form className="stack" onSubmit={reply}>
            <textarea autoFocus value={text} onChange={(e) => setText(e.target.value)} placeholder="Great week. Keep protein up and add 2.5 kg to squats." required maxLength={2000} />
            <div className="form-actions"><button type="button" className="ghost" onClick={() => setReplying(null)}>Cancel</button><button disabled={!text.trim()}>Send reply</button></div>
          </form>
        </Modal>
      )}
    </>
  );
}
