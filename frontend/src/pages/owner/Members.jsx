import { useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { Icon } from '../../components/Icon';
import { PlanFields, emptyPayment, toPaymentBody } from '../../components/PaymentForm';
import { Empty, ErrorNote, Modal, PageHead, Person, Skeleton, Tabs, useToast } from '../../components/ui';
import { api } from '../../lib/api';
import { daysAgo, date } from '../../lib/format';
import { useApi } from '../../lib/useApi';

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
      <PageHead title="Members" sub={list.data ? `${list.data.counts.active || 0} active, ${list.data.counts.expiring || 0} ending soon, ${list.data.counts.expired || 0} expired` : ' '}>
        <button onClick={() => setAdding(true)}><Icon name="plus" size={18} className="" />Add member</button>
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
          <MemberTable list={list} />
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
      {adding && <AddMember onClose={() => { setAdding(false); setParams(tab === 'all' ? {} : { tab }); }} onDone={() => list.reload()} />}
    </>
  );
}

function MemberTable({ list }) {
  const navigate = useNavigate();
  if (list.error) return <div className="panel-pad"><ErrorNote error={list.error} onRetry={list.reload} /></div>;
  if (!list.data) return <div className="panel-pad stack-sm">{[0, 1, 2, 3, 4].map((i) => <Skeleton key={i} height={44} />)}</div>;
  if (!list.data.items.length) return <Empty title="No members match">Try another filter, or add a member.</Empty>;
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr><th>Member</th><th>Status</th><th>Membership until</th><th>Last visit</th><th>Coach</th></tr>
        </thead>
        <tbody>
          {list.data.items.map((m) => {
            const [label, tone] = m.active ? STATUS[m.status] : ['Deactivated', 'bad'];
            return (
              <tr key={m.id} className="clickable" onClick={() => navigate(`/members/${m.id}`)}>
                <td><Person name={m.full_name} sub={`${m.member_code}, ${m.phone}`} /></td>
                <td><span className={`badge ${tone}`}>{label}</span></td>
                <td className="nowrap">{m.ends_on ? date(m.ends_on) : '—'}</td>
                <td className="nowrap muted">{m.last_visit ? daysAgo(m.last_visit) : 'Not yet'}</td>
                <td className="muted">{m.coach_name || '—'}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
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

function AddMember({ onClose, onDone }) {
  const toast = useToast();
  const navigate = useNavigate();
  const plans = useApi('/gym/plans');
  const [f, setF] = useState({ full_name: '', phone: '', joined_on: '', take_payment: true, whatsapp_opt_in: false });
  const [pay, setPay] = useState(emptyPayment);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [created, setCreated] = useState(null);

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      const body = { full_name: f.full_name, phone: f.phone, joined_on: f.joined_on || null, whatsapp_opt_in: f.whatsapp_opt_in };
      if (f.take_payment) Object.assign(body, toPaymentBody(pay));
      const res = await api.post('/members', body);
      setCreated({ ...res, name: f.full_name, phone: f.phone });
      onDone?.();
      toast(`${f.full_name} added as ${res.member_code}`);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  if (created) {
    return (
      <Modal title={`${created.name} is in`} subtitle={`Member ID ${created.member_code}`} narrow onClose={onClose}>
        <div className="stack">
          <p>They sign in with their mobile number and this PIN. It is shown only once, so share it now.</p>
          <div className="panel row-between" style={{ background: 'var(--bg-deep)' }}>
            <span className="muted">PIN</span>
            <span className="dots" style={{ fontSize: 40 }}>{created.pin}</span>
          </div>
          {created.payment && <p className="small muted">Payment recorded with invoice {created.payment.invoice.number}.</p>}
          <div className="form-actions">
            <button className="ghost" onClick={onClose}>Done</button>
            <button onClick={() => navigate(`/members/${created.id}`)}>Open member</button>
          </div>
        </div>
      </Modal>
    );
  }

  return (
    <Modal title="Add a member" subtitle="For walk-ins at the desk. Members can also join themselves from your join link." narrow onClose={onClose}>
      <form className="stack" onSubmit={submit}>
        <label className="field">Full name<input autoFocus value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} required maxLength={100} /></label>
        <div className="form-grid">
          <label className="field">
            Mobile number
            <span className="phone-field"><span className="prefix">+91</span><input type="tel" inputMode="numeric" value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} required /></span>
          </label>
          <label className="field">Joined on<input type="date" value={f.joined_on} onChange={(e) => setF({ ...f, joined_on: e.target.value })} /></label>
        </div>
        <label className="check"><input type="checkbox" checked={f.whatsapp_opt_in} onChange={(e) => setF({ ...f, whatsapp_opt_in: e.target.checked })} />They agreed to get membership updates on WhatsApp (ask them)</label>
        <label className="check"><input type="checkbox" checked={f.take_payment} onChange={(e) => setF({ ...f, take_payment: e.target.checked })} />Take the first payment now</label>
        {f.take_payment && <PlanFields plans={plans.data || []} value={pay} onChange={setPay} />}
        <p className="small muted">A 4-digit PIN is created for them. You'll see it once on the next screen.</p>
        {error && <div className="alert error">{error}</div>}
        <div className="form-actions">
          <button type="button" className="ghost" onClick={onClose}>Cancel</button>
          <button disabled={busy || (f.take_payment && !pay.plan_id)}>{busy ? 'Adding…' : 'Add member'}</button>
        </div>
      </form>
    </Modal>
  );
}
