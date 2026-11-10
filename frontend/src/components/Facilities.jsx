import { useState } from 'react';
import { api } from '../lib/api';
import { date, dateTime } from '../lib/format';
import { useApi } from '../lib/useApi';
import { ErrorNote, Skeleton, useToast } from './ui';

/** "12 left" / "Unlimited" / "All used", worded for the person looking at it. */
function leftText(e) {
  if (e.remaining === null) return 'Unlimited';
  if (e.remaining === 0) return 'None left';
  return `${e.remaining} left`;
}

function EntitlementRow({ e, onRecord, busy }) {
  const detail = [
    e.count !== null ? `${e.used} of ${e.count} used` : `${e.used} visit${e.used === 1 ? '' : 's'} so far`,
    e.period !== 'package' && e.resets_on ? `resets ${date(e.resets_on, { day: 'numeric', month: 'short' })}` : null,
    e.window_ends_on ? `use by ${date(e.window_ends_on, { day: 'numeric', month: 'short' })}` : null,
  ].filter(Boolean).join(', ');
  return (
    <li className="row-between" style={{ alignItems: 'center', gap: 12, padding: '10px 0', borderTop: '1px solid var(--line)' }}>
      <div>
        <strong>{e.facility_name}</strong> <span className={`badge ${e.available ? 'good' : 'bad'}`}>{e.available ? leftText(e) : 'Not available'}</span>
        <span className="small muted" style={{ display: 'block' }}>{e.rule}. {detail}.</span>
        {!e.available && <span className="small" style={{ display: 'block', color: 'var(--bad, #c0392b)' }}>{e.reason}</span>}
      </div>
      {onRecord && <button className="small" disabled={!e.available || busy} onClick={() => onRecord(e)}>Record visit</button>}
    </li>
  );
}

function RecentList({ rows, onUndo, staff = false }) {
  if (!rows.length) return <p className="small muted">No visits recorded yet.</p>;
  return (
    <ul className="stack-sm" style={{ listStyle: 'none', margin: 0, padding: 0 }}>
      {rows.map((v) => (
        <li key={v.id} className="row-between small" style={{ opacity: v.undone ? 0.5 : 1 }}>
          <span>{v.facility} <span className="muted">· {dateTime(v.visited_at)}{staff && v.recorded_by ? ` · by ${v.recorded_by}` : ''}</span>{v.undone && <span className="badge" style={{ marginLeft: 6 }}>Undone</span>}</span>
          {onUndo && !v.undone && <button className="quiet small" onClick={() => onUndo(v)}>Undo</button>}
        </li>
      ))}
    </ul>
  );
}

/** Staff view of one member's facilities: what is left, a Record visit button, and recent visits. */
export function MemberFacilitiesPanel({ memberId, onChanged }) {
  const toast = useToast();
  const f = useApi(`/gym/facilities/members/${memberId}`);
  const [busy, setBusy] = useState(false);
  if (!f.data) return f.error ? <ErrorNote error={f.error} onRetry={f.reload} /> : <Skeleton height={100} />;
  async function record(e) {
    setBusy(true);
    try {
      const r = await api.post('/gym/facilities/visits', { member_id: memberId, facility_id: e.facility_id });
      toast(r.remaining === null ? `${r.facility} recorded` : `${r.facility} recorded, ${r.remaining} left`);
      f.reload();
      onChanged?.();
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      setBusy(false);
    }
  }
  async function undo(v) {
    try {
      await api.post(`/gym/facilities/visits/${v.id}/undo`);
      toast('Visit undone');
      f.reload();
      onChanged?.();
    } catch (err) {
      toast(err.message, 'error');
    }
  }
  return (
    <div className="stack">
      {f.data.items.length === 0
        ? <p className="small muted">This member's current package does not include any facility.</p>
        : <ul style={{ listStyle: 'none', margin: 0, padding: 0 }}>{f.data.items.map((e) => <EntitlementRow key={e.facility_id} e={e} onRecord={record} busy={busy} />)}</ul>}
      <h4 style={{ fontSize: 14 }}>Recent visits</h4>
      <RecentList rows={f.data.recent} onUndo={undo} staff />
    </div>
  );
}

/** Member's own card: what their package includes and how many visits are left. Hidden when nothing applies. */
export function MyFacilitiesCard() {
  const f = useApi('/gym/facilities/me');
  if (!f.data || (f.data.items.length === 0 && f.data.recent.length === 0)) return null;
  return (
    <section className="panel stack">
      <h3>Steam, sauna and more</h3>
      {f.data.items.length === 0
        ? <p className="small muted">Your current package does not include any facility.</p>
        : <ul style={{ listStyle: 'none', margin: 0, padding: 0 }}>{f.data.items.map((e) => <EntitlementRow key={e.facility_id} e={e} />)}</ul>}
      {f.data.recent.length > 0 && <><h4 style={{ fontSize: 14 }}>Your recent visits</h4><RecentList rows={f.data.recent} /></>}
    </section>
  );
}
