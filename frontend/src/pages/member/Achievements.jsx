import { useState } from 'react';
import { Link } from 'react-router-dom';
import { ShareCardModal } from '../../components/ShareCard';
import { BadgeGrid, Freezes, LevelCard, RewardProgress } from '../../components/Achievements';
import { ErrorNote, PageHead, PageSkeleton } from '../../components/ui';
import { date } from '../../lib/format';
import { useApi } from '../../lib/useApi';

export default function Achievements() {
  const { data, error, reload } = useApi('/me/achievements');
  const [share, setShare] = useState(null);
  if (!data) return error ? <ErrorNote error={error} onRetry={reload} /> : <PageSkeleton />;
  const s = data.streak;
  const ready = data.earned_rewards.filter((r) => r.status === 'earned');
  const earned = data.badges.filter((b) => b.earned_at).length;

  return (
    <>
      <Link to="/home" className="small muted">Back to home</Link>
      <PageHead title="Badges and rewards" sub={`${earned} of ${data.badges.length} badges, ${data.visits} visit${data.visits === 1 ? '' : 's'} so far.`} />

      {ready.map((r) => (
        <section className="panel raised stack" key={r.id}>
          <span className="badge good" style={{ alignSelf: 'flex-start' }}>Ready to collect</span>
          <h2>{r.name}</h2>
          <p>{r.gift_text || 'Your reward'}. Show this screen at the front desk.</p>
          <p className="small muted">Earned on {date(r.earned_on)}.</p>
        </section>
      ))}

      <section className="panel stack">
        <h3>Your level</h3>
        <LevelCard level={data.level} onShare={() => setShare({ kicker: 'Level up', title: `${data.level.name}`, detail: `Level ${data.level.level}, ${data.level.xp} XP`, big: `L${data.level.level}` })} />
      </section>

      <section className="panel stack">
        <div className="row-between" style={{ alignItems: 'flex-start' }}>
          <div>
            <span className="small muted">Current streak</span>
            <div className="dots ember" style={{ fontSize: 48 }}>{s.current}</div>
            <span className="small muted">Best {s.longest} days</span>
          </div>
          <Freezes streak={s} />
        </div>
        {s.current >= 7 && (
          <button type="button" className="ghost small" style={{ alignSelf: 'flex-start' }}
            onClick={() => setShare({ kicker: 'Streak', title: `${s.current} days strong`, detail: 'Showing up, week after week', big: String(s.current) })}>Share my streak</button>
        )}
        <p className="small muted">
          {s.rest_days_allowed > 0
            ? `You can rest any ${s.rest_days_allowed} day${s.rest_days_allowed === 1 ? '' : 's'} in a week, together or apart. `
            : 'Your gym counts every day. '}
          A streak freeze covers one extra missed day automatically. Every {s.freeze_every} counted days earn one (you can hold 2).
        </p>
      </section>

      {data.rewards.length > 0 && (
        <section className="panel stack">
          <h3>Rewards from your gym</h3>
          <RewardProgress rewards={data.rewards} streak={s} />
        </section>
      )}

      <section className="panel stack">
        <h3>Badges</h3>
        <BadgeGrid badges={data.badges} onShare={(b) => setShare({ kicker: 'Badge unlocked', title: b.name, detail: b.how })} />
      </section>

      {data.earned_rewards.some((r) => r.status === 'given') && (
        <section className="panel stack">
          <h3>Collected</h3>
          {data.earned_rewards.filter((r) => r.status === 'given').map((r) => (
            <p key={r.id} className="small">{r.name}{r.item_name ? `: ${r.item_name}` : ''}, {date(r.given_at)}</p>
          ))}
        </section>
      )}
      {share && <ShareCardModal card={share} onClose={() => setShare(null)} />}
    </>
  );
}
