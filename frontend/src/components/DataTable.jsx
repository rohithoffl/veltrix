import { useMemo, useState } from 'react';
import { METHOD_LABEL, PURPOSE_LABEL, date, dateTime, paiseExact, time } from '../lib/format';
import { Icon } from './Icon';
import { Empty, Person } from './ui';

/** Column formats shared by every drill-down and list in the app. */
const FORMAT = {
  full_name: { label: 'Name', render: (v, r) => <Person name={v} sub={r.member_code} /> },
  member_code: { label: 'Member ID' },
  paid_at: { label: 'Paid', render: (v) => dateTime(v) },
  entered_at: { label: 'In', render: (v) => time(v) },
  left_at: { label: 'Out', render: (v) => (v ? time(v) : <span className="badge live"><span className="pulse-dot" />Inside</span>) },
  app_minutes: { label: 'App time', render: (v) => `${Math.round(v)} min`, right: true },
  qualified: { label: 'Streak day', render: (v) => (v ? <span className="badge good">Counted</span> : <span className="faint">Not yet</span>) },
  amount_paise: { label: 'Amount', render: (v) => paiseExact(v), right: true, csv: (v) => (v / 100).toFixed(2) },
  method: { label: 'Method', render: (v) => METHOD_LABEL[v] || v },
  purpose: { label: 'For', render: (v) => PURPOSE_LABEL[v] || v },
  description: { label: 'Item' },
  invoice_number: { label: 'Invoice', render: (v) => v || <span className="faint">Receipt only</span> },
  joined_on: { label: 'Joined', render: (v) => date(v) },
  plan_name: { label: 'Plan' },
  starts_on: { label: 'From', render: (v) => date(v) },
  ends_on: { label: 'Until', render: (v) => date(v) },
  session_date: { label: 'Date', render: (v) => date(v) },
  current_streak: { label: 'Streak', render: (v) => `${v} day${v === 1 ? '' : 's'}`, right: true },
  last_qualified_on: { label: 'Last counted day', render: (v) => date(v) },
  reward_name: { label: 'Reward' },
  gift_text: { label: 'Gift' },
  earned_on: { label: 'Earned', render: (v) => date(v) },
};

const NOWRAP = new Set(['paid_at', 'invoice_number', 'entered_at', 'left_at', 'joined_on', 'starts_on', 'ends_on', 'session_date', 'amount_paise', 'last_qualified_on']);

function csvCell(v) {
  const s = v == null ? '' : String(v);
  return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

export function DataTable({ columns, rows, onRowClick, searchable = true, exportName, emptyTitle = 'Nothing here yet', emptyText }) {
  const [q, setQ] = useState('');
  const filtered = useMemo(() => {
    if (!q.trim()) return rows;
    const needle = q.trim().toLowerCase();
    return rows.filter((r) => columns.some((c) => String(r[c] ?? '').toLowerCase().includes(needle)));
  }, [q, rows, columns]);

  function exportCsv() {
    const head = columns.map((c) => FORMAT[c]?.label || c);
    const body = filtered.map((r) => columns.map((c) => (FORMAT[c]?.csv ? FORMAT[c].csv(r[c]) : r[c])));
    const text = [head, ...body].map((line) => line.map(csvCell).join(',')).join('\n');
    const url = URL.createObjectURL(new Blob([text], { type: 'text/csv' }));
    const a = document.createElement('a');
    a.href = url;
    a.download = `${exportName || 'veltrix-export'}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="stack">
      {(searchable || exportName) && rows.length > 0 && (
        <div className="row-between">
          {searchable && (
            <input type="search" placeholder="Search this list" value={q} onChange={(e) => setQ(e.target.value)} style={{ maxWidth: 280 }} aria-label="Search this list" />
          )}
          <span className="row">
            <span className="small muted">{filtered.length} of {rows.length}</span>
            {exportName && (
              <button className="secondary small" onClick={exportCsv}>
                <Icon name="download" size={16} className="" /> Download CSV
              </button>
            )}
          </span>
        </div>
      )}
      {filtered.length === 0 ? (
        <Empty title={rows.length ? 'No matches' : emptyTitle}>{rows.length ? 'Try a different search.' : emptyText}</Empty>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                {columns.map((c) => (
                  <th key={c} className={FORMAT[c]?.right ? 'right' : ''}>{FORMAT[c]?.label || c}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {filtered.map((r, i) => (
                <tr key={r.id || i} className={onRowClick ? 'clickable' : ''} onClick={onRowClick ? () => onRowClick(r) : undefined}>
                  {columns.map((c) => (
                    <td key={c} className={`${FORMAT[c]?.right ? 'right num' : ''} ${NOWRAP.has(c) ? 'nowrap' : ''}`}>
                      {FORMAT[c]?.render ? FORMAT[c].render(r[c], r) : r[c] ?? '—'}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
