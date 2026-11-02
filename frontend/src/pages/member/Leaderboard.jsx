import { Link } from 'react-router-dom';
import { Challenges, Leaderboard } from '../../components/Leaderboard';
import { PageHead } from '../../components/ui';

export default function LeaderboardPage() {
  return (
    <>
      <Link to="/home" className="small muted">Back to home</Link>
      <PageHead title="Challenges and leaderboard" sub="Who's showing up most at your gym this month." />
      <Challenges memberView />
      <Leaderboard />
    </>
  );
}
