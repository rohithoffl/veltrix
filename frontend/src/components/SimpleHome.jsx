import { Link } from 'react-router-dom';
import { Icon } from './Icon';
import { date, time } from '../lib/format';

/**
 * The home screen for members who chose (or were given) the simple screens: one greeting, one big button,
 * and three plain answers. No charts, levels, leaderboards or shop. Everything else stays reachable from the
 * Account page ("How the app looks").
 */
export function SimpleHome({ name, gym, s, mem, inside, busy, onCheckIn, plan }) {
  const streak = s.current_streak;
  const membershipLine = !mem
    ? null
    : mem.active
      ? `Your membership is valid until ${date(mem.valid_until)} (${mem.days_left} days left).`
      : mem.expired_on
        ? `Your membership ended on ${date(mem.expired_on)}. Please renew at the front desk.`
        : 'You do not have a membership yet. Please ask at the front desk.';

  return (
    <div className="simple-home">
      <h1>Hello, {name}</h1>
      <p className="simple-sub">{gym}</p>

      {inside ? (
        <div className="simple-card good" role="status">
          <Icon name="location" size={28} className="" />
          <div>
            <strong>You are checked in</strong>
            <p>Since {time(s.entered_at)}. Keep this app open while you exercise.</p>
          </div>
        </div>
      ) : (
        <button className="simple-big live" onClick={onCheckIn} disabled={busy}>
          <Icon name="location" size={30} className="" />
          {busy ? 'Finding your location…' : 'I am at the gym: check in'}
        </button>
      )}

      <div className="simple-card">
        <strong>{streak > 0 ? `${streak} day${streak === 1 ? '' : 's'} in a row` : 'Start your streak today'}</strong>
        <p>{s.qualified_today ? 'Today counts. Well done.' : 'Come in and exercise today to keep going.'}</p>
      </div>

      <Link to="/plan" className="simple-card link">
        <strong>My plan</strong>
        <p>{plan ? 'Today’s exercises and meals, in plain words.' : 'Your plan will appear here soon.'}</p>
        <span className="simple-go">Open my plan</span>
      </Link>

      {membershipLine && (
        <Link to="/account" className={`simple-card link${mem?.active ? '' : ' warn'}`}>
          <strong>Membership</strong>
          <p>{membershipLine}</p>
        </Link>
      )}
    </div>
  );
}
