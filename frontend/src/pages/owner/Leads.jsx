import { useEffect, useState } from 'react';
import QRCode from 'qrcode';
import { Icon } from '../../components/Icon';
import { LeadModal } from '../../components/LeadDetail';
import { Empty, ErrorNote, Modal, PageHead, Person, Skeleton, Tabs, useToast } from '../../components/ui';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { date, plural } from '../../lib/format';
import { LINK_CHANNELS, REASON_LABEL, SOURCE_LABEL, STAGE_TONE, inDays } from '../../lib/leads';
import { useApi } from '../../lib/useApi';

const VIEWS = [
  { key: 'today', label: 'Follow-ups' },
  { key: 'open', label: 'Open' },
  { key: 'joined', label: 'Joined' },
  { key: 'lost', label: 'Lost' },
  { key: 'all', label: 'All' },
];

function FollowUp({ l }) {
  if (!l.next_follow_up) return <span className="muted">—</span>;
  if (l.overdue) return <span className="badge bad">Overdue · {date(l.next_follow_up, { day: 'numeric', month: 'short' })}</span>;
  if (l.due_today) return <span className="badge warn">Today</span>;
  return <span className="small">{date(l.next_follow_up, { day: 'numeric', month: 'short' })}</span>;
}

export default function Leads() {
  const { me } = useAuth();
  const owner = me.role === 'admin';
  const meta = useApi('/gym/leads/meta');
  const summary = useApi('/gym/leads/summary', { poll: 60000 });
  const [view, setView] = useState('today');
  const [q, setQ] = useState('');
  const [term, setTerm] = useState('');
  const [source, setSource] = useState('');
  const [mine, setMine] = useState(false);
  const [page, setPage] = useState(1);
  const [openId, setOpenId] = useState(null);
  const [adding, setAdding] = useState(false);
  const [sharing, setSharing] = useState(false);

  useEffect(() => {
    const t = setTimeout(() => setTerm(q.trim()), 250);
    return () => clearTimeout(t);
  }, [q]);
  useEffect(() => setPage(1), [view, term, source, mine]);

  const tabs = owner ? [...VIEWS, { key: 'numbers', label: 'Numbers' }] : VIEWS;
  const list = useApi(view === 'today' || view === 'numbers' ? null
    : `/gym/leads?stage=${view}&q=${encodeURIComponent(term)}&source=${source}&mine=${mine}&page=${page}&page_size=25`);
  const today = useApi(view === 'today' ? '/gym/leads/today' : null);

  const refresh = () => { summary.reload(true); list.reload(true); today.reload(true); };
  const s = summary.data;

  return (
    <>
      <PageHead title="Leads" sub={s ? `${plural(s.open, 'open lead')}, ${s.due_today + s.overdue} to follow up today` : ' '}>
        {owner && <button type="button" className="secondary" onClick={() => setSharing(true)}>Enquiry link and QR</button>}
        <button type="button" onClick={() => setAdding(true)}><Icon name="plus" size={18} className="" />Add lead</button>
      </PageHead>
      <Tabs tabs={tabs.map((t) => (t.key === 'today' && s && s.due_today + s.overdue ? { ...t, label: `${t.label} (${s.due_today + s.overdue})` } : t))} value={view} onChange={setView} />
      {meta.error && <ErrorNote error={meta.error} onRetry={meta.reload} />}

      {view === 'numbers' ? <Numbers /> : view === 'today' ? (
        <section className="panel flush">
          {today.error && <ErrorNote error={today.error} onRetry={today.reload} />}
          {!today.data ? <Skeleton height={120} /> : today.data.length === 0 ? (
            <Empty title="Nobody to follow up today">When you log a call, pick the next follow-up date and the lead comes back here on that day.</Empty>
          ) : (
            <ul style={{ listStyle: 'none', margin: 0, padding: 0 }}>
              {today.data.map((l) => (
                <li key={l.id} className="row-between" style={{ padding: '12px 20px', borderTop: '1px solid var(--line)', gap: 12 }}>
                  <button type="button" className="quiet" style={{ justifyContent: 'flex-start', textAlign: 'left', flex: '1 1 220px', border: 0, background: 'none', padding: 0, minHeight: 0 }} onClick={() => setOpenId(l.id)}>
                    <Person name={l.full_name} sub={[SOURCE_LABEL[l.source], l.interest].filter(Boolean).join(' · ')} />
                  </button>
                  <FollowUp l={l} />
                  <span className="row" style={{ gap: 8 }}>
                    {l.tel && <a className="btn secondary small" href={l.tel}>Call</a>}
                    {l.whatsapp_url && <a className="btn secondary small" href={l.whatsapp_url} target="_blank" rel="noreferrer">WhatsApp</a>}
                    <button type="button" className="small" onClick={() => setOpenId(l.id)}>Log</button>
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>
      ) : (
        <section className="panel flush">
          <div className="panel-pad row-between">
            <div className="row" style={{ gap: 10, flexWrap: 'wrap' }}>
              <input type="search" placeholder="Search by name or phone" value={q} onChange={(e) => setQ(e.target.value)} style={{ maxWidth: 280 }} aria-label="Search leads" />
              <select value={source} onChange={(e) => setSource(e.target.value)} aria-label="Source" style={{ maxWidth: 190 }}>
                <option value="">All sources</option>
                {Object.entries(SOURCE_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
              <label className="check small"><input type="checkbox" checked={mine} onChange={(e) => setMine(e.target.checked)} />Mine only</label>
            </div>
            {list.data && <span className="small muted">{plural(list.data.total, 'lead')}</span>}
          </div>
          {list.error && <ErrorNote error={list.error} onRetry={list.reload} />}
          {!list.data ? <Skeleton height={160} /> : list.data.items.length === 0 ? (
            <Empty title="No leads here">{term || source || mine ? 'Nothing matches those filters.' : 'Add the next person who enquires, or share the enquiry link so they can add themselves.'}</Empty>
          ) : (
            <div className="table-wrap">
              <table>
                <thead><tr><th>Name</th><th>Source</th><th>Stage</th><th>Follow-up</th><th>With</th></tr></thead>
                <tbody>
                  {list.data.items.map((l) => (
                    <tr key={l.id} onClick={() => setOpenId(l.id)} style={{ cursor: 'pointer' }}>
                      <td><Person name={l.full_name} sub={`${l.phone}${l.interest ? ` · ${l.interest}` : ''}`} /></td>
                      <td className="small">{SOURCE_LABEL[l.source]}{l.from_form && <span className="badge orchid" style={{ marginLeft: 6 }}>Form</span>}</td>
                      <td><span className={`badge ${STAGE_TONE[l.stage]}`}>{l.stage_label}{l.lost_reason ? `: ${REASON_LABEL[l.lost_reason]}` : ''}</span></td>
                      <td><FollowUp l={l} /></td>
                      <td className="small muted">{l.assigned_name || 'Nobody yet'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {list.data && list.data.total > list.data.page_size && (
            <div className="panel-pad row-between">
              <button type="button" className="secondary small" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button>
              <span className="small muted">Page {page} of {Math.ceil(list.data.total / list.data.page_size)}</span>
              <button type="button" className="secondary small" disabled={page * list.data.page_size >= list.data.total} onClick={() => setPage(page + 1)}>Next</button>
            </div>
          )}
        </section>
      )}

      {openId && meta.data && <LeadModal id={openId} meta={meta.data} owner={owner} onClose={() => setOpenId(null)} onChanged={refresh} />}
      {adding && meta.data && <AddLead meta={meta.data} onClose={() => setAdding(false)} onOpen={(id) => { setAdding(false); setOpenId(id); }} onAdded={() => { setAdding(false); refresh(); }} />}
      {sharing && <EnquiryLink onClose={() => setSharing(false)} />}
    </>
  );
}

/* ---------------------------------------------------------------- add a lead */
function AddLead({ meta, onClose, onAdded, onOpen }) {
  const toast = useToast();
  const { me } = useAuth();
  const [f, setF] = useState({ full_name: '', phone: '', source: 'walk_in', interest: '', notes: '', next_follow_up: inDays(0), assigned_to: me.id });
  const [busy, setBusy] = useState(false);
  const [known, setKnown] = useState(null);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });

  // Warn about a duplicate as soon as the number is complete, before anyone fills in the rest.
  useEffect(() => {
    const digits = f.phone.replace(/\D/g, '');
    if (digits.length < 10) { setKnown(null); return undefined; }
    let live = true;
    api.post('/gym/leads/check', { phone: f.phone }).then((r) => live && setKnown(r)).catch(() => live && setKnown(null));
    return () => { live = false; };
  }, [f.phone]);

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    try {
      await api.post('/gym/leads', { ...f, assigned_to: f.assigned_to || null, next_follow_up: f.next_follow_up || null });
      toast('Lead added');
      onAdded();
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      setBusy(false);
    }
  }
  const blocked = Boolean(known && (known.lead || known.member));

  return (
    <Modal title="Add a lead" subtitle="Someone who asked about joining. Note them down so nobody gets forgotten." onClose={onClose} narrow>
      <form className="stack" onSubmit={submit}>
        <label className="field">Name<input value={f.full_name} onChange={set('full_name')} required maxLength={100} autoFocus /></label>
        <label className="field">Mobile number<span className="phone-field"><span className="prefix">+91</span><input type="tel" inputMode="numeric" value={f.phone} onChange={set('phone')} required /></span></label>
        {known?.lead && (
          <div className="alert warn" role="status"><span className="grow">{known.lead.full_name} is already a lead ({known.lead.stage_label}).</span>
            <button type="button" className="small secondary" onClick={() => onOpen(known.lead.id)}>Open lead</button></div>
        )}
        {known?.member && <div className="alert warn" role="status">This number already belongs to member {known.member.member_code} ({known.member.full_name}).</div>}
        <div className="form-grid">
          <label className="field">Where from?<select value={f.source} onChange={set('source')}>{Object.entries(SOURCE_LABEL).filter(([k]) => k !== 'enquiry_form').map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
          <label className="field">Looking for <span className="hint">Optional</span><input value={f.interest} onChange={set('interest')} maxLength={80} list="lead-interests-add" /></label>
          <label className="field">Follow up on<input type="date" min={inDays(0)} value={f.next_follow_up} onChange={set('next_follow_up')} /></label>
          <label className="field">Assigned to<select value={f.assigned_to} onChange={set('assigned_to')}><option value="">Nobody yet</option>{meta.staff.map((s) => <option key={s.id} value={s.id}>{s.full_name}</option>)}</select></label>
        </div>
        <datalist id="lead-interests-add">{meta.interests.map((i) => <option key={i} value={i} />)}</datalist>
        <label className="field">Notes <span className="hint">Optional</span><textarea rows={2} maxLength={1000} value={f.notes} onChange={set('notes')} /></label>
        <div className="form-actions"><button type="button" className="ghost" onClick={onClose}>Cancel</button><button disabled={busy || blocked}>{busy ? 'Adding…' : 'Add lead'}</button></div>
      </form>
    </Modal>
  );
}

/* ---------------------------------------------------------------- the public form's link and QR */
function EnquiryLink({ onClose }) {
  const toast = useToast();
  const s = useApi('/gym/settings');
  const [channel, setChannel] = useState('');
  const [qr, setQr] = useState(null);
  const base = s.data?.enquiry_link;
  const link = base ? (channel ? `${base}?src=${channel}` : base) : '';
  useEffect(() => {
    if (!link) return;
    QRCode.toDataURL(link, { width: 440, margin: 2, color: { dark: '#151217', light: '#ffffff' } }).then(setQr).catch(() => setQr(null));
  }, [link]);
  const msg = s.data ? `Want to join ${s.data.name}? Leave your number and we'll get back to you: ${link}` : '';

  return (
    <Modal title="Enquiry link and QR" subtitle="Anyone who opens it can leave their name and number. It lands here as a new lead." onClose={onClose} narrow>
      {!s.data ? (s.error ? <ErrorNote error={s.error} onRetry={s.reload} /> : <Skeleton height={200} />) : (
        <div className="stack">
          <div className="stack-sm">
            <span className="small" style={{ color: 'var(--text-2)', fontWeight: 500 }}>Where will you put it?</span>
            <div className="chips">{LINK_CHANNELS.map((c) => <button type="button" key={c.key} className="chip" aria-pressed={channel === c.key} onClick={() => setChannel(c.key)}>{c.label}</button>)}</div>
            <span className="small muted">Use a different link for each place. The Numbers tab then shows which one brings people in.</span>
          </div>
          <div className="row">
            <input readOnly value={link} onFocus={(e) => e.target.select()} className="grow" style={{ flex: 1 }} aria-label="Enquiry link" />
            <button type="button" className="secondary" onClick={() => navigator.clipboard.writeText(link).then(() => toast('Link copied'))}>Copy</button>
          </div>
          <div className="row"><a className="btn secondary" href={`https://wa.me/?text=${encodeURIComponent(msg)}`} target="_blank" rel="noreferrer">Share on WhatsApp</a></div>
          {qr && (
            <div className="row" style={{ alignItems: 'flex-end' }}>
              <img src={qr} alt={`QR code for ${link}`} width={220} height={220} style={{ borderRadius: 14, background: '#fff' }} />
              <a className="btn secondary small" href={qr} download={`${s.data.code}-enquiry${channel ? `-${channel}` : ''}-qr.png`}>Download QR</a>
            </div>
          )}
          <p className="small muted">People who fill the form tick a box agreeing to be contacted. Their number is stored encrypted, like a member's.</p>
        </div>
      )}
    </Modal>
  );
}

/* ---------------------------------------------------------------- the owner's numbers */
function Numbers() {
  const [days, setDays] = useState(30);
  const st = useApi(`/gym/leads/stats?days=${days}`);
  const d = st.data;
  return (
    <>
      <div className="row" style={{ gap: 8 }}>
        {[7, 30, 90, 365].map((n) => <button type="button" key={n} className="chip" aria-pressed={days === n} onClick={() => setDays(n)}>{n === 365 ? 'This year' : `${n} days`}</button>)}
      </div>
      {st.error && <ErrorNote error={st.error} onRetry={st.reload} />}
      {!d ? <Skeleton height={160} /> : (
        <>
          <div className="kpi-strip">
            <div className="kpi"><span className="label">Enquiries</span><span className="value">{d.leads}</span><span className="sub">Last {d.days} days</span></div>
            <div className="kpi"><span className="label">Joined</span><span className="value">{d.joined}</span><span className="sub">{d.avg_days_to_join !== null ? `Took ${d.avg_days_to_join} days on average` : 'Of those enquiries'}</span></div>
            <div className="kpi"><span className="label">Conversion</span><span className="value">{d.conversion_pct}%</span><span className="sub">Enquiries who joined</span></div>
            <div className="kpi"><span className="label">Still open</span><span className="value">{d.open_now}</span><span className="sub">Being followed up</span></div>
          </div>
          <section className="panel flush">
            <div className="panel-pad"><h3>Which source works</h3></div>
            {d.by_source.length === 0 ? <Empty title="No enquiries in this period" /> : (
              <div className="table-wrap"><table>
                <thead><tr><th>Source</th><th className="right">Enquiries</th><th className="right">Joined</th><th className="right">Conversion</th></tr></thead>
                <tbody>{d.by_source.map((r) => <tr key={r.source}><td>{SOURCE_LABEL[r.source]}</td><td className="right">{r.leads}</td><td className="right">{r.joined}</td><td className="right">{r.pct}%</td></tr>)}</tbody>
              </table></div>
            )}
          </section>
          {d.lost_reasons.length > 0 && (
            <section className="panel stack">
              <h3>Why people didn't join</h3>
              <ul className="stack-sm" style={{ listStyle: 'none', margin: 0, padding: 0 }}>
                {d.lost_reasons.map((r) => <li key={r.reason} className="row-between small"><span>{REASON_LABEL[r.reason]}</span><strong>{r.count}</strong></li>)}
              </ul>
            </section>
          )}
        </>
      )}
    </>
  );
}
