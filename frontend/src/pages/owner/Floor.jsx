import { useState } from 'react';
import { ErrorNote, Modal, PageHead, Person, Skeleton, Tabs, useToast } from '../../components/ui';
import { api } from '../../lib/api';
import { date, dateTime, time } from '../../lib/format';
import { useApi } from '../../lib/useApi';

export default function Floor() {
  const [tab, setTab] = useState('today');
  return (
    <>
      <PageHead title="Floor" sub="Who's training today, and when your trainers worked." />
      <Tabs tabs={[{ key: 'today', label: 'Check-ins' }, { key: 'shifts', label: 'Trainer shifts' }]} value={tab} onChange={setTab} />
      {tab === 'today' ? <CheckIns /> : <Shifts />}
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
