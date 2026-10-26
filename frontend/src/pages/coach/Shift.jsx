import { useState } from 'react';
import { ErrorNote, PageHead, PageSkeleton, useToast } from '../../components/ui';
import { api } from '../../lib/api';
import { time } from '../../lib/format';
import { getPosition } from '../../lib/geo';
import { useApi } from '../../lib/useApi';

export default function Shift() {
  const s = useApi('/shifts/me', { poll: 60000 });
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  if (!s.data) return s.error ? <ErrorNote error={s.error} onRetry={s.reload} /> : <PageSkeleton />;
  const on = s.data.shift;
  const mins = on ? Math.floor((Date.now() - new Date(on.clock_in).getTime()) / 60000) : 0;

  async function clockIn() {
    setBusy(true);
    try {
      await api.post('/shifts/clock-in', await getPosition());
      toast('Clocked in. Have a good shift.');
      s.reload();
    } catch (e) {
      toast(e.message, 'error');
    } finally {
      setBusy(false);
    }
  }
  async function clockOut() {
    setBusy(true);
    try {
      await api.post('/shifts/clock-out');
      toast('Clocked out');
      s.reload();
    } catch (e) {
      toast(e.message, 'error');
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHead title="My shift" sub="Clock in when you arrive. Your phone's location must be inside the gym." />
      <section className="panel raised stack-lg" style={{ maxWidth: 560 }}>
        {on ? (
          <>
            <span className="badge live" style={{ alignSelf: 'flex-start' }}><span className="pulse-dot" />On shift since {time(on.clock_in)}</span>
            <div className="dots" style={{ fontSize: 64 }}>{Math.floor(mins / 60)}:{String(mins % 60).padStart(2, '0')}</div>
            <button className="danger" onClick={clockOut} disabled={busy} style={{ alignSelf: 'flex-start' }}>Clock out</button>
          </>
        ) : (
          <>
            <p className="muted">You're not clocked in.</p>
            <button className="live" onClick={clockIn} disabled={busy} style={{ alignSelf: 'flex-start' }}>{busy ? 'Checking your location…' : 'Clock in'}</button>
          </>
        )}
        <p className="small muted">{s.data.hours_7d} hours in the last 7 days.</p>
      </section>
    </>
  );
}
