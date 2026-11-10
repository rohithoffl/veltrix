import { useEffect, useState } from 'react';
import { Empty, ErrorNote, PageHead, Person, Skeleton, useToast } from '../../components/ui';
import { MemberFacilitiesPanel } from '../../components/Facilities';
import { api } from '../../lib/api';
import { useApi } from '../../lib/useApi';
import { dateTime } from '../../lib/format';

/** Front desk: find a member, check what they have left, record the visit. Today's log sits below. */
export default function Facilities() {
  const toast = useToast();
  const [q, setQ] = useState('');
  const [term, setTerm] = useState('');
  const [picked, setPicked] = useState(null);
  const results = useApi(term.length >= 2 ? `/members?q=${encodeURIComponent(term)}&page_size=8` : null);
  const log = useApi('/gym/facilities/visits');
  useEffect(() => {
    const t = setTimeout(() => setTerm(q.trim()), 250);
    return () => clearTimeout(t);
  }, [q]);

  async function undo(v) {
    try {
      await api.post(`/gym/facilities/visits/${v.id}/undo`);
      toast('Visit undone');
      log.reload();
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  return (
    <>
      <PageHead title="Facilities" sub="Record steam, sauna and other facility visits. The package decides how many each member gets." />
      <section className="panel stack">
        <label className="field">Find a member <span className="hint">Name, member code or last 4 digits of the phone</span>
          <input value={q} onChange={(e) => { setQ(e.target.value); setPicked(null); }} placeholder="Start typing…" autoComplete="off" />
        </label>
        {!picked && results.data && (
          results.data.items.length === 0 ? <p className="small muted">No member matches.</p> : (
            <ul className="stack-sm" style={{ listStyle: 'none', margin: 0, padding: 0 }}>
              {results.data.items.map((m) => (
                <li key={m.id}><button type="button" className="ghost" style={{ width: '100%', textAlign: 'left' }} onClick={() => setPicked(m)}>
                  <Person name={m.full_name} sub={`${m.member_code}${m.active ? '' : ', inactive'}`} />
                </button></li>
              ))}
            </ul>
          )
        )}
        {picked && (
          <div className="stack">
            <div className="row-between"><Person name={picked.full_name} sub={picked.member_code} /><button className="quiet small" onClick={() => { setPicked(null); setQ(''); }}>Change member</button></div>
            <MemberFacilitiesPanel memberId={picked.id} onChanged={log.reload} />
          </div>
        )}
      </section>
      <section className="panel flush">
        <div className="panel-pad row-between"><h3>Today</h3>{log.data && <span className="small muted">{log.data.count} visit{log.data.count === 1 ? '' : 's'}</span>}</div>
        {log.error && <ErrorNote error={log.error} onRetry={log.reload} />}
        {!log.data ? <Skeleton height={100} /> : log.data.items.length === 0 ? <Empty title="No visits yet today">Recorded visits show up here.</Empty> : (
          <div className="table-wrap">
            <table>
              <thead><tr><th>Time</th><th>Member</th><th>Facility</th><th>Recorded by</th><th /></tr></thead>
              <tbody>
                {log.data.items.map((v) => (
                  <tr key={v.id} style={{ opacity: v.undone ? 0.5 : 1 }}>
                    <td className="nowrap">{dateTime(v.visited_at)}</td>
                    <td>{v.member}<span className="tiny faint" style={{ display: 'block' }}>{v.member_code}</span></td>
                    <td>{v.facility}{v.undone && <span className="badge" style={{ marginLeft: 6 }}>Undone</span>}</td>
                    <td className="muted small">{v.recorded_by || '—'}</td>
                    <td className="right">{!v.undone && <button className="quiet small" onClick={() => undo(v)}>Undo</button>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}
