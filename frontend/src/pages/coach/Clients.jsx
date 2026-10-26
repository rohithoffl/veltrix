import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Empty, ErrorNote, PageHead, Person, Skeleton } from '../../components/ui';
import { shortDate } from '../../lib/format';
import { useApi } from '../../lib/useApi';

const PLAN = { sent: ['Plan sent', 'good'], needs_review: ['Needs review', 'warn'] };

export default function Clients() {
  const list = useApi('/coach/clients');
  const navigate = useNavigate();
  const [q, setQ] = useState('');
  const rows = (list.data || []).filter((c) => !q || `${c.full_name} ${c.member_code}`.toLowerCase().includes(q.toLowerCase()));
  return (
    <>
      <PageHead title="Clients" sub={list.data ? `${list.data.length} members you coach` : ' '} />
      <section className="panel flush">
        <div className="panel-pad"><input type="search" placeholder="Search clients" value={q} onChange={(e) => setQ(e.target.value)} style={{ maxWidth: 360 }} aria-label="Search clients" /></div>
        {list.error && <div className="panel-pad"><ErrorNote error={list.error} onRetry={list.reload} /></div>}
        {!list.data ? <div className="panel-pad"><Skeleton height={220} /></div> : rows.length === 0 ? (
          <Empty title="No clients yet">The gym owner assigns members to you from their member page.</Empty>
        ) : (
          <div className="table-wrap">
            <table>
              <thead><tr><th>Client</th><th>Plan</th><th>Last check-in</th><th className="right">Unread</th></tr></thead>
              <tbody>
                {rows.map((c) => {
                  const [label, tone] = PLAN[c.plan_status] || [c.has_profile ? 'No plan' : 'Hasn\'t answered questions', ''];
                  return (
                    <tr key={c.id} className="clickable" onClick={() => navigate(`/clients/${c.id}`)}>
                      <td><Person name={c.full_name} sub={c.coach_name ? `${c.member_code}, coached by ${c.coach_name}` : c.member_code} /></td>
                      <td><span className={`badge ${tone}`}>{label}</span></td>
                      <td className="muted nowrap">{c.last_checkin ? shortDate(c.last_checkin) : 'None yet'}</td>
                      <td className="right">{c.unread > 0 ? <span className="badge live">{c.unread}</span> : <span className="faint">0</span>}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}
