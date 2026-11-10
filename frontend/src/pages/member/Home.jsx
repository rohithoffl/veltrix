import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { BadgeGrid, LevelCard, RewardProgress } from '../../components/Achievements';
import { Challenges } from '../../components/Leaderboard';
import { Icon } from '../../components/Icon';
import { SimpleHome } from '../../components/SimpleHome';
import { ErrorNote, Meter, PageSkeleton, Segmented, useToast } from '../../components/ui';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { date, time } from '../../lib/format';
import { getPosition } from '../../lib/geo';
import { useApi } from '../../lib/useApi';
import { useFeature } from '../../lib/auth';

const HEARTBEAT = 60000;
const DAYS = ['M', 'T', 'W', 'T', 'F', 'S', 'S'];

export default function Home() {
  const { me } = useAuth();
  const toast = useToast();
  const att = useApi('/attendance/me');
  const bill = useApi('/billing/me');
  const coaching = useFeature('coaching');
  const sum = useApi(coaching ? '/coaching/summary' : null);
  const ach = useApi('/me/achievements');
  const [busy, setBusy] = useState(false);
  const [w, setW] = useState({ kind: 'strength', minutes: 20 });
  const s = att.data;
  const inside = Boolean(s?.checked_in);
  const setAtt = att.setData;

  const beat = useCallback(async () => {
    if (document.visibilityState !== 'visible') return;
    try {
      const pos = await getPosition();
      setAtt(await api.post('/attendance/ping', pos));
    } catch {
      /* a missed heartbeat only means that minute isn't counted */
    }
  }, [setAtt]);

  useEffect(() => {
    if (!inside) return undefined;
    const t = setInterval(beat, HEARTBEAT);
    return () => clearInterval(t);
  }, [inside, beat]);

  if (!s) return att.error ? <ErrorNote error={att.error} onRetry={att.reload} /> : <PageSkeleton />;
  const req = s.requirements;
  const work = Math.max(s.workouts_today / req.workouts, s.cardio_minutes_today / req.cardio_minutes);
  const mem = bill.data?.status.membership;

  async function checkIn() {
    setBusy(true);
    try {
      att.setData(await api.post('/attendance/checkin', await getPosition()));
      toast('Checked in. Keep Veltrix open while you train so your time counts.');
    } catch (e) {
      toast(e.message, 'error');
    } finally {
      setBusy(false);
    }
  }
  async function logWorkout(e) {
    e.preventDefault();
    try {
      att.setData(await api.post('/attendance/workouts', { kind: w.kind, minutes: Number(w.minutes) }));
      toast('Workout logged');
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  if (me.simple_ui) {
    return (
      <SimpleHome name={me.full_name.split(' ')[0]} gym={me.gym.name} s={s} mem={mem} inside={inside} busy={busy}
        onCheckIn={checkIn} plan={!coaching || sum.data?.has_plan !== false} />
    );
  }

  // Map the last 7 days onto Mon-Sun of the current week.
  const today = new Date();
  const monday = new Date(today);
  monday.setDate(today.getDate() - ((today.getDay() + 6) % 7));
  const byDate = Object.fromEntries((s.last_7_days || []).map((d) => [d.date, d.qualified]));

  return (
    <>
      <div className="page-head">
        <div>
          <h1>Hi {me.full_name.split(' ')[0]}</h1>
          <p>{me.gym.name}</p>
        </div>
      </div>

      {mem && !mem.active && (
        <div className="alert warn">
          <span className="grow">{mem.expired_on ? `Your membership ended on ${date(mem.expired_on)}.` : "You don't have an active membership yet."} Renew at the front desk{bill.data?.plans?.length ? ' or from Account' : ''}.</span>
          <Link className="btn small secondary" to="/account">Account</Link>
        </div>
      )}
      {ach.data?.earned_rewards.some((r) => r.status === 'earned') && (
        <div className="alert ok" style={{ alignItems: 'center' }}>
          <Icon name="gift" size={18} className="" />
          <span className="grow">You earned a reward: {ach.data.earned_rewards.find((r) => r.status === 'earned').name}. Show it at the desk to collect.</span>
          <Link className="btn small secondary" to="/achievements">Open</Link>
        </div>
      )}
      {sum.data?.unread > 0 && (
        <div className="alert info"><span className="grow">You have {sum.data.unread} new message{sum.data.unread > 1 ? 's' : ''} from your coach.</span><Link className="btn small secondary" to="/messages">Open</Link></div>
      )}

      <section className="panel raised stack-lg">
        <div className="row-between" style={{ alignItems: 'flex-start' }}>
          <div>
            <span className="small muted">Current streak</span>
            <div className="row" style={{ gap: 10, marginTop: 6 }}>
              <span className="dots ember" style={{ fontSize: 72 }}>{s.current_streak}</span>
              <span className="muted">day{s.current_streak === 1 ? '' : 's'}<br />best {s.longest_streak}</span>
            </div>
          </div>
          {inside ? (
            <span className="badge live"><span className="pulse-dot" />At the gym since {time(s.entered_at)}</span>
          ) : (
            <button className="live" onClick={checkIn} disabled={busy}><Icon name="location" size={18} className="" />{busy ? 'Checking your location…' : 'Check in'}</button>
          )}
        </div>
        <StreakNote s={s} />
        <div className="week-dots" aria-label="This week">
          {DAYS.map((d, i) => {
            const day = new Date(monday);
            day.setDate(monday.getDate() + i);
            const key = day.toLocaleDateString('en-CA');
            const cls = byDate[key] === true ? 'hit' : byDate[key] === false ? 'went' : '';
            return <span key={key} className={cls} title={key}>{d}</span>;
          })}
        </div>
        <div className="grid-2">
          <div className="stack-sm">
            <div className="row-between small"><span>Time in the app at the gym</span><span className="num muted">{s.app_minutes} of {req.app_minutes} min</span></div>
            <Meter value={s.app_minutes / req.app_minutes} />
          </div>
          <div className="stack-sm">
            <div className="row-between small"><span>{s.workouts_today} of {req.workouts} workouts, or {s.cardio_minutes_today} of {req.cardio_minutes} min cardio</span></div>
            <Meter value={work} />
          </div>
        </div>
        <p className="small muted">
          {s.qualified_today ? "Today counts towards your streak. Nice work." : `Today counts when you spend ${req.app_minutes} minutes in the app at the gym and log ${req.workouts} workouts of ${req.workout_min_minutes}+ minutes, or ${req.cardio_minutes} minutes of cardio or HIIT.`}
        </p>
      </section>

      {inside && (
        <section className="panel stack">
          <h3>Log a workout</h3>
          <form className="stack" onSubmit={logWorkout}>
            <Segmented label="Workout type" value={w.kind} onChange={(k) => setW({ ...w, kind: k })}
              options={[{ value: 'strength', label: 'Strength' }, { value: 'cardio', label: 'Cardio' }, { value: 'hiit', label: 'HIIT' }, { value: 'other', label: 'Other' }]} />
            <div className="row">
              <label className="field" style={{ maxWidth: 160 }}>Minutes<input type="number" min="1" max="300" value={w.minutes} onChange={(e) => setW({ ...w, minutes: e.target.value })} /></label>
              <button style={{ alignSelf: 'flex-end' }}>Log workout</button>
            </div>
          </form>
        </section>
      )}

      {ach.data && (
        <Link to="/achievements" className="panel stack" style={{ color: 'inherit', textDecoration: 'none' }}>
          <div className="row-between"><h3>Level, badges and rewards</h3><span className="small muted">See all</span></div>
          <LevelCard level={ach.data.level} />
          <BadgeGrid badges={ach.data.badges.filter((b) => b.earned_at).slice(-4)} compact />
          <RewardProgress rewards={ach.data.rewards.slice(0, 1)} streak={ach.data.streak} />
        </Link>
      )}

      <Challenges memberView />

      <div className="grid-2">
        <Link to="/leaderboard" className="panel" style={{ color: 'inherit', textDecoration: 'none' }}>
          <h3>Leaderboard</h3>
          <p className="small muted" style={{ marginTop: 6 }}>See where you rank at {me.gym.name} this month.</p>
        </Link>
        <Link to="/records" className="panel" style={{ color: 'inherit', textDecoration: 'none' }}>
          <h3>Personal records</h3>
          <p className="small muted" style={{ marginTop: 6 }}>Log your best lifts and run times. New bests earn XP.</p>
        </Link>
        <Link to="/plan" className="panel" style={{ color: 'inherit', textDecoration: 'none' }}>
          <h3>My plan</h3>
          <p className="small muted" style={{ marginTop: 6 }}>{!coaching ? 'Your starter workout plan.' : sum.data?.has_plan ? 'Your training split, daily targets and meals.' : 'Your coach is preparing your plan.'}</p>
        </Link>
        {coaching && <Link to="/progress" className="panel" style={{ color: 'inherit', textDecoration: 'none' }}>
          <h3>Weekly check-in</h3>
          <p className="small muted" style={{ marginTop: 6 }}>{sum.data?.checked_in_this_week ? 'Done for this week. Your coach can see it.' : 'Takes 20 seconds: weight, workouts and a note for your coach.'}</p>
        </Link>}
        {['store', 'supplements', 'cafe', 'marketplace'].some((k) => (me.features || []).includes(k)) && (
          <Link to="/shop" className="panel" style={{ color: 'inherit', textDecoration: 'none' }}>
            <h3>Shop</h3>
            <p className="small muted" style={{ marginTop: 6 }}>Ask for shakes, drinks, snacks and more. The desk brings it to you.</p>
          </Link>
        )}
        {mem?.active && (
          <Link to="/account" className="panel" style={{ color: 'inherit', textDecoration: 'none' }}>
            <h3>Membership</h3>
            <p className="small muted" style={{ marginTop: 6 }}>{mem.plan_name}, valid until {date(mem.valid_until)} ({mem.days_left} days left).</p>
          </Link>
        )}
      </div>
    </>
  );
}

const weekday = (iso) => new Date(`${iso}T00:00:00`).toLocaleDateString('en-IN', { weekday: 'long' });

/** What the member needs to do to keep the streak, given the gym's rest days and their freezes. */
function StreakNote({ s }) {
  const st = s.streak;
  if (!st) return null;
  const rest = st.rest_days_allowed;
  const restLine = rest > 0 ? `Any ${rest} rest day${rest === 1 ? '' : 's'} a week are fine, together or apart.` : 'Train every day to keep your streak.';
  const freezes = st.freezes > 0 ? ` You have ${st.freezes} streak freeze${st.freezes === 1 ? '' : 's'}.` : '';
  if (st.status === 'due') {
    return <div className="alert warn"><span><strong>Train today to keep your {st.current}-day streak.</strong> You've used this week's rest days{st.freezes ? ' and freezes' : ''}.</span></div>;
  }
  if (st.status === 'frozen') {
    return <div className="alert info"><Icon name="snow" size={18} className="" /><span>A streak freeze is covering today. Train by <strong>{weekday(st.keep_by)}</strong> to keep your {st.current}-day streak.</span></div>;
  }
  if (st.status === 'resting') {
    return (
      <p className="small">
        <span className="badge good" style={{ marginRight: 8 }}>Rest day</span>
        {st.rest_days_left > 0 ? `${st.rest_days_left} rest day${st.rest_days_left === 1 ? '' : 's'} left this week. ` : ''}
        Train by <strong>{weekday(st.keep_by)}</strong> at the latest.{freezes}
      </p>
    );
  }
  if (st.status === 'done') return <p className="small muted">Today counts. {restLine}{freezes}</p>;
  return <p className="small muted">{s.longest_streak > 0 ? 'Your streak ended. ' : ''}Start a new one today. {restLine}</p>;
}
