import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { AddMemberModal } from './AddMember';
import { Icon } from './Icon';
import { DeleteButton, ErrorNote, Modal, Segmented, Skeleton, useToast } from './ui';
import { api } from '../lib/api';
import { ago, date, dateTime } from '../lib/format';
import { KIND_LABEL, REASON_LABEL, SOURCE_LABEL, STAGE_TONE, inDays } from '../lib/leads';
import { useApi } from '../lib/useApi';

const spaced = (p) => (p ? p.replace(/(\d{5})(\d{5})/, '$1 $2') : '');
const followChoices = () => [['keep', 'Keep as is'], [inDays(1), 'Tomorrow'], [inDays(3), 'In 3 days'], [inDays(7), 'In a week'], ['none', 'No follow-up needed']];

/** One lead: contact buttons, log a call or message with the next follow-up, change the stage, add as member. */
export function LeadModal({ id, meta, owner, onClose, onChanged }) {
  const toast = useToast();
  const navigate = useNavigate();
  const lead = useApi(`/gym/leads/${id}`);
  const d = lead.data;
  const [kind, setKind] = useState('call');
  const [note, setNote] = useState('');
  const [follow, setFollow] = useState(inDays(1));
  const [pickDate, setPickDate] = useState('');
  const [busy, setBusy] = useState(false);
  const [lost, setLost] = useState(false);
  const [reason, setReason] = useState('');
  const [editing, setEditing] = useState(false);
  const [adding, setAdding] = useState(false);

  useEffect(() => { setFollow(kind === 'note' ? 'keep' : inDays(1)); setPickDate(''); }, [kind]);

  const changed = () => { lead.reload(true); onChanged?.(); };
  async function run(fn, okText) {
    setBusy(true);
    try {
      await fn();
      if (okText) toast(okText);
      changed();
      return true;
    } catch (err) {
      toast(err.message, 'error');
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function saveLog(e) {
    e.preventDefault();
    const body = { kind, note };
    const chosen = pickDate || follow;
    if (chosen === 'none') body.next_follow_up = null;
    else if (chosen !== 'keep') body.next_follow_up = chosen;
    if (await run(() => api.post(`/gym/leads/${id}/log`, body), 'Saved')) setNote('');
  }

  const setStage = (stage) => run(() => api.post(`/gym/leads/${id}/stage`, { stage }), 'Stage updated');
  async function markLost() {
    if (await run(() => api.post(`/gym/leads/${id}/stage`, { stage: 'lost', lost_reason: reason }), 'Marked as lost')) setLost(false);
  }

  if (!d) {
    return <Modal title="Lead" onClose={onClose}>{lead.error ? <ErrorNote error={lead.error} onRetry={lead.reload} /> : <Skeleton height={200} />}</Modal>;
  }
  const open = meta.open_stages.includes(d.stage);
  const sub = [SOURCE_LABEL[d.source] || d.source, d.interest, d.created_at && `added ${ago(d.created_at)}`].filter(Boolean).join(' · ');

  return (
    <>
      <Modal title={d.full_name} subtitle={sub} onClose={onClose}>
        <div className="stack-lg">
          <div className="row" style={{ gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
            <span className={`badge ${STAGE_TONE[d.stage]}`}>{d.stage_label}{d.lost_reason ? `: ${REASON_LABEL[d.lost_reason]}` : ''}</span>
            {d.overdue && <span className="badge bad">Follow-up overdue</span>}
            {d.due_today && <span className="badge warn">Follow up today</span>}
            {d.next_follow_up && !d.overdue && !d.due_today && <span className="small muted">Follow up {date(d.next_follow_up, { day: 'numeric', month: 'short' })}</span>}
            {d.assigned_name && <span className="small muted">With {d.assigned_name}</span>}
          </div>

          <div className="row" style={{ gap: 10, flexWrap: 'wrap', alignItems: 'center' }}>
            <strong style={{ fontSize: 18 }}>+91 {spaced(d.phone)}</strong>
            {d.tel && <a className="btn secondary small" href={d.tel}>Call</a>}
            {d.whatsapp_url && <a className="btn secondary small" href={d.whatsapp_url} target="_blank" rel="noreferrer"><Icon name="whatsapp" size={16} className="" /> WhatsApp</a>}
            <button type="button" className="quiet small" onClick={() => setEditing((v) => !v)}>{editing ? 'Close edit' : 'Edit details'}</button>
          </div>
          {d.notes && <p className="small" style={{ margin: 0 }}>{d.notes}</p>}
          {d.consented && <p className="tiny muted" style={{ margin: 0 }}>They agreed to be contacted when they filled the enquiry form.</p>}

          {editing && <EditLead d={d} meta={meta} onSaved={() => { setEditing(false); changed(); }} />}

          {d.member && (
            <div className="alert ok">
              <span className="grow">Joined as member {d.member.member_code}{d.converted_at ? ` on ${date(d.converted_at)}` : ''}.</span>
              <button type="button" className="small secondary" onClick={() => navigate(`/members/${d.member.id}`)}>Open member</button>
            </div>
          )}

          {d.stage !== 'joined' && (
            <section className="stack">
              <h3>Log a contact</h3>
              <form className="stack" onSubmit={saveLog}>
                <Segmented label="What happened" value={kind} onChange={setKind} options={[
                  { value: 'call', label: 'Call' }, { value: 'whatsapp', label: 'WhatsApp' }, { value: 'visit', label: 'Visited' }, { value: 'note', label: 'Note' },
                ]} />
                <label className="field">{kind === 'note' ? 'Note' : 'What was said'} <span className="hint">{kind === 'note' ? 'Required' : 'Optional'}</span>
                  <textarea rows={2} maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} required={kind === 'note'} />
                </label>
                <div className="stack-sm">
                  <span className="small" style={{ color: 'var(--text-2)', fontWeight: 500 }}>Next follow-up</span>
                  <div className="chips">
                    {followChoices().map(([k, label]) => (
                      <button type="button" key={k} className="chip" aria-pressed={!pickDate && follow === k} onClick={() => { setFollow(k); setPickDate(''); }}>{label}</button>
                    ))}
                    <input type="date" min={inDays(0)} value={pickDate} onChange={(e) => setPickDate(e.target.value)} aria-label="Pick a date" style={{ width: 160 }} />
                  </div>
                </div>
                <div className="form-actions"><button disabled={busy}>{busy ? 'Saving…' : 'Save'}</button></div>
              </form>
            </section>
          )}

          {d.stage !== 'joined' && (
            <section className="stack">
              <h3>Stage</h3>
              <div className="chips">
                {meta.stages.filter((s) => meta.open_stages.includes(s.key)).map((s) => (
                  <button type="button" key={s.key} className="chip" aria-pressed={d.stage === s.key} disabled={busy} onClick={() => d.stage !== s.key && setStage(s.key)}>{s.label}</button>
                ))}
                <button type="button" className="chip" aria-pressed={d.stage === 'lost'} onClick={() => setLost(true)}>Lost</button>
              </div>
              {lost && (
                <div className="stack-sm panel" style={{ padding: 14 }}>
                  <span className="small">Why didn't they join?</span>
                  <div className="chips">
                    {meta.lost_reasons.map((r) => (
                      <button type="button" key={r} className="chip" aria-pressed={reason === r} onClick={() => setReason(r)}>{REASON_LABEL[r]}</button>
                    ))}
                  </div>
                  <div className="form-actions">
                    <button type="button" className="ghost small" onClick={() => setLost(false)}>Cancel</button>
                    <button type="button" className="danger small" disabled={!reason || busy} onClick={markLost}>Mark as lost</button>
                  </div>
                </div>
              )}
              <div className="form-actions" style={{ justifyContent: 'flex-start' }}>
                <button type="button" onClick={() => setAdding(true)}><Icon name="plus" size={18} className="" /> Add as member</button>
              </div>
            </section>
          )}

          <section className="stack">
            <h3>History</h3>
            <ul className="stack-sm" style={{ listStyle: 'none', margin: 0, padding: 0 }}>
              {d.events.map((e) => (
                <li key={e.id} className="small" style={{ display: 'grid', gridTemplateColumns: '110px 1fr', gap: 10 }}>
                  <span className="muted">{dateTime(e.created_at)}</span>
                  <span><strong>{KIND_LABEL[e.kind] || e.kind}</strong>{e.kind === 'stage' && e.to_stage ? `: ${e.from_stage ? `${e.from_stage.replace('_', ' ')} to ` : ''}${e.to_stage.replace('_', ' ')}` : ''}
                    {e.body ? ` · ${e.body}` : ''}{e.actor ? <span className="muted"> · {e.actor}</span> : null}</span>
                </li>
              ))}
            </ul>
          </section>

          {owner && <div className="form-actions" style={{ justifyContent: 'flex-start' }}><DeleteButton path={`/gym/leads/${id}`} what="lead" small onDone={() => { onChanged?.(); onClose(); }} /></div>}
        </div>
      </Modal>
      {adding && (
        <AddMemberModal
          initial={{ full_name: d.full_name, phone: d.phone || '' }}
          onDone={() => changed()}
          onClose={() => { setAdding(false); changed(); }}
        />
      )}
    </>
  );
}

function EditLead({ d, meta, onSaved }) {
  const toast = useToast();
  const [f, setF] = useState({ full_name: d.full_name, phone: d.phone || '', source: d.source, interest: d.interest, notes: d.notes, assigned_to: d.assigned_to || '' });
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  async function save(e) {
    e.preventDefault();
    setBusy(true);
    try {
      const body = { full_name: f.full_name, source: f.source, interest: f.interest, notes: f.notes, assigned_to: f.assigned_to || null };
      if (f.phone.replace(/\D/g, '').slice(-10) !== d.phone) body.phone = f.phone;
      await api.patch(`/gym/leads/${d.id}`, body);
      toast('Saved');
      onSaved();
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      setBusy(false);
    }
  }
  return (
    <form className="stack panel" style={{ padding: 14 }} onSubmit={save}>
      <div className="form-grid">
        <label className="field">Name<input value={f.full_name} onChange={set('full_name')} required maxLength={100} /></label>
        <label className="field">Mobile number<span className="phone-field"><span className="prefix">+91</span><input type="tel" inputMode="numeric" value={f.phone} onChange={set('phone')} required /></span></label>
        <label className="field">Source<select value={f.source} onChange={set('source')}>{Object.entries(SOURCE_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
        <label className="field">Looking for<input value={f.interest} onChange={set('interest')} maxLength={80} list="lead-interests" /></label>
        <label className="field">Assigned to<select value={f.assigned_to} onChange={set('assigned_to')}><option value="">Nobody yet</option>{meta.staff.map((s) => <option key={s.id} value={s.id}>{s.full_name}</option>)}</select></label>
      </div>
      <datalist id="lead-interests">{meta.interests.map((i) => <option key={i} value={i} />)}</datalist>
      <label className="field">Notes<textarea rows={2} maxLength={1000} value={f.notes} onChange={set('notes')} /></label>
      <div className="form-actions"><button disabled={busy}>{busy ? 'Saving…' : 'Save changes'}</button></div>
    </form>
  );
}
