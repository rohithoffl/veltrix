import { useEffect, useState } from 'react';
import { DeleteButton, Empty, Modal, Segmented, Skeleton, useToast } from '../../components/ui';
import { api } from '../../lib/api';
import { date, rupees } from '../../lib/format';
import { useApi } from '../../lib/useApi';
import { useAuth } from '../../lib/auth';

const blankPlan = {
  name: '', kind: 'membership', duration_unit: 'months', duration_value: 1, bonus_months: 0, bonus_days: 0,
  price_inr: '', benefits: [], description: '', active: true, sort: 0, activity: '', sessions: '', gst_rate: '',
};
const KIND = { membership: 'Membership', pt: 'Personal training (add-on)', activity: 'Class or activity (add-on)' };

const PERIODS = [
  { value: 'package', label: 'In total' }, { value: 'month', label: 'Per month' },
  { value: 'week', label: 'Per week' }, { value: 'day', label: 'Per day' },
];

/**
 * Which facilities (steam, sauna...) a package includes and the allowance for each. `rows` is the editable state:
 * { [facility_id]: { on, unlimited, count, period, window } }. Saved separately, after the package itself.
 */
function IncludedFacilities({ facilities, rows, setRows }) {
  if (!facilities.length) return <p className="small muted">Add facilities such as Steam under Settings, Facilities, then include them here.</p>;
  const set = (id, patch) => setRows({ ...rows, [id]: { ...rows[id], ...patch } });
  return (
    <div className="stack-sm">
      {facilities.map((f) => {
        const r = rows[f.id] || { on: false, unlimited: false, count: 15, period: 'package', window: '' };
        return (
          <div key={f.id} className="panel stack-sm" style={{ background: 'var(--bg-deep)' }}>
            <label className="check"><input type="checkbox" checked={r.on} onChange={(e) => set(f.id, { ...r, on: e.target.checked })} /><strong>{f.name}</strong>{!f.active && <span className="badge">Off</span>}</label>
            {r.on && (
              <>
                <label className="check"><input type="checkbox" checked={r.unlimited} onChange={(e) => set(f.id, { unlimited: e.target.checked, window: '' })} />Unlimited visits</label>
                {!r.unlimited && (
                  <div className="form-grid">
                    <label className="field">Visits<input type="number" min="1" max="1000" value={r.count} onChange={(e) => set(f.id, { count: e.target.value })} required /></label>
                    <label className="field">Counted
                      <select value={r.period} onChange={(e) => set(f.id, { period: e.target.value })}>{PERIODS.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}</select>
                    </label>
                    <label className="field">Use within (days) <span className="hint">Optional, from the first visit</span>
                      <input type="number" min="1" max="3660" value={r.window} placeholder="No limit" onChange={(e) => set(f.id, { window: e.target.value })} /></label>
                  </div>
                )}
              </>
            )}
          </div>
        );
      })}
    </div>
  );
}

export function Plans() {
  const plans = useApi('/gym/plans?include_inactive=true');
  const toast = useToast();
  const { me } = useAuth();
  const facilitiesOn = (me.features || []).includes('facilities');
  const facilities = useApi(facilitiesOn ? '/gym/facilities' : null);
  const [edit, setEdit] = useState(null);
  const [rows, setRows] = useState({});

  // When a package is opened, turn what it includes into editable rows.
  useEffect(() => {
    const next = {};
    for (const f of (edit?.facilities || [])) {
      next[f.facility_id] = { on: true, unlimited: f.count === null, count: f.count ?? 15, period: f.period, window: f.window_days ?? '' };
    }
    setRows(next);
  }, [edit === null, edit?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  async function save(e) {
    e.preventDefault();
    const body = {
      name: edit.name, kind: edit.kind, duration_unit: edit.duration_unit, duration_value: Number(edit.duration_value),
      bonus_months: Number(edit.bonus_months || 0), bonus_days: Number(edit.bonus_days || 0), price_inr: Number(edit.price_inr),
      benefits: edit.benefits.filter((b) => b.trim()), description: edit.description, active: edit.active, sort: Number(edit.sort || 0),
      activity: edit.kind === 'activity' ? edit.activity.trim() : '',
      sessions: edit.kind === 'pt' && edit.sessions !== '' && edit.sessions !== null ? Number(edit.sessions) : null,
      gst_rate: edit.gst_rate === '' || edit.gst_rate === null ? null : Number(edit.gst_rate),
    };
    try {
      let planId = edit.id;
      if (planId) await api.put(`/gym/plans/${planId}`, body);
      else planId = (await api.post('/gym/plans', body)).id;
      if (facilitiesOn && facilities.data) {
        const items = facilities.data.filter((f) => rows[f.id]?.on).map((f) => {
          const r = rows[f.id];
          return { facility_id: f.id, count: r.unlimited ? null : Number(r.count), period: r.unlimited ? 'package' : r.period, window_days: r.unlimited || r.window === '' ? null : Number(r.window) };
        });
        // Only touch the facility list when it changed, or the package has some, so a plain edit never wipes it.
        if (items.length || (edit.facilities || []).length) await api.put(`/gym/facilities/plans/${planId}`, { items });
      }
      toast('Package saved');
      setEdit(null);
      plans.reload();
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  const perMonth = edit && edit.duration_unit === 'months' && edit.price_inr
    ? Math.round(Number(edit.price_inr) / (Number(edit.duration_value) + Number(edit.bonus_months || 0)))
    : null;

  return (
    <section className="panel flush">
      <div className="panel-pad row-between">
        <p className="small muted">Packages members can buy. Free months are added on every purchase. Price changes affect new payments only.</p>
        <button className="small" onClick={() => setEdit({ ...blankPlan })}>Add package</button>
      </div>
      {!plans.data ? <Skeleton height={200} /> : (
        <div className="table-wrap">
          <table>
            <thead><tr><th>Package</th><th>Length</th><th>Free</th><th>Benefits</th><th className="right">Price (with GST)</th><th>GST</th><th>Status</th></tr></thead>
            <tbody>
              {plans.data.map((p) => (
                <tr key={p.id} className="clickable" onClick={() => setEdit({ ...p, benefits: [...p.benefits], activity: p.activity || '', sessions: p.sessions ?? '', gst_rate: p.gst_rate ?? '' })}>
                  <td>{p.name}<span className="tiny faint" style={{ display: 'block' }}>{p.kind === 'activity' ? p.activity : KIND[p.kind]}{p.sessions ? `, ${p.sessions} sessions` : ''}</span></td>
                  <td className="nowrap">{p.length}</td>
                  <td>{p.bonus ? <span className="badge good">+{p.bonus.replace(' free', '')}</span> : <span className="faint">—</span>}</td>
                  <td className="muted small">{[...(p.facilities || []).map((f) => `${f.name} (${f.rule})`), ...p.benefits].join(', ') || '—'}</td>
                  <td className="right num">{rupees(p.price_inr)}</td>
                  <td className="muted small nowrap">{p.effective_gst_rate ? `${p.effective_gst_rate}%` : 'none'}</td>
                  <td>{p.active ? <span className="badge good">On sale</span> : <span className="badge">Hidden</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {edit && (
        <Modal title={edit.id ? `Edit ${edit.name}` : 'New package'} subtitle="For example: 12 months + 2 months free, or 9 months + 1 month free." narrow onClose={() => setEdit(null)}>
          <form className="stack" onSubmit={save}>
            <label className="field">Name<input value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} placeholder="Annual + 2 months free" required maxLength={80} /></label>
            <div className="form-grid">
              <label className="field">Type
                <select value={edit.kind} onChange={(e) => setEdit({ ...edit, kind: e.target.value })}>
                  {Object.entries(KIND).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                </select>
              </label>
              <label className="field">Price (₹) <span className="hint">What the member pays, GST included</span><input type="number" min="0" value={edit.price_inr} onChange={(e) => setEdit({ ...edit, price_inr: e.target.value })} required /></label>
            </div>
            {edit.kind === 'activity' && (
              <label className="field">Activity name <span className="hint">e.g. Zumba, Swimming, Kickboxing, MMA</span>
                <input value={edit.activity} onChange={(e) => setEdit({ ...edit, activity: e.target.value })} required maxLength={40} /></label>
            )}
            <div className="form-grid">
              {edit.kind === 'pt' && (
                <label className="field">Sessions included <span className="hint">One-to-one sessions. Empty = not counted</span>
                  <input type="number" min="1" max="400" value={edit.sessions} onChange={(e) => setEdit({ ...edit, sessions: e.target.value })} /></label>
              )}
              <label className="field">GST on this package (%) <span className="hint">Empty = the gym's default rate</span>
                <input type="number" min="0" max="28" step="0.01" value={edit.gst_rate} onChange={(e) => setEdit({ ...edit, gst_rate: e.target.value })} /></label>
            </div>
            {edit.kind !== 'membership' && <p className="small muted">This is an add-on: a member needs an active membership before they can buy it.</p>}
            <div className="stack-sm">
              <span className="small" style={{ color: 'var(--text-2)', fontWeight: 500 }}>Length</span>
              <div className="row">
                <input type="number" min="1" max={edit.duration_unit === 'months' ? 36 : 1100} value={edit.duration_value}
                  onChange={(e) => setEdit({ ...edit, duration_value: e.target.value })} required style={{ width: 100 }} aria-label="Length" />
                <Segmented label="Length unit" value={edit.duration_unit} onChange={(u) => setEdit({ ...edit, duration_unit: u })}
                  options={[{ value: 'months', label: 'Months' }, { value: 'days', label: 'Days' }]} />
              </div>
            </div>
            <div className="form-grid">
              <label className="field">Free months <span className="hint">Added on top</span>
                <input type="number" min="0" max="24" value={edit.bonus_months} onChange={(e) => setEdit({ ...edit, bonus_months: e.target.value })} /></label>
              <label className="field">Free days
                <input type="number" min="0" max="365" value={edit.bonus_days} onChange={(e) => setEdit({ ...edit, bonus_days: e.target.value })} /></label>
            </div>
            {perMonth !== null && <p className="small muted">Works out to {rupees(perMonth)} a month including the free months.</p>}
            <div className="stack-sm">
              <span className="small" style={{ color: 'var(--text-2)', fontWeight: 500 }}>Benefits <span className="faint">(shown to members, up to 8)</span></span>
              {edit.benefits.map((b, i) => (
                <div className="row" key={i} style={{ flexWrap: 'nowrap' }}>
                  <input value={b} maxLength={80} aria-label={`Benefit ${i + 1}`} onChange={(e) => setEdit({ ...edit, benefits: edit.benefits.map((x, j) => (j === i ? e.target.value : x)) })} />
                  <button type="button" className="quiet small" onClick={() => setEdit({ ...edit, benefits: edit.benefits.filter((_, j) => j !== i) })} aria-label="Remove benefit">✕</button>
                </div>
              ))}
              {edit.benefits.length < 8 && (
                <button type="button" className="ghost small" style={{ alignSelf: 'flex-start' }} onClick={() => setEdit({ ...edit, benefits: [...edit.benefits, ''] })}>Add a benefit</button>
              )}
            </div>
            {facilitiesOn && facilities.data && (
              <div className="stack-sm">
                <span className="small" style={{ color: 'var(--text-2)', fontWeight: 500 }}>Facilities included <span className="faint">(steam, sauna and so on, tracked at the desk)</span></span>
                <IncludedFacilities facilities={facilities.data} rows={rows} setRows={setRows} />
              </div>
            )}
            <label className="check"><input type="checkbox" checked={edit.active} onChange={(e) => setEdit({ ...edit, active: e.target.checked })} />On sale</label>
            <div className="form-actions">{edit.id && <span className="delete-slot"><DeleteButton path={`/gym/plans/${edit.id}`} what="this package" onDone={() => { setEdit(null); plans.reload(); }} /></span>}<button type="button" className="ghost" onClick={() => setEdit(null)}>Cancel</button><button>Save package</button></div>
          </form>
        </Modal>
      )}
    </section>
  );
}

const KIND_LABEL = { bonus_months: 'Extra months free', bonus_days: 'Extra days free', percent_off: 'Percentage off', flat_off: 'Amount off (₹)' };
const STATE = { live: ['Live', 'good'], scheduled: ['Starts later', 'orchid'], ended: ['Ended', ''], paused: ['Paused', ''] };
const blankOffer = { name: '', description: '', kind: 'bonus_months', value: 1, plan_ids: [], valid_from: '', valid_until: '', active: true };

export function Offers() {
  const offers = useApi('/gym/offers');
  const plans = useApi('/gym/plans?include_inactive=true');
  const toast = useToast();
  const [edit, setEdit] = useState(null);

  async function save(e) {
    e.preventDefault();
    const body = { ...edit, value: Number(edit.value), valid_from: edit.valid_from || null, valid_until: edit.valid_until || null };
    delete body.id;
    try {
      if (edit.id) await api.put(`/gym/offers/${edit.id}`, body);
      else await api.post('/gym/offers', body);
      toast('Offer saved');
      setEdit(null);
      offers.reload();
    } catch (err) {
      toast(err.message, 'error');
    }
  }
  const togglePlan = (id) => setEdit({ ...edit, plan_ids: edit.plan_ids.includes(id) ? edit.plan_ids.filter((x) => x !== id) : [...edit.plan_ids, id] });
  const planName = (id) => plans.data?.find((p) => p.id === id)?.name || 'a removed package';

  return (
    <section className="panel flush">
      <div className="panel-pad row-between">
        <p className="small muted">Time-limited promotions, like a Diwali month free or a student discount. One offer per payment, chosen at the desk or by the member when paying online.</p>
        <button className="small" onClick={() => setEdit({ ...blankOffer })}>Add offer</button>
      </div>
      {!offers.data ? <Skeleton height={160} /> : offers.data.length === 0 ? (
        <Empty title="No offers yet">Add one before a festival or a slow month.</Empty>
      ) : (
        <div className="table-wrap">
          <table>
            <thead><tr><th>Offer</th><th>Gives</th><th>On</th><th>Runs</th><th className="right">Used</th><th>Status</th></tr></thead>
            <tbody>
              {offers.data.map((o) => {
                const [label, tone] = STATE[o.state];
                return (
                  <tr key={o.id} className="clickable" onClick={() => setEdit({ ...o, valid_from: o.valid_from || '', valid_until: o.valid_until || '' })}>
                    <td>{o.name}{o.description && <span className="tiny faint" style={{ display: 'block' }}>{o.description}</span>}</td>
                    <td className="nowrap">{o.label}</td>
                    <td className="muted small">{o.plan_ids.length ? o.plan_ids.map(planName).join(', ') : 'All memberships'}</td>
                    <td className="nowrap small">{o.valid_from ? date(o.valid_from) : 'Now'} to {o.valid_until ? date(o.valid_until) : 'no end date'}</td>
                    <td className="right num">{o.times_used}</td>
                    <td><span className={`badge ${tone}`}>{label}</span></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {edit && (
        <Modal title={edit.id ? `Edit ${edit.name}` : 'New offer'} narrow onClose={() => setEdit(null)}>
          <form className="stack" onSubmit={save}>
            <label className="field">Name<input value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} placeholder="Diwali offer" required minLength={2} maxLength={60} /></label>
            <label className="field">Note for members <span className="hint">Optional</span>
              <input value={edit.description} onChange={(e) => setEdit({ ...edit, description: e.target.value })} placeholder="Join or renew before 15 Nov" maxLength={300} /></label>
            <div className="form-grid">
              <label className="field">Gives
                <select value={edit.kind} onChange={(e) => setEdit({ ...edit, kind: e.target.value })}>
                  {Object.entries(KIND_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                </select>
              </label>
              <label className="field">{edit.kind === 'percent_off' ? 'Percent' : edit.kind === 'flat_off' ? 'Rupees' : edit.kind === 'bonus_days' ? 'Days' : 'Months'}
                <input type="number" min="1" max={edit.kind === 'percent_off' ? 90 : 100000} value={edit.value} onChange={(e) => setEdit({ ...edit, value: e.target.value })} required /></label>
            </div>
            <div className="form-grid">
              <label className="field">Starts <span className="hint">Empty = now</span><input type="date" value={edit.valid_from} onChange={(e) => setEdit({ ...edit, valid_from: e.target.value })} /></label>
              <label className="field">Ends <span className="hint">Empty = until you pause it</span><input type="date" value={edit.valid_until} min={edit.valid_from || undefined} onChange={(e) => setEdit({ ...edit, valid_until: e.target.value })} /></label>
            </div>
            <div className="stack-sm">
              <span className="small" style={{ color: 'var(--text-2)', fontWeight: 500 }}>Packages <span className="faint">(none ticked = every membership package)</span></span>
              <div className="chips">
                {(plans.data || []).map((p) => (
                  <button type="button" key={p.id} className="chip" aria-pressed={edit.plan_ids.includes(p.id)} onClick={() => togglePlan(p.id)}>{p.name}</button>
                ))}
              </div>
            </div>
            <label className="check"><input type="checkbox" checked={edit.active} onChange={(e) => setEdit({ ...edit, active: e.target.checked })} />Active</label>
            <div className="form-actions">{edit.id && <span className="delete-slot"><DeleteButton path={`/gym/offers/${edit.id}`} what="this offer" onDone={() => { setEdit(null); offers.reload(); }} /></span>}<button type="button" className="ghost" onClick={() => setEdit(null)}>Cancel</button><button>Save offer</button></div>
          </form>
        </Modal>
      )}
    </section>
  );
}
