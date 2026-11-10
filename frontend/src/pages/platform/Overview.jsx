import { Link } from 'react-router-dom';
import { Empty, ErrorNote, PageHead, PageSkeleton } from '../../components/ui';
import { ago, date, rupees } from '../../lib/format';
import { useApi } from '../../lib/useApi';

function Tile({ label, value, sub, tone }) {
  return (
    <div className={`panel stack-sm tile${tone ? ` ${tone}` : ''}`}>
      <span className="small muted">{label}</span>
      <strong className="num" style={{ fontSize: 34, letterSpacing: '-0.03em' }}>{value}</strong>
      {sub && <span className="tiny muted">{sub}</span>}
    </div>
  );
}

function GymList({ title, hint, rows, empty, right }) {
  return (
    <section className="panel flush">
      <div className="panel-pad"><h3>{title}</h3>{hint && <p className="small muted" style={{ marginTop: 4 }}>{hint}</p>}</div>
      {rows.length === 0 ? <p className="panel-pad muted">{empty}</p> : (
        <div className="list">
          {rows.map((g) => (
            <Link key={g.id} to={`/gyms/${g.id}`} className="list-row" style={{ color: 'inherit', textDecoration: 'none' }}>
              <span className="grow"><strong>{g.name}</strong><span className="tiny muted" style={{ display: 'block' }}>{g.code}</span></span>
              <span className="small muted nowrap">{right(g)}</span>
            </Link>
          ))}
        </div>
      )}
    </section>
  );
}

export default function Overview() {
  const o = useApi('/platform/overview', { poll: 120000 });
  if (!o.data) return o.error ? <ErrorNote error={o.error} onRetry={o.reload} /> : <PageSkeleton />;
  const d = o.data;
  const up = d.uptime;
  return (
    <>
      <PageHead title="Overview" sub={`${d.total_gyms} gyms on Veltrix. Figures as of ${date(d.today)}.`}>
        <Link className="btn secondary" to="/gyms">All gyms</Link>
      </PageHead>

      <div className="kpi-strip">
        <Tile label="Paying gyms" value={d.paying} sub={`${d.counts.subscribed} subscribed`} />
        <Tile label="On trial" value={d.counts.trial} sub={`${d.trials_ending_soon.length} ending within 7 days`} />
        <Tile label="Really using it" value={`${d.using_7d} of ${d.live_gyms}`} sub="Signed in, checked in or paid in the last 7 days" />
        <Tile label="Monthly recurring" value={rupees(d.mrr_inr)} sub={`${rupees(d.collected_inr.month)} collected this month`} />
      </div>

      <div className="grid-2" style={{ alignItems: 'start' }}>
        <GymList title="Trials" hint="Soonest to end first. Open one to confirm the subscription or extend the trial."
          rows={d.trials} empty="No gyms on trial."
          right={(g) => (g.trial_days_left === null ? 'no end date' : g.trial_days_left < 0 ? `ended ${-g.trial_days_left}d ago` : `${g.trial_days_left} days left`)} />
        <GymList title="Payment overdue" rows={d.overdue} empty="Nobody is overdue."
          right={(g) => `paid until ${date(g.paid_until)}`} />
        <GymList title="Not using it" hint="Live gyms with no sign-ins, check-ins or payments for 7 days. Worth a call."
          rows={d.dormant} empty="Every live gym is active." right={(g) => (g.last_activity ? `last seen ${ago(g.last_activity)}` : 'never used')} />
        <section className="panel stack">
          <h3>Platform uptime, last 30 days</h3>
          {up.checks === 0 ? (
            <Empty title="No checks recorded yet">The keep-alive workflow records one every 10 minutes once it is running.</Empty>
          ) : (
            <>
              <p><strong className="num" style={{ fontSize: 30 }}>{up.uptime_pct}%</strong> <span className="muted">up, from {up.checks} checks{up.avg_ms ? `, ${up.avg_ms} ms on average` : ''}.</span></p>
              {up.outages.length > 0 && (
                <ul className="small muted" style={{ margin: 0, paddingLeft: 18 }}>
                  {up.outages.slice(-5).map((x) => <li key={x.at}>{date(x.at)}: {x.kind === 'gap' ? `no check for ${x.minutes} minutes` : 'a check failed'}</li>)}
                </ul>
              )}
            </>
          )}
          <Link to="/monitoring" className="small">Open monitoring</Link>
        </section>
      </div>
    </>
  );
}
