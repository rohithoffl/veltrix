import { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { Challenges, Leaderboard } from '../../components/Leaderboard';
import { Empty, ErrorNote, Modal, PageHead, Person, Skeleton, Tabs, useToast } from '../../components/ui';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { daysAgo, date, dateTime, time } from '../../lib/format';
import { useApi } from '../../lib/useApi';

export default function Floor() {
  const { me } = useAuth();
  const owner = me.role === 'admin';
  const [params, setParams] = useSearchParams();
  const tab = params.get('tab') || 'today';
  const setTab = (t) => setParams(t === 'today' ? {} : { tab: t });
  const tabs = [{ key: 'today', label: 'Check-ins' }, { key: 'streaks', label: 'Streaks' }, { key: 'board', label: 'Leaderboard' }];
  if (owner) tabs.push({ key: 'shifts', label: 'Trainer shifts' });
  return (
    <>
      <PageHead title="Floor" sub={owner ? "Who's training, who's keeping their streak, and when your trainers worked." : "Who's training today, and who's keeping their streak."}>
        <Link className="btn secondary" to="/tv">Open TV screen</Link>
      </PageHead>
      <Tabs tabs={tabs} value={tab} onChange={setTab} />
      {tab === 'streaks' ? <Streaks /> : tab === 'board' ? <><Challenges /><Leaderboard staff /></> : tab === 'shifts' && owner ? <Shifts /> : <CheckIns />}
    </>
  );
}

const STREAK = {
  done: ['Trained today', 'good'],
  resting: ['Resting', ''],
  due: ['Must train today', 'warn'],
  frozen: ['Freeze covering today', 'orchid'],
  none: ['No streak', 'faint'],
};

function Streaks() {
  const { data, error, reload } = useApi('/attendance/streaks', { poll: 120000 });
  const levels = useApi('/levels/members');
  const navigate = useNavigate();
  const [filter, setFilter] = useState('all');
  if (error) return <ErrorNote error={error} onRetry={reload} />;
  if (!data) return <Skeleton height={300} />;
  const c = data.counts;
  const rows = data.members.filter((m) => filter === 'all' || m.status === filter);
  const tiles = [
    ['all', 'All members', data.members.length],
    ['done', 'Trained today', c.done],
    ['resting', 'Resting', c.resting],
    ['frozen', 'On a freeze', c.frozen],
    ['due', 'Must train today', c.due],
    ['none', 'No streak', c.none],
  ];
  return (
    <>
      <section className="kpi-strip" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))' }}>
        {tiles.map(([key, label, v]) => (
          <button key={key} className="kpi" aria-pressed={filter === key} onClick={() => setFilter(key)}
            style={filter === key ? { outline: '2px solid var(--a)', outlineOffset: -2 } : undefined}>
            <span className="label">{label}</span>
            <span className={`value ${key === 'due' && v ? 'ember' : ''}`}>{v}</span>
          </button>
        ))}
      </section>
      <p className="small muted">
        {data.rest_days > 0 ? `Members can rest any ${data.rest_days} day${data.rest_days === 1 ? '' : 's'} in 7, together or apart; streak freezes cover the odd extra day. ` : 'Streaks need a counted workout every day. '}
        A nudge to members who must train today saves their streak.
      </p>
      <section className="panel flush">
        {rows.length === 0 ? <Empty title="No one here">Pick another group above.</Empty> : (
          <div className="table-wrap">
            <table>
              <thead><tr><th>Member</th><th className="right">Streak</th><th className="right">Best</th><th className="right">Freezes</th><th>Today</th><th className="right">Visits, 30 days</th><th>Last visit</th><th>Coach</th></tr></thead>
              <tbody>
                {rows.map((m, i) => {
                  const [label, tone] = STREAK[m.status];
                  return (
                    <tr key={m.id} className="clickable" onClick={() => navigate(`/members/${m.id}`)}>
                      <td><span className="row" style={{ gap: 10, flexWrap: 'nowrap' }}>
                        {filter === 'all' && m.current > 0 && i < 3 && <span className="rank">{i + 1}</span>}
                        <Person name={m.full_name} sub={m.member_code} level={levels.data?.[m.id]?.name || 'Rookie'} />
                      </span></td>
                      <td className="right"><span className={`dots ${m.current ? 'ember' : 'faint'}`} style={{ fontSize: 22 }}>{m.current}</span></td>
                      <td className="right num muted">{m.longest}</td>
                      <td className="right num muted">{m.freezes || '—'}</td>
                      <td>{tone === 'faint' ? <span className="faint small">{label}</span> : <span className={`badge ${tone}`}>{label}{m.status === 'resting' && m.keep_by ? `, by ${date(m.keep_by, { weekday: 'short' })}` : ''}</span>}</td>
                      <td className="right num">{m.visits_30d}</td>
                      <td className="nowrap muted">{m.last_visit ? daysAgo(m.last_visit) : 'Never'}</td>
                      <td className="muted">{m.coach_name || '—'}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}

function CheckIns() {
  const [day, setDay] = useState(new Date().toLocaleDateString('en-CA'));
  const list = useApi(`/attendance/day?day=${day}`, { poll: 60000 });
  const inside = (list.data || []).filter((r) => !r.left_at).length;
  return (
    <section className="panel flush">
      <div className="panel-pad row-between">
        <label className="field" style={{ maxWidth: 220 }}>Day<input type="date" value={day} onChange={(e) => setDay(e.target.value)} /></label>
        {list.data && <span className="row small muted">{inside > 0 && <span className="badge live"><span className="pulse-dot" />{inside} inside now</span>}{list.data.length} check-ins</span>}
      </div>
      {list.error && <div className="panel-pad"><ErrorNote error={list.error} onRetry={list.reload} /></div>}
      {!list.data ? <div className="panel-pad"><Skeleton height={200} /></div> : list.data.length === 0 ? (
        <p className="panel-pad muted">No check-ins on {date(day)}.</p>
      ) : (
        <div className="table-wrap">
          <table>
            <thead><tr><th>Member</th><th>In</th><th>Out</th><th className="right">App time</th><th className="right">Workouts</th><th>Streak day</th></tr></thead>
            <tbody>
              {list.data.map((r) => (
                <tr key={r.user_id}>
                  <td><Person name={r.full_name} sub={r.member_code || r.role} /></td>
                  <td className="nowrap">{time(r.entered_at)}</td>
                  <td className="nowrap">{r.left_at ? time(r.left_at) : <span className="badge live"><span className="pulse-dot" />Inside</span>}</td>
                  <td className="right num">{r.app_minutes} min</td>
                  <td className="right num">{r.workouts}</td>
                  <td>{r.qualified ? <span className="badge good">Counted, {r.current_streak} day streak</span> : <span className="faint small">Not yet</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function Shifts() {
  const report = useApi('/shifts/report');
  const toast = useToast();
  const [closing, setClosing] = useState(null);
  const [when, setWhen] = useState('');
  if (report.error) return <ErrorNote error={report.error} onRetry={report.reload} />;
  if (!report.data) return <Skeleton height={240} />;
  const r = report.data;

  async function close() {
    try {
      await api.post(`/shifts/${closing.id}/close`, { clock_out: new Date(when).toISOString() });
      toast('Shift closed');
      setClosing(null);
      report.reload();
    } catch (e) {
      toast(e.message, 'error');
    }
  }

  return (
    <>
      <section className="panel stack">
        <div><h3>Hours by trainer</h3><p className="small muted" style={{ marginTop: 4 }}>{date(r.from)} to {date(r.to)}</p></div>
        {r.totals.length === 0 ? <p className="muted">No shifts in this period.</p> : (
          <div className="grid-3">
            {r.totals.map((t) => (
              <div key={t.trainer_id} className="panel" style={{ background: 'var(--bg-deep)' }}>
                <Person name={t.full_name} sub={`${t.shifts} shifts`} />
                <div className="dots" style={{ fontSize: 34, marginTop: 14 }}>{Math.round(t.hours)}<span className="small muted" style={{ fontFamily: 'var(--font)', marginLeft: 6 }}>hours</span></div>
              </div>
            ))}
          </div>
        )}
      </section>
      <section className="panel flush">
        <div className="table-wrap">
          <table>
            <thead><tr><th>Trainer</th><th>Clock in</th><th>Clock out</th><th className="right">Hours</th><th /></tr></thead>
            <tbody>
              {r.shifts.map((s) => (
                <tr key={s.id}>
                  <td>{s.full_name}</td>
                  <td className="nowrap">{dateTime(s.clock_in)}</td>
                  <td className="nowrap">{s.clock_out ? dateTime(s.clock_out) : s.looks_forgotten ? <span className="badge warn">Forgot to clock out?</span> : <span className="badge live"><span className="pulse-dot" />On shift</span>}</td>
                  <td className="right num">{Number(s.hours).toFixed(1)}</td>
                  <td className="right">{!s.clock_out && <button className="quiet small" onClick={() => { setClosing(s); setWhen(''); }}>Close shift</button>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      {closing && (
        <Modal title={`Close ${closing.full_name}'s shift`} subtitle={`Clocked in ${dateTime(closing.clock_in)}`} narrow onClose={() => setClosing(null)}>
          <div className="stack">
            <label className="field">They left at<input type="datetime-local" value={when} onChange={(e) => setWhen(e.target.value)} /></label>
            <div className="form-actions"><button className="ghost" onClick={() => setClosing(null)}>Cancel</button><button disabled={!when} onClick={close}>Close shift</button></div>
          </div>
        </Modal>
      )}
    </>
  );
}
