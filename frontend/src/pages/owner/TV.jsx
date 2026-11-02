import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { LogoMark } from '../../components/Logo';
import { formatRecord } from '../../lib/play';
import { useApi } from '../../lib/useApi';

/**
 * Full-screen display for a TV at the gym: leaderboard, challenge, top streaks, new badges and records.
 * First names only; members who chose to hide are left out. Refreshes every minute.
 */
export default function TV() {
  const { data } = useApi('/tv', { poll: 60000 });
  const [now, setNow] = useState(new Date());
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 15000);
    document.documentElement.requestFullscreen?.().catch(() => {});
    return () => clearInterval(t);
  }, []);

  if (!data) return <div className="tv"><p className="muted">Loading…</p></div>;
  const feed = [
    ...data.badges.map((b) => `${b.name} unlocked ${b.badge}`),
    ...data.records.map((r) => `${r.name}: new ${r.exercise} record, ${formatRecord(r.value, r.unit)}`),
  ];

  return (
    <div className="tv">
      <header className="tv-head">
        <span className="row" style={{ gap: 14 }}><LogoMark size={44} /><span className="tv-gym">{data.gym}</span></span>
        <span className="row" style={{ gap: 28 }}>
          <span><span className="tv-num">{data.inside}</span> inside now</span>
          <span><span className="tv-num">{data.today}</span> check-ins today</span>
          <span className="tv-clock">{now.toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit' })}</span>
        </span>
      </header>
      <main className="tv-grid">
        <section className="tv-panel tv-board">
          <h2>Most workouts, {data.board_label}</h2>
          <ol>
            {data.board.map((r) => (
              <li key={`${r.rank}-${r.name}-${r.score}`}><span className={`rank ${r.rank <= 3 ? '' : 'plain'}`}>{r.rank}</span><span className="grow">{r.name}</span><span className="tv-score">{r.score}</span></li>
            ))}
            {data.board.length === 0 && <li className="muted">The first workout tops the board.</li>}
          </ol>
        </section>
        <div className="tv-side">
          {data.challenges.map((c) => (
            <section className="tv-panel tv-challenge" key={c.id}>
              <span className="tv-kicker">Challenge</span>
              <h2>{c.name}</h2>
              {c.reward_text && <p>Reward: {c.reward_text}</p>}
              <p><span className="tv-num">{c.completed}</span> done so far, {c.days_left} days left</p>
            </section>
          ))}
          <section className="tv-panel">
            <span className="tv-kicker">Longest streaks</span>
            <ol className="tv-streaks">
              {data.streaks.slice(0, 6).map((s, i) => <li key={`${s.name}-${i}`}><span className="grow">{s.name}</span><span className="tv-score">{s.days} days</span></li>)}
            </ol>
          </section>
        </div>
      </main>
      {feed.length > 0 && (
        <footer className="tv-ticker"><div className="tv-ticker-track">{[...feed, ...feed].map((f, i) => <span key={i}>{f}</span>)}</div></footer>
      )}
      <Link to="/floor" className="tv-exit">Exit</Link>
    </div>
  );
}
