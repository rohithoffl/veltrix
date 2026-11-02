import { Link } from 'react-router-dom';
import { RecordsPanel } from '../../components/Records';
import { PageHead } from '../../components/ui';

export default function Records() {
  return (
    <>
      <Link to="/home" className="small muted">Back to home</Link>
      <PageHead title="Personal records" sub="Your best lifts, reps and run times. Beat one and it's celebrated." />
      <RecordsPanel />
    </>
  );
}
