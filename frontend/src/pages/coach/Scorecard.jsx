import { useState } from 'react';
import { ErrorNote, PageHead, Person, Skeleton } from '../../components/ui';
import { useAuth } from '../../lib/auth';
import { date } from '../../lib/format';
import { useApi } from '../../lib/useApi';

const iso = (d) => d.toLocaleDateString('en-CA');

function monday(d) {
  const x = new Date(d);
  x.setDate(x.getDate() - ((x.getDay() + 6) % 7));
  return x;
}

function replyLabel(min) {
  if (min === null || min === undefined) return '—';
  if (min < 60) return `${min} min`;
  if (min < 48 * 60) return `${Math.round(min / 6) / 10} h`;
  return `${Math.round(min / 144) / 10} days`;
}

const replyTone = (min) => (min === null || min === undefined ? '' : min <= 120 ? 'good' : min <= 720 ? '' : 'bad');

const METRICS = [
  ['avg_reply_minutes', 'Average reply time', (v) => replyLabel(v), 'To members\' messages, from their message to the first coach reply'],
  ['messages_answered', 'Messages answered', (v) => v],
  ['checkins_answered', 'Check-ins answered', (v, s) => (s.role === 'trainer' ? `${v} of ${s.checkins_received}` : v)],
  ['plans_sent', 'Plans reviewed and sent', (v) => v],
  ['pt_sessions', 'PT sessions logged', (v) => v],
  ['clients_onboarded', 'Clients onboarded', (v) => v],
  ['records_logged', 'Personal records logged', (v) => v],
];

/** Weekly scorecard: trainers see their own, owners compare everyone. */
export default function Scorecard() {
  const { me } = useAuth();
  const [week, setWeek] = useState(iso(monday(new Date())));
  const { data, error, reload } = useApi(`/coach/scorecard?week=${week}`);
  const move = (days) => { const d = new Date(`${week}T00:00:00`); d.setDate(d.getDate() + days); setWeek(iso(d)); };
  const isCurrent = week === iso(monday(new Date()));
  const owner = me.role === 'admin';

  return (
    <>
      <PageHead title="Scorecard" sub={owner ? 'How each coach looked after members this week.' : 'How you looked after your clients this week.'}>
        <span className="row" style={{ flexWrap: 'nowrap' }}>
          <button className="secondary small" onClick={() => move(-7)}>Previous week</button>
          <button className="secondary small" disabled={isCurrent} onClick={() => move(7)}>Next week</button>
        </span>
      </PageHead>
      {error && <ErrorNote error={error} onRetry={reload} />}
      {!data ? <Skeleton height={320} /> : (
        <>
          <p className="small muted">{date(data.week_of)} to {date(data.week_end)}{isCurrent ? ' (this week, so far)' : ''}. Assigned clients come from each member's page.</p>
          <div className="scorecards">
            {data.staff.map((s) => {
              const alive = s.clients ? Math.round((s.streaks_alive / s.clients) * 100) : null;
              const trained = s.clients ? Math.round((s.clients_trained / s.clients) * 100) : null;
              return (
                <section className="panel stack" key={s.id}>
                  <Person name={s.full_name} sub={s.role === 'admin' ? 'Owner' : `${s.clients} assigned clients`} />
                  <div className="score-hero">
                    <div>
                      <span className="small muted">Clients with a streak alive</span>
                      <div className={`dots ${alive !== null && alive >= 50 ? 'ember' : ''}`} style={{ fontSize: 40 }}>{alive === null ? '—' : `${alive}%`}</div>
                      <span className="tiny muted">{s.streaks_alive} of {s.clients}</span>
                    </div>
                    <div>
                      <span className="small muted">Clients who trained this week</span>
                      <div className="dots" style={{ fontSize: 40 }}>{trained === null ? '—' : `${trained}%`}</div>
                      <span className="tiny muted">{s.clients_trained} of {s.clients}</span>
                    </div>
                  </div>
                  <dl className="facts">
                    {METRICS.map(([k, label, fmt, hint]) => (
                      <div key={k} title={hint}>
                        <dt>{label}</dt>
                        <dd className={k === 'avg_reply_minutes' ? replyTone(s[k]) : ''}><strong>{fmt(s[k], s)}</strong></dd>
                      </div>
                    ))}
                  </dl>
                </section>
              );
            })}
          </div>
          <p className="tiny muted">Reply time counts each member message this week until the first reply from any coach; the reply is credited to whoever sent it.</p>
        </>
      )}
    </>
  );
}
