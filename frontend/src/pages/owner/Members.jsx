import { useEffect, useRef, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { Icon } from '../../components/Icon';
import { AddMemberModal } from '../../components/AddMember';
import { RecordPaymentModal } from '../../components/PaymentForm';
import { api } from '../../lib/api';
import { Empty, ErrorNote, PageHead, Person, Skeleton, Tabs, useToast } from '../../components/ui';
import { daysAgo, date } from '../../lib/format';
import { useApi } from '../../lib/useApi';
import { useAuth } from '../../lib/auth';

const STATUS = {
  active: ['Active', 'good'],
  expiring: ['Ending soon', 'warn'],
  expired: ['Expired', 'bad'],
  none: ['No plan', ''],
};

const FILTERS = [
  { key: 'all', label: 'All' },
  { key: 'active', label: 'Active' },
  { key: 'expiring', label: 'Ending soon' },
  { key: 'expired', label: 'Expired' },
  { key: 'none', label: 'No plan' },
  { key: 'inactive', label: 'Deactivated' },
  { key: 'renewals', label: 'Renewal reminders' },
];

export default function Members() {
  const [params, setParams] = useSearchParams();
  const { me } = useAuth();
  const owner = me.role === 'admin';
  const tab = params.get('tab') || 'all';
  const [q, setQ] = useState('');
  const [debounced, setDebounced] = useState('');
  const [page, setPage] = useState(1);
  const [adding, setAdding] = useState(params.get('add') === '1');

  useEffect(() => {
    const t = setTimeout(() => setDebounced(q), 250);
    return () => clearTimeout(t);
  }, [q]);
  useEffect(() => {
    setPage(1);
  }, [debounced, tab]);

  const setTab = (t) => setParams(t === 'all' ? {} : { tab: t });
  const list = useApi(tab === 'renewals' ? null : `/members?status=${tab}&q=${encodeURIComponent(debounced)}&page=${page}&page_size=25`);

  return (
    <>
      <PageHead title="Members" sub={list.data ? `${(list.data.counts.active || 0) + (list.data.counts.expiring || 0)} active, including ${list.data.counts.expiring || 0} ending soon. ${list.data.counts.expired || 0} expired.` : ' '}>
        <button onClick={() => setAdding(true)}><Icon name="plus" size={18} className="" />{owner ? 'Add member' : 'Onboard a client'}</button>
      </PageHead>
      <Tabs tabs={FILTERS} value={tab} onChange={setTab} />
      {tab === 'renewals' ? (
        <Renewals />
      ) : (
        <section className="panel flush">
          <div className="panel-pad row-between">
            <input type="search" placeholder="Search by name, member ID or last 4 digits of phone" value={q} onChange={(e) => setQ(e.target.value)} style={{ maxWidth: 420 }} aria-label="Search members" />
            {list.data && <span className="small muted">{list.data.total} members</span>}
          </div>
          <MemberTable list={list} owner={owner} />
          {list.data && list.data.total > list.data.page_size && (
            <div className="panel-pad row-between">
              <span className="small muted">Page {page} of {Math.ceil(list.data.total / list.data.page_size)}</span>
              <span className="row">
                <button className="secondary small" disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</button>
                <button className="secondary small" disabled={page * list.data.page_size >= list.data.total} onClick={() => setPage(page + 1)}>Next</button>
              </span>
            </div>
          )}
        </section>
      )}
      {adding && <AddMemberModal onClose={() => { setAdding(false); setParams(tab === 'all' ? {} : { tab }); }} onDone={() => list.reload()} />}
    </>
  );
}

function MemberTable({ list, owner }) {
  const navigate = useNavigate();
  const toast = useToast();
  const levels = useApi('/levels/members');
  const [renewing, setRenewing] = useState(null);
  const reminders = useRef(null);
  // The same renewal reminders the Renewal reminders tab shows: fetched once, on the first click, then reused.
  async function remind(m) {
    try {
      reminders.current = reminders.current || (await api.get('/reminders/renewals?window_days=7&lapsed_days=30'));
      const r = reminders.current.find((x) => x.id === m.id);
      if (!r) return toast('No reminder is ready for this member. They lapsed more than 30 days ago.', 'error');
      if (r.whatsapp_url) return window.open(r.whatsapp_url, '_blank', 'noopener');
      await navigator.clipboard.writeText(r.message);
      return toast('Message copied');
    } catch (e) {
      return toast(e.message, 'error');
    }
  }
  if (list.error) return <div className="panel-pad"><ErrorNote error={list.error} onRetry={list.reload} /></div>;
  if (!list.data) return <div className="panel-pad stack-sm">{[0, 1, 2, 3, 4].map((i) => <Skeleton key={i} height={44} />)}</div>;
  if (!list.data.items.length) return <Empty title="No members match">Try another filter, or add a member.</Empty>;
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr><th>Member</th><th>Status</th><th>Membership until</th><th>Last visit</th><th>Coach</th><th className="right row-end"><span className="sr-only">Actions</span></th></tr>
        </thead>
        <tbody>
          {list.data.items.map((m) => {
            const [label, tone] = m.active ? STATUS[m.status] : ['Deactivated', 'bad'];
            return (
              <tr key={m.id} className="clickable" onClick={() => navigate(`/members/${m.id}`)}>
                <td><Person name={m.full_name} sub={`${m.member_code}, ${m.phone}`} level={levels.data?.[m.id]?.name || 'Rookie'} /></td>
                <td><span className={`badge ${tone}`}>{label}</span></td>
                <td className="nowrap">{m.ends_on ? date(m.ends_on) : '—'}</td>
                <td className="nowrap muted">{m.last_visit ? daysAgo(m.last_visit) : 'Not yet'}</td>
                <td className="muted">{m.coach_name || '—'}</td>
                <td className="row-end">
                  <span className="row-actions">
                    {m.active && (m.status === 'expiring' || m.status === 'expired') && (
                      <>
                        <button type="button" className="secondary small" aria-label={`Remind ${m.full_name}`} onClick={(e) => { e.stopPropagation(); remind(m); }}>
                          <Icon name="whatsapp" size={15} className="" /><span className="lbl">Remind</span>
                        </button>
                        {owner && <button type="button" className="secondary small renew" onClick={(e) => { e.stopPropagation(); setRenewing(m); }}>Renew</button>}
                      </>
                    )}
                    <Icon name="chevron" size={18} className="row-chevron" />
                  </span>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      {renewing && <RecordPaymentModal member={renewing} onClose={() => setRenewing(null)} onDone={() => list.reload()} />}
    </div>
  );
}

function Renewals() {
  const { data, error, reload } = useApi('/reminders/renewals?window_days=7&lapsed_days=30');
  const toast = useToast();
  if (error) return <ErrorNote error={error} onRetry={reload} />;
  if (!data) return <Skeleton height={240} />;
  const soon = data.filter((r) => r.days_left >= 0);
  const lapsed = data.filter((r) => r.days_left < 0);
  const Section = ({ title, sub, rows }) => (
    <section className="panel stack">
      <div><h3>{title}</h3><p className="small muted" style={{ marginTop: 4 }}>{sub}</p></div>
      {rows.length === 0 ? <p className="muted">No one right now.</p> : (
        <div className="list">
          {rows.map((r) => (
            <div className="list-row" key={r.id}>
              <span className="grow">
                <Person name={r.full_name} sub={r.days_left >= 0 ? `${r.member_code}, ends ${r.days_left === 0 ? 'today' : `in ${r.days_left} day${r.days_left === 1 ? '' : 's'}`}` : `${r.member_code}, ended ${date(r.ends_on)}, last visit ${r.last_visit ? daysAgo(r.last_visit) : 'never'}`} />
              </span>
              {r.whatsapp_url ? (
                <a className="btn secondary small" href={r.whatsapp_url} target="_blank" rel="noreferrer"><Icon name="whatsapp" size={16} className="" />WhatsApp</a>
              ) : (
                <button className="secondary small" onClick={() => navigator.clipboard.writeText(r.message).then(() => toast('Message copied'))}>Copy message</button>
              )}
            </div>
          ))}
        </div>
      )}
    </section>
  );
  return (
    <div className="grid-2">
      <Section title="Ending in the next 7 days" sub="A friendly nudge now saves a lapsed member later." rows={soon} />
      <Section title="Lapsed in the last 30 days" sub="Members whose plan ended and who haven't renewed." rows={lapsed} />
    </div>
  );
}
