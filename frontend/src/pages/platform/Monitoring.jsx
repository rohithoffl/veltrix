import { Link } from 'react-router-dom';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { Empty, ErrorNote, PageHead, PageSkeleton } from '../../components/ui';
import { dateTime, shortDate } from '../../lib/format';
import { useApi } from '../../lib/useApi';

const KIND = {
  login_locked: 'Sign-in locked after repeated failures',
  platform_login_failed: 'Veltrix team sign-in failed',
  platform_2fa_failed: 'Veltrix team 2FA code wrong',
  support_access: 'Support opened a gym as its owner',
};

export default function Monitoring() {
  const m = useApi('/platform/monitoring?days=14', { poll: 120000 });
  if (!m.data) return m.error ? <ErrorNote error={m.error} onRetry={m.reload} /> : <PageSkeleton />;
  const d = m.data;
  const daily = d.daily.map((x) => ({ ...x, label: shortDate(x.day) }));
  return (
    <>
      <PageHead title="Monitoring" sub="How the app is doing for every gym: uptime, errors, slow requests and security events." />

      <section className="panel stack">
        <h3>Requests and errors, last 14 days</h3>
        {daily.length === 0 ? <Empty title="No traffic recorded yet">Counts appear about a minute after a gym uses the app.</Empty> : (
          <div className="chart-box">
            <ResponsiveContainer>
              <BarChart data={daily} margin={{ top: 8, right: 4, left: -8, bottom: 0 }}>
                <CartesianGrid vertical={false} strokeOpacity={0.2} />
                <XAxis dataKey="label" tickLine={false} axisLine={false} fontSize={12} />
                <YAxis tickLine={false} axisLine={false} fontSize={12} width={48} />
                <Tooltip />
                <Bar dataKey="requests" name="Requests" fill="var(--a)" radius={[6, 6, 0, 0]} />
                <Bar dataKey="errors" name="Errors" fill="var(--bad)" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </section>

      <section className="panel flush">
        <div className="panel-pad"><h3>By gym</h3></div>
        <div className="table-wrap">
          <table>
            <thead><tr><th>Gym</th><th className="right">Requests</th><th className="right">Errors</th><th className="right">Slow</th><th className="right">Average</th><th className="right">Slowest</th></tr></thead>
            <tbody>
              {d.per_gym.length === 0 && <tr><td colSpan={6} className="muted">Nothing yet.</td></tr>}
              {d.per_gym.map((g) => (
                <tr key={g.id}>
                  <td><Link to={`/gyms/${g.id}`}>{g.name}</Link><span className="tiny faint" style={{ display: 'block' }}>{g.code}</span></td>
                  <td className="right num">{g.requests}</td>
                  <td className="right num">{g.errors > 0 ? <span className="bad">{g.errors}</span> : 0}</td>
                  <td className="right num">{g.slow}</td>
                  <td className="right num nowrap">{g.avg_ms ? `${g.avg_ms} ms` : '—'}</td>
                  <td className="right num nowrap">{g.max_ms ? `${g.max_ms} ms` : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <div className="grid-2" style={{ alignItems: 'start' }}>
        <section className="panel stack">
          <h3>Security events, last 7 days</h3>
          {d.security_event_counts_7d.length === 0 ? <p className="muted">Nothing unusual.</p> : (
            <ul style={{ margin: 0, paddingLeft: 18 }}>
              {d.security_event_counts_7d.map((k) => <li key={k.kind}>{KIND[k.kind] || k.kind}: <strong>{k.count}</strong></li>)}
            </ul>
          )}
          <div className="list">
            {d.security_events.slice(0, 12).map((e, i) => (
              <div key={i} className="list-row">
                <span className="grow small">{KIND[e.kind] || e.kind}{e.gym_code ? ` (${e.gym_code})` : ''}<span className="tiny muted" style={{ display: 'block' }}>{e.detail}</span></span>
                <span className="tiny muted nowrap">{dateTime(e.created_at)}</span>
              </div>
            ))}
          </div>
        </section>
        <section className="panel stack">
          <h3>Support access</h3>
          <p className="small muted">Every time someone from Veltrix opened a gym as its owner, with the reason they gave.</p>
          {d.support_access.length === 0 ? <p className="muted">None yet.</p> : (
            <div className="list">
              {d.support_access.map((s, i) => (
                <div key={i} className="list-row">
                  <span className="grow small"><strong>{s.gym_code}</strong>, {s.admin_email}<span className="tiny muted" style={{ display: 'block' }}>{s.reason}</span></span>
                  <span className="tiny muted nowrap">{dateTime(s.created_at)}</span>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </>
  );
}
