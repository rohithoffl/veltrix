import { useCallback, useEffect, useState } from 'react';
import { api } from '../api';
import { getPosition } from '../geo';

const HEARTBEAT_MS = 60000;

export default function Attendance({ token }) {
  const [status, setStatus] = useState(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const [workout, setWorkout] = useState({ kind: 'strength', minutes: 45 });

  const refresh = useCallback(() => {
    api('/attendance/me', { token }).then(setStatus).catch((e) => setError(e.message));
  }, [token]);

  useEffect(() => {
    refresh();
    const t = setInterval(refresh, HEARTBEAT_MS);
    return () => clearInterval(t);
  }, [refresh]);

  const inside = Boolean(status?.checked_in);

  // While checked in, tell the server the app is open about once a minute.
  // Browsers pause timers in background tabs, so the check skips hidden tabs.
  useEffect(() => {
    if (!inside) return undefined;
    const beat = async () => {
      if (document.visibilityState !== 'visible') return;
      try {
        const pos = await getPosition();
        const res = await api('/attendance/ping', { method: 'POST', token, body: { ...pos, seconds: 60 } });
        setStatus(res);
      } catch (e) {
        setError(e.message);
      }
    };
    const t = setInterval(beat, HEARTBEAT_MS);
    return () => clearInterval(t);
  }, [inside, token]);

  async function checkIn() {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const pos = await getPosition();
      const res = await api('/attendance/checkin', { method: 'POST', token, body: pos });
      setStatus(res);
      setNotice('Checked in. Keep this page open while you train.');
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function logWorkout(e) {
    e.preventDefault();
    setError('');
    try {
      const res = await api('/attendance/workouts', {
        method: 'POST',
        token,
        body: { kind: workout.kind, minutes: Number(workout.minutes) },
      });
      setStatus(res);
      setNotice('Workout logged.');
    } catch (err) {
      setError(err.message);
    }
  }

  if (!status) return <p>{error || 'Loading…'}</p>;

  const req = status.requirements;
  const cardioOrWorkouts = Math.max(
    status.workouts_today / req.workouts,
    status.cardio_minutes_today / req.cardio_minutes,
  );

  return (
    <section>
      <div className="card">
        <h2>Today at the gym</h2>
        {!inside ? (
          <>
            <p className="muted">Check in when you arrive. Your location must be inside the gym area.</p>
            <button className="success" onClick={checkIn} disabled={busy}>
              {busy ? 'Checking location…' : 'Check in at the gym'}
            </button>
          </>
        ) : (
          <p><strong style={{ color: '#059669' }}>You are checked in.</strong></p>
        )}
        {error && <p className="error">{error}</p>}
        {notice && <p className="notice">{notice}</p>}
      </div>

      <div className="card">
        <h2>Streak</h2>
        <div className="row" style={{ gap: 40 }}>
          <div className="stat"><strong>🔥 {status.current_streak}</strong><span className="muted">current</span></div>
          <div className="stat"><strong>{status.longest_streak}</strong><span className="muted">best</span></div>
        </div>
        <p className="muted" style={{ marginTop: 16 }}>
          Today counts when you: are inside the gym for at least {req.app_minutes} minutes of app time, and either
          log {req.workouts} workouts or {req.cardio_minutes} minutes of cardio/HIIT.
        </p>

        <Progress label={`App time: ${status.app_minutes} / ${req.app_minutes} min`} value={status.app_minutes / req.app_minutes} />
        <Progress
          label={`Workouts: ${status.workouts_today} / ${req.workouts}  ·  Cardio/HIIT: ${status.cardio_minutes_today} / ${req.cardio_minutes} min`}
          value={cardioOrWorkouts}
        />
        {status.qualified_today && <p className="notice">Today's streak is counted ✓</p>}
      </div>

      {inside && (
        <div className="card">
          <h2>Log a workout</h2>
          <form onSubmit={logWorkout} className="row">
            <select value={workout.kind} onChange={(e) => setWorkout({ ...workout, kind: e.target.value })}>
              <option value="strength">Strength</option>
              <option value="cardio">Cardio</option>
              <option value="hiit">HIIT</option>
              <option value="other">Other</option>
            </select>
            <input
              type="number"
              min="1"
              max="300"
              value={workout.minutes}
              onChange={(e) => setWorkout({ ...workout, minutes: e.target.value })}
              style={{ width: 110 }}
            />
            <span className="muted">minutes</span>
            <button>Log</button>
          </form>
        </div>
      )}
    </section>
  );
}

function Progress({ label, value }) {
  const pct = Math.min(100, Math.round(value * 100));
  return (
    <div style={{ margin: '12px 0' }}>
      <div className="muted" style={{ marginBottom: 6 }}>{label}</div>
      <div className="progress"><div style={{ width: `${pct}%` }} /></div>
    </div>
  );
}
