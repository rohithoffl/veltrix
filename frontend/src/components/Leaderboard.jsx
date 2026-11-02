import { useState } from 'react';
import { Link } from 'react-router-dom';
import { date } from '../lib/format';
import { LEVEL_STYLE } from '../lib/play';
import { useApi } from '../lib/useApi';
import { Icon } from './Icon';
import { Empty, Meter, Segmented, Skeleton } from './ui';

const METRIC = { counted_days: 'Workouts counted', visits: 'Visits', xp: 'XP' };

/** This month's challenges. For a member, with their progress. */
export function Challenges({ memberView = false }) {
  const { data } = useApi('/challenges/current');
  if (!data || data.length === 0) return null;
  return (
    <div className="stack">
      {data.map((c) => (
        <section className="panel stack challenge" key={c.id}>
          <div className="row-between" style={{ alignItems: 'flex-start' }}>
            <div>
              <span className="small muted">Challenge, {c.days_left === 0 ? 'last day' : `${c.days_left} days left`}</span>
              <h3 style={{ marginTop: 2 }}>{c.name}</h3>
              {c.reward_text && <p className="small"><Icon name="gift" size={15} className="" /> {c.reward_text}</p>}
            </div>
            {memberView && c.done ? <span className="badge good">Done</span> : <span className="small muted">{c.completed} done so far</span>}
          </div>
          {memberView && (
            <>
              <Meter value={c.progress / c.target} />
              <span className="small muted">{c.progress} of {c.target} {c.kind === 'visits' ? 'visits' : 'counted workouts'} between {date(c.starts_on, { day: 'numeric', month: 'short' })} and {date(c.ends_on, { day: 'numeric', month: 'short' })}</span>
            </>
          )}
        </section>
      ))}
    </div>
  );
}

/** The gym leaderboard. Members see first names; staff see full names. */
export function Leaderboard({ staff = false }) {
  const [metric, setMetric] = useState('counted_days');
  const [period, setPeriod] = useState('month');
  const { data, error } = useApi(`/leaderboard?metric=${metric}&period=${period}`);
  return (
    <section className="panel flush">
      <div className="panel-pad stack">
        <div className="row-between">
          <h3>Leaderboard</h3>
          <Segmented label="Period" value={period} onChange={setPeriod} options={[{ value: 'month', label: 'This month' }, { value: '30d', label: 'Last 30 days' }]} />
        </div>
        <Segmented label="Ranked by" value={metric} onChange={setMetric} options={Object.entries(METRIC).map(([value, label]) => ({ value, label }))} />
        {data?.me?.hidden && <p className="small muted">You're hidden from the leaderboard. Change it in <Link to="/account">Account</Link>.</p>}
        {!staff && !data?.me?.hidden && <p className="tiny muted">Shown by first name. You can hide yourself in Account.</p>}
      </div>
      {error ? <p className="panel-pad muted">{error.message}</p> : !data ? <div className="panel-pad"><Skeleton height={200} /></div> : data.rows.length === 0 ? (
        <Empty title="No one on the board yet">The first workout of {data.label} puts you on top.</Empty>
      ) : (
        <ol className="board">
          {data.rows.map((r) => (
            <li key={`${r.rank}-${r.name}-${r.score}`} className={r.me ? 'me' : ''}>
              <span className={`rank ${r.rank <= 3 ? '' : 'plain'}`}>{r.rank}</span>
              <span className="grow">
                <strong>{r.name}</strong>{r.me && <span className="small muted"> (you)</span>}
                {staff && r.member_code && <span className="tiny muted"> {r.member_code}</span>}
                <span className="level-tag" style={{ '--lv': LEVEL_STYLE[r.level]?.color }}>{r.level}</span>
              </span>
              <span className="num"><strong>{r.score}</strong> <span className="small muted">{metric === 'xp' ? 'XP' : metric === 'visits' ? (r.score === 1 ? 'visit' : 'visits') : (r.score === 1 ? 'workout' : 'workouts')}</span></span>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
