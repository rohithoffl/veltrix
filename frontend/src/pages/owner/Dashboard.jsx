import { useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Bar, BarChart, CartesianGrid, Cell, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts';
import { Crosshair, LIFT } from '../../components/ChartBits';
import { DrillModal } from '../../components/DrillModal';
import { ErrorNote, PageHead, PageSkeleton } from '../../components/ui';
import { useAuth, useFeature } from '../../lib/auth';
import { ProLockModal } from '../../components/ProLock';
import { METHOD_LABEL, date, paise, paiseCompact, plural } from '../../lib/format';
import { useApi } from '../../lib/useApi';
import { useTheme } from '../../lib/theme';

const MONTHS = { '01': 'January', '02': 'February', '03': 'March', '04': 'April', '05': 'May', '06': 'June', '07': 'July', '08': 'August', '09': 'September', '10': 'October', '11': 'November', '12': 'December' };
const monthName = (key) => `${MONTHS[key.slice(5, 7)]} ${key.slice(0, 4)}`;



function Tip({ active, payload, label, rows, lead, hint = 'Click for details' }) {
  if (!active || !payload?.length) return null;
  const p = payload[0].payload;
  const list = rows(p);
  const head = lead ? list.find(([k]) => k === lead) : null;
  return (
    <div className="chart-tip">
      <strong>{p.tipLabel || label}</strong>
      {head && (
        <div className="chart-tip-lead">
          <span className="dots">{head[1]}</span>
          <span className="muted">{head[0]}</span>
        </div>
      )}
      {list.filter((r) => r !== head).map(([k, v, color]) => (
        <div key={k} className="row-between" style={{ gap: 18 }}>
          <span className="muted">{color && <i style={{ display: 'inline-block', width: 8, height: 8, borderRadius: 2, background: color, marginRight: 6 }} />}{k}</span>
          <span className="num">{v}</span>
        </div>
      ))}
      <div className="hint">{hint}</div>
    </div>
  );
}

/** Recharts chart-level click: returns the series item under the pointer. */
const pick = (series, onPick) => (state) => {
  const i = Number(state?.activeIndex ?? state?.activeTooltipIndex);
  if (Number.isFinite(i) && series[i]) onPick(series[i]);
};

function pctChange(now, before) {
  if (!before) return null;
  return Math.round(((now - before) / before) * 100);
}

export default function Dashboard() {
  const { chart } = useTheme();
  const C = { orchid: chart.a, plum: chart.c, gold: chart.b, ember: chart.b, grid: chart.grid, axis: chart.axis };
  const axisProps = { stroke: C.axis, tick: { fill: C.axis, fontSize: 12 }, tickLine: false, axisLine: false };
  const { me } = useAuth();
  const { data, error, reload } = useApi('/dashboard/overview', { poll: 120000 });
  const [drill, setDrill] = useState(null);
  const [upsell, setUpsell] = useState(false);
  const pro = useFeature('analytics');
  // Drill-downs are a Pro feature; on Free a click explains what Pro adds instead.
  const openDrill = (d) => (pro ? setDrill(d) : setUpsell(true));

  if (!data) return error ? <ErrorNote error={error} onRetry={reload} /> : <PageSkeleton />;
  const k = data.kpi;
  const money = data.money;
  const change = money ? pctChange(k.revenue_month_paise, k.revenue_last_month_same_period_paise) : null;
  const thisMonth = data.growth[data.growth.length - 1].key;
  const hour = new Date().getHours();
  const greeting = hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening';
  const streakDue = { kind: 'streak_due', title: 'Must train today', subtitle: 'They have used their rest days. A workout today keeps their streak alive.' };
  const attention = [
    k.expiring_7d > 0 && { text: `${plural(k.expiring_7d, 'membership')} end this week`, action: () => openDrill({ kind: 'expiring', title: 'Memberships ending this week', subtitle: 'Send a reminder from Members, Renewal reminders.' }) },
    k.lapsed_30d > 0 && { text: `${plural(k.lapsed_30d, 'member')} lapsed in the last 30 days`, action: () => openDrill({ kind: 'lapsed', title: 'Lapsed in the last 30 days', subtitle: 'Members whose membership ended and who have not renewed.' }) },
    k.streaks_due_today > 0 && { text: `${plural(k.streaks_due_today, 'member')} must train today to keep a streak`, action: () => openDrill(streakDue) },
    k.rewards_due > 0 && { text: `${plural(k.rewards_due, 'reward')} to hand out`, action: () => openDrill({ kind: 'rewards_due', title: 'Rewards to hand out', subtitle: 'Open a member to give their reward. Store items come off the stock.' }) },
    k.plans_to_review > 0 && { text: `${plural(k.plans_to_review, 'plan')} waiting for a coach`, to: '/coaching' },
    k.unread_messages > 0 && { text: `${plural(k.unread_messages, 'unread message')} from members`, to: '/coaching' },
    k.checkins_unanswered > 0 && { text: `${plural(k.checkins_unanswered, 'weekly check-in')} without a reply`, to: '/coaching' },
  ].filter(Boolean);

  const revenue = data.revenue.map((r) => ({ ...r, tipLabel: monthName(r.key) }));
  const checkins = data.checkins.map((r) => ({ ...r, tipLabel: date(r.key, { weekday: 'short', day: 'numeric', month: 'short' }) }));
  const growth = data.growth.map((r) => ({ ...r, tipLabel: monthName(r.key) }));
  const mix = data.plan_mix;
  const activityMix = data.activity_mix || [];
  const methodTotal = data.payment_methods.reduce((s, m) => s + (money ? m.total : m.count), 0);
  const lockProps = (span) => ({ className: `panel ${span}${pro ? '' : ' is-locked'}`, onClick: pro ? undefined : () => setUpsell(true) });

  const revenuePanel = (
    <section className="panel chart-panel span-8" key="revenue">
      <div className="panel-head">
        <div>
          <h3>Revenue</h3>
          <p>Last 12 months. Click a month to see its payments.</p>
        </div>
        <div className="legend">
          <span><i style={{ background: C.orchid }} />Memberships</span>
          <span><i style={{ background: C.plum }} />Personal training</span>
          <span><i style={{ background: C.ember }} />Classes and activities</span>
          <span><i style={{ background: C.gold }} />Store</span>
        </div>
      </div>
      <div className="chart-box tall">
        <ResponsiveContainer>
          <BarChart data={revenue} margin={{ top: 8, right: 4, left: -8, bottom: 0 }}
            onClick={pick(revenue, (r) => openDrill({ kind: 'revenue', key: r.key, title: `Payments in ${monthName(r.key)}`, subtitle: `${paise(r.total)} received.` }))}>
            <CartesianGrid vertical={false} stroke={C.grid} />
            <XAxis dataKey="label" {...axisProps} />
            <YAxis {...axisProps} tickFormatter={(v) => paiseCompact(v)} width={56} />
            <Tooltip cursor={<Crosshair />} content={<Tip lead="Total" rows={(p) => [
              ['Total', paise(p.total)], ['Memberships', paise(p.membership), C.orchid], ['Personal training', paise(p.pt), C.plum], ['Classes and activities', paise(p.activity), C.ember], ['Store', paise(p.store), C.gold],
            ]} />} />
            <Bar dataKey="membership" stackId="r" fill={C.orchid} activeBar={LIFT} />
            <Bar dataKey="pt" stackId="r" fill={C.plum} activeBar={LIFT} />
            <Bar dataKey="activity" stackId="r" fill={C.ember} activeBar={LIFT} />
            <Bar dataKey="store" stackId="r" fill={C.gold} radius={[6, 6, 0, 0]} activeBar={LIFT} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </section>
  );

  const attentionPanel = (
    <section className="panel span-4 stack" key="attention">
      <div>
        <h3>Needs your attention</h3>
        <p className="small muted" style={{ marginTop: 4 }}>{attention.length ? 'Clear these to keep members coming back.' : 'Nothing waiting. Good day to walk the floor.'}</p>
      </div>
      <div className="list">
        {attention.map((a) => (
          <div className="list-row" key={a.text}>
            <span className="grow">{a.text}</span>
            {a.to ? <Link className="btn secondary small" to={a.to}>Open</Link> : <button className="secondary small" onClick={a.action}>View</button>}
          </div>
        ))}
      </div>
      <Link className="btn secondary" to="/members?tab=renewals" style={{ marginTop: 'auto' }}>Send renewal reminders</Link>
    </section>
  );

  const checkinsPanel = (
    <section className="panel chart-panel span-8" key="checkins">
      <div className="panel-head">
        <div>
          <h3>Check-ins</h3>
          <p>Last 30 days. Each bar is one day's visits. Click a day to see who came.</p>
        </div>
        <div className="legend">
          <span><i style={{ background: C.orchid }} />Counted for streaks</span>
          <span><i style={{ background: C.plum }} />Other visits</span>
        </div>
      </div>
      <div className={`chart-box${money ? '' : ' tall'}`}>
        <ResponsiveContainer>
          <BarChart data={checkins} margin={{ top: 8, right: 4, left: -18, bottom: 0 }} barCategoryGap={3}
            onClick={pick(checkins, (r) => openDrill({ kind: 'checkins', key: r.key, title: `Check-ins on ${date(r.key, { weekday: 'long', day: 'numeric', month: 'short' })}`, subtitle: `${r.visits} visits, ${r.qualified} counted towards streaks.` }))}>
            <CartesianGrid vertical={false} stroke={C.grid} />
            <XAxis dataKey="label" {...axisProps} interval={4} />
            <YAxis {...axisProps} allowDecimals={false} width={50} />
            <Tooltip cursor={<Crosshair />} content={<Tip lead="Visits" rows={(p) => [['Visits', p.visits], ['Counted for streaks', p.qualified, C.orchid], ['Other visits', p.visits - p.qualified, C.plum]]} />} />
            <Bar dataKey="qualified" stackId="c" fill={C.orchid} activeBar={LIFT} />
            <Bar dataKey={(r) => r.visits - r.qualified} name="other" stackId="c" fill={C.plum} radius={[4, 4, 0, 0]} activeBar={LIFT} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </section>
  );

  const hoursPanel = (
    <section {...lockProps('chart-panel span-4')} key="hours">
      <div className="panel-head">
        <div>
          <h3>Busiest hours</h3>
          <p>Arrivals in the last 30 days.</p>
        </div>
      </div>
      <div className="chart-box">
        <ResponsiveContainer>
          <BarChart data={data.peak_hours} margin={{ top: 8, right: 4, left: -12, bottom: 0 }} barCategoryGap={2}
            onClick={pick(data.peak_hours, (r) => openDrill({ kind: 'hour', key: r.key, title: `Arrivals around ${r.label}m`, subtitle: 'Last 30 days, newest first.' }))}>
            <XAxis dataKey="label" {...axisProps} interval={2} />
            <YAxis {...axisProps} allowDecimals={false} width={50} />
            <Tooltip cursor={<Crosshair />} content={<Tip lead="Arrivals" rows={(p) => [['Arrivals', p.visits]]} />} />
            <Bar dataKey="visits" radius={[4, 4, 0, 0]} activeBar={LIFT}>
              {data.peak_hours.map((h) => {
                const max = Math.max(...data.peak_hours.map((x) => x.visits));
                return <Cell key={h.key} fill={h.visits === max && max > 0 ? C.ember : C.orchid} fillOpacity={0.35 + 0.65 * (max ? h.visits / max : 0)} />;
              })}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </section>
  );

  const membersPanel = (span) => (
    <section {...lockProps(`chart-panel ${span}`)} key="members">
      <div className="panel-head">
        <div>
          <h3>Members</h3>
          <p>New sign-ups each month, and members active at month end.</p>
        </div>
        <div className="legend">
          <span><i style={{ background: C.plum }} />Joined</span>
          <span><i style={{ background: C.orchid, height: 3, borderRadius: 2 }} />Active</span>
        </div>
      </div>
      <div className="chart-box">
        <ResponsiveContainer>
          <ComposedChart data={growth} margin={{ top: 8, right: 4, left: -18, bottom: 0 }}
            onClick={pick(growth, (r) => openDrill({ kind: 'joined', key: r.key, title: `Joined in ${monthName(r.key)}`, subtitle: `${r.joined} new, ${r.active} active at month end.` }))}>
            <CartesianGrid vertical={false} stroke={C.grid} />
            <XAxis dataKey="label" {...axisProps} />
            <YAxis {...axisProps} allowDecimals={false} width={50} />
            <Tooltip cursor={<Crosshair />} content={<Tip lead="Active" rows={(p) => [['Active', p.active, C.orchid], ['Joined', p.joined, C.plum]]} />} />
            <Bar dataKey="joined" fill={C.plum} radius={[4, 4, 0, 0]} activeBar={LIFT} />
            <Line dataKey="active" stroke={C.orchid} strokeWidth={2.5} dot={{ r: 3, fill: C.orchid }} activeDot={{ r: 6, stroke: C.orchid, strokeOpacity: 0.28, strokeWidth: 8, fill: C.orchid }} />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </section>
  );

  const plansPanel = (span) => (
    <section {...lockProps(`${span} stack`)} key="plans">
      <div className="panel-head" style={{ marginBottom: 0 }}>
        <div>
          <h3>Plans members are on</h3>
          <p>Active memberships by plan. Click one to see who.</p>
        </div>
      </div>
      <div className="stack-sm">
        {mix.length === 0 && <p className="muted">No active memberships yet.</p>}
        {mix.map((m) => {
          const max = Math.max(...mix.map((x) => x.members));
          return (
            <button key={m.key} className="quiet" style={{ display: 'block', textAlign: 'left', padding: '8px 10px', height: 'auto', borderRadius: 12, color: 'var(--text)' }}
              onClick={() => openDrill({ kind: 'plan', key: m.key, title: `On the ${m.key} plan`, subtitle: `${m.members} active members.` })}>
              <span className="row-between"><span>{m.key}</span><span className="num muted">{m.members}</span></span>
              <span className="meter flat" style={{ marginTop: 6, display: 'block' }}><span style={{ width: `${(m.members / max) * 100}%` }} /></span>
            </button>
          );
        })}
        {activityMix.length > 0 && (
          <>
            <h4 style={{ margin: '14px 10px 2px', fontSize: 13, color: 'var(--text-2)' }}>Classes and activities</h4>
            {activityMix.map((a) => (
              <div key={a.key} style={{ padding: '6px 10px' }}>
                <span className="row-between"><span>{a.key}</span><span className="num muted">{a.members} members</span></span>
              </div>
            ))}
          </>
        )}
      </div>
    </section>
  );

  const paidPanel = (span) => (
    <section {...lockProps(`${span} stack`)} key="paid">
      <div className="panel-head" style={{ marginBottom: 0 }}>
        <div>
          <h3>How members paid</h3>
          <p>{money ? 'This month, by method.' : 'Payments this month, by method.'}</p>
        </div>
      </div>
      <div className="stack-sm">
        {data.payment_methods.length === 0 && <p className="muted">No payments yet this month.</p>}
        {data.payment_methods.map((m) => {
          const v = money ? m.total : m.count;
          return (
            <button key={m.key} className="quiet" style={{ justifyContent: 'space-between', width: '100%', color: 'var(--text)' }}
              onClick={() => openDrill({ kind: 'method', key: m.key, title: `${METHOD_LABEL[m.key] || m.key} payments this month`, subtitle: money ? paise(m.total) : plural(m.count, 'payment') })}>
              <span>{METHOD_LABEL[m.key] || m.key}</span>
              <span className="num"><span className="muted">{Math.round((v / methodTotal) * 100)}%</span>&nbsp;&nbsp;{money ? paise(m.total) : m.count}</span>
            </button>
          );
        })}
      </div>
    </section>
  );

  const panels = money
    ? [revenuePanel, attentionPanel, checkinsPanel, hoursPanel, membersPanel('span-6'), plansPanel('span-3'), paidPanel('span-3')]
    : [checkinsPanel, attentionPanel, membersPanel('span-8'), hoursPanel, plansPanel('span-6'), paidPanel('span-6')];

  return (
    <>
      <PageHead title={`${greeting}, ${me.full_name.split(' ')[0]}`} sub={`${me.gym.name} on ${date(data.today, { weekday: 'long', day: 'numeric', month: 'long' })}`}>
        {money ? (
          <>
            <Link className="btn secondary" to="/members?add=1">Add member</Link>
            <Link className="btn" to="/billing?record=1">Record payment</Link>
          </>
        ) : (
          <>
            <Link className="btn secondary" to="/floor?tab=streaks">Streaks</Link>
            <Link className="btn" to="/members?add=1">Onboard a client</Link>
          </>
        )}
      </PageHead>

      <section className="kpi-strip" aria-label="Today at a glance">
        <button className="kpi" data-tone="healthy" title="Everyone whose membership covers today, including those ending in the next 7 days"
          onClick={() => openDrill({ kind: 'active', key: thisMonth, title: 'Active members', subtitle: 'Everyone with a membership covering today.' })}>
          <span className="label">Active members</span>
          <span className="value">{k.active_members}</span>
          <span className="sub">
            {k.new_this_month} joined this month
            {k.expiring_7d > 0 && <><br />Includes {k.expiring_7d} ending soon</>}
          </span>
        </button>
        <button className="kpi" data-tone={k.expiring_7d ? 'warn' : 'healthy'} onClick={() => openDrill({ kind: 'expiring', title: 'Memberships ending this week', subtitle: 'Ending in the next 7 days, soonest first.' })}>
          <span className="label">Ending this week</span>
          <span className={`value ${k.expiring_7d ? 'ember' : ''}`}>{k.expiring_7d}</span>
          <span className="sub">{k.lapsed_30d} lapsed in 30 days</span>
        </button>
        {money ? (
          <button className="kpi" data-tone={change !== null && change < 0 ? 'bad' : 'healthy'} onClick={() => openDrill({ kind: 'revenue', key: thisMonth, title: `Payments in ${monthName(thisMonth)}`, subtitle: 'Every payment received this month.' })}>
            <span className="label">Revenue this month</span>
            <span className="value">{paiseCompact(k.revenue_month_paise)}</span>
            <span className="sub">
              {change === null ? 'No payments last month to compare' : (
                <><span className={change >= 0 ? 'good' : 'bad'}>{change >= 0 ? '+' : ''}{change}%</span> vs same days last month</>
              )}
            </span>
          </button>
        ) : (
          <button className="kpi" data-tone={k.streaks_due_today ? 'warn' : 'healthy'} onClick={() => openDrill(streakDue)}>
            <span className="label">Streaks going</span>
            <span className="value">{k.streaks_alive}</span>
            <span className="sub">{k.streaks_due_today ? <span className="bad">{k.streaks_due_today} must train today</span> : 'No streak at risk today'}</span>
          </button>
        )}
        <button className="kpi" data-tone={k.inside_now ? 'live' : 'neutral'} onClick={() => openDrill({ kind: 'inside', title: 'Inside the gym now', subtitle: 'Checked in today and not yet left.' })}>
          <span className="label row" style={{ gap: 8 }}>{k.inside_now > 0 && <span className="pulse-dot" />}Inside now</span>
          <span className={`value ${k.inside_now ? 'ember' : ''}`}>{k.inside_now}</span>
          <span className="sub">{k.checkins_today} check-ins today, {plural(k.trainers_on_shift, 'trainer')} on shift</span>
        </button>
      </section>

      <div className="dash-grid">{panels}</div>

      {drill && <DrillModal drill={drill} onClose={() => setDrill(null)} />}
      {upsell && <ProLockModal onClose={() => setUpsell(false)} />}
    </>
  );
}
