import { useNavigate } from 'react-router-dom';
import { useApi } from '../lib/useApi';
import { DataTable } from './DataTable';
import { ErrorNote, Modal, Skeleton } from './ui';

/** Opens the rows behind a chart point or KPI. `drill` = { kind, key, title, subtitle, summary }. */
export function DrillModal({ drill, onClose }) {
  const navigate = useNavigate();
  const { data, error, loading, reload } = useApi(`/dashboard/drill/${drill.kind}?key=${encodeURIComponent(drill.key || '')}`);
  const canOpenMember = ['joined', 'active', 'plan', 'expiring', 'lapsed', 'streak_due', 'rewards_due'].includes(drill.kind);
  return (
    <Modal title={drill.title} subtitle={drill.subtitle} onClose={onClose}>
      <div className="stack">
        {drill.summary}
        <ErrorNote error={error} onRetry={reload} />
        {loading && !data ? (
          <div className="stack-sm">
            {[0, 1, 2, 3].map((i) => <Skeleton key={i} height={40} />)}
          </div>
        ) : data ? (
          <DataTable
            columns={data.columns}
            rows={data.rows}
            exportName={`${drill.kind}-${drill.key || 'today'}`}
            onRowClick={canOpenMember ? (r) => navigate(`/members/${r.id}`) : undefined}
            emptyTitle="No records for this point"
          />
        ) : null}
      </div>
    </Modal>
  );
}
