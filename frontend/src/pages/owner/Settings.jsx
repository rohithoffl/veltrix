import { useEffect, useState } from 'react';
import QRCode from 'qrcode';
import { ErrorNote, Modal, PageHead, Person, Skeleton, Tabs, useToast } from '../../components/ui';
import { api } from '../../lib/api';
import { ago, rupees } from '../../lib/format';
import { getPosition } from '../../lib/geo';
import { useApi } from '../../lib/useApi';

export default function Settings() {
  const [tab, setTab] = useState('gym');
  const s = useApi('/gym/settings');
  return (
    <>
      <PageHead title="Settings" sub="Your gym's details, plans, location and team." />
      <Tabs value={tab} onChange={setTab} tabs={[
        { key: 'gym', label: 'Gym and GST' }, { key: 'plans', label: 'Plans and prices' },
        { key: 'location', label: 'Location' }, { key: 'staff', label: 'Team' }, { key: 'join', label: 'Join link' },
      ]} />
      {s.error && <ErrorNote error={s.error} onRetry={s.reload} />}
      {!s.data ? <Skeleton height={300} /> : (
        <>
          {tab === 'gym' && <GymForm s={s} />}
          {tab === 'plans' && <Plans />}
          {tab === 'location' && <Location s={s} />}
          {tab === 'staff' && <Staff />}
          {tab === 'join' && <JoinLink s={s.data} />}
        </>
      )}
    </>
  );
}

function GymForm({ s }) {
  const toast = useToast();
  const [f, setF] = useState(s.data);
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value });
  async function save(e) {
    e.preventDefault();
    setBusy(true);
    try {
      await api.put('/gym/settings', {
        name: f.name, phone: f.phone, address: f.address, gstin: f.gstin, gst_rate: Number(f.gst_rate),
        prices_include_gst: f.prices_include_gst, invoice_prefix: f.invoice_prefix.toUpperCase(), timezone: f.timezone,
        autopilot_plans: f.autopilot_plans,
      });
      toast('Settings saved');
      s.reload();
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      setBusy(false);
    }
  }
  return (
    <form className="panel stack-lg" onSubmit={save}>
      <div className="stack">
        <h3>Business details</h3>
        <p className="small muted">These appear on invoices and on the sign-in screen.</p>
        <div className="form-grid">
          <label className="field">Gym name<input value={f.name} onChange={set('name')} required /></label>
          <label className="field">Phone<input value={f.phone} onChange={set('phone')} /></label>
        </div>
        <label className="field">Address<textarea rows={2} value={f.address} onChange={set('address')} style={{ minHeight: 64 }} /></label>
      </div>
      <div className="stack">
        <h3>GST and invoices</h3>
        <div className="form-grid">
          <label className="field">GSTIN <span className="hint">Leave empty if not registered</span><input value={f.gstin} onChange={(e) => setF({ ...f, gstin: e.target.value.toUpperCase() })} maxLength={15} /></label>
          <label className="field">GST rate (%)<input type="number" min="0" max="28" step="0.5" value={f.gst_rate} onChange={set('gst_rate')} /></label>
          <label className="field">Invoice prefix<input value={f.invoice_prefix} onChange={set('invoice_prefix')} maxLength={8} /></label>
        </div>
        <label className="check"><input type="checkbox" checked={f.prices_include_gst} onChange={set('prices_include_gst')} />Plan prices already include GST</label>
        <p className="small muted">Invoice numbers look like {f.invoice_prefix || 'VX'}/2026-27/0001 and restart each financial year.</p>
      </div>
      <div className="panel row-between" style={{ background: 'var(--bg-deep)' }}>
        <span>
          <strong>Your Veltrix plan: {f.effective_tier === 'pro' ? 'Pro' : 'Free'}</strong>
          <span className="small muted" style={{ display: 'block' }}>
            {f.effective_tier === 'pro'
              ? (f.pro_until ? `Pro until ${new Date(`${f.pro_until}T00:00:00`).toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })}.` : 'All features included.')
              : 'Core gym tools and starter workout plans. Contact the Veltrix team to upgrade to Pro.'}
          </span>
        </span>
        <span className={`badge ${f.effective_tier === 'pro' ? 'orchid' : ''}`}>{f.effective_tier === 'pro' ? 'Pro' : 'Free'}</span>
      </div>
      {f.effective_tier === 'pro' && <div className="stack">
        <h3>Coaching</h3>
        <label className="check"><input type="checkbox" checked={f.autopilot_plans} onChange={set('autopilot_plans')} />
          <span>Send plans automatically when a member has no health flags<br /><span className="small muted">Plans for members who report pain or a health condition always wait for a coach.</span></span>
        </label>
      </div>}
      <div className="form-actions"><button disabled={busy}>{busy ? 'Saving…' : 'Save settings'}</button></div>
    </form>
  );
}

function Plans() {
  const plans = useApi('/gym/plans?include_inactive=true');
  const toast = useToast();
  const [edit, setEdit] = useState(null);
  async function save(e) {
    e.preventDefault();
    const body = { name: edit.name, kind: edit.kind, duration_days: Number(edit.duration_days), price_inr: Number(edit.price_inr), active: edit.active, sort: Number(edit.sort || 0) };
    try {
      if (edit.id) await api.put(`/gym/plans/${edit.id}`, body);
      else await api.post('/gym/plans', body);
      toast('Plan saved');
      setEdit(null);
      plans.reload();
    } catch (err) {
      toast(err.message, 'error');
    }
  }
  return (
    <section className="panel flush">
      <div className="panel-pad row-between">
        <p className="small muted">Changing a price affects new payments only.</p>
        <button className="small" onClick={() => setEdit({ name: '', kind: 'membership', duration_days: 30, price_inr: '', active: true, sort: 0 })}>Add plan</button>
      </div>
      {!plans.data ? <Skeleton height={200} /> : (
        <div className="table-wrap">
          <table>
            <thead><tr><th>Plan</th><th>Type</th><th className="right">Days</th><th className="right">Price</th><th>Status</th></tr></thead>
            <tbody>
              {plans.data.map((p) => (
                <tr key={p.id} className="clickable" onClick={() => setEdit(p)}>
                  <td>{p.name}</td>
                  <td className="muted">{p.kind === 'pt' ? 'Personal training' : 'Membership'}</td>
                  <td className="right num">{p.duration_days}</td>
                  <td className="right num">{rupees(p.price_inr)}</td>
                  <td>{p.active ? <span className="badge good">On sale</span> : <span className="badge">Hidden</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {edit && (
        <Modal title={edit.id ? `Edit ${edit.name}` : 'New plan'} narrow onClose={() => setEdit(null)}>
          <form className="stack" onSubmit={save}>
            <label className="field">Name<input value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} required maxLength={80} /></label>
            <div className="form-grid">
              <label className="field">Type
                <select value={edit.kind} onChange={(e) => setEdit({ ...edit, kind: e.target.value })}>
                  <option value="membership">Membership</option><option value="pt">Personal training</option>
                </select>
              </label>
              <label className="field">Days<input type="number" min="1" max="1100" value={edit.duration_days} onChange={(e) => setEdit({ ...edit, duration_days: e.target.value })} required /></label>
              <label className="field">Price (₹)<input type="number" min="0" value={edit.price_inr} onChange={(e) => setEdit({ ...edit, price_inr: e.target.value })} required /></label>
            </div>
            <label className="check"><input type="checkbox" checked={edit.active} onChange={(e) => setEdit({ ...edit, active: e.target.checked })} />On sale</label>
            <div className="form-actions"><button type="button" className="ghost" onClick={() => setEdit(null)}>Cancel</button><button>Save plan</button></div>
          </form>
        </Modal>
      )}
    </section>
  );
}

function Location({ s }) {
  const toast = useToast();
  const loc = s.data.location;
  const [f, setF] = useState({ name: loc?.name || s.data.name, latitude: loc?.latitude ?? '', longitude: loc?.longitude ?? '', radius_m: loc?.radius_m ?? 60 });
  const [busy, setBusy] = useState(false);
  async function here() {
    setBusy(true);
    try {
      const p = await getPosition();
      setF((x) => ({ ...x, latitude: p.latitude.toFixed(6), longitude: p.longitude.toFixed(6) }));
      toast('Location captured. Save to use it.');
    } catch (e) {
      toast(e.message, 'error');
    } finally {
      setBusy(false);
    }
  }
  async function save(e) {
    e.preventDefault();
    try {
      await api.put('/gym/location', { name: f.name, latitude: Number(f.latitude), longitude: Number(f.longitude), radius_m: Number(f.radius_m) });
      toast('Gym location saved');
      s.reload();
    } catch (err) {
      toast(err.message, 'error');
    }
  }
  return (
    <form className="panel stack" onSubmit={save} style={{ maxWidth: 640 }}>
      <h3>Check-in area</h3>
      <p className="small muted">Members check in and trainers clock in only inside this circle. Stand in the middle of the gym floor and tap "Use my location". Phone GPS can be off by 20 to 50 m indoors, so 60 m or more works best.</p>
      {!loc && <div className="alert warn">No location saved yet, so nobody can check in.</div>}
      <label className="field">Name<input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} required /></label>
      <div className="form-grid">
        <label className="field">Latitude<input value={f.latitude} onChange={(e) => setF({ ...f, latitude: e.target.value })} required inputMode="decimal" /></label>
        <label className="field">Longitude<input value={f.longitude} onChange={(e) => setF({ ...f, longitude: e.target.value })} required inputMode="decimal" /></label>
      </div>
      <label className="field">Radius: {f.radius_m} m<input type="range" min="20" max="300" step="5" value={f.radius_m} onChange={(e) => setF({ ...f, radius_m: e.target.value })} /></label>
      {f.latitude && f.longitude && (
        <a className="small" href={`https://www.google.com/maps?q=${f.latitude},${f.longitude}`} target="_blank" rel="noreferrer">Check this point on Google Maps</a>
      )}
      <div className="form-actions">
        <button type="button" className="secondary" onClick={here} disabled={busy}>{busy ? 'Finding you…' : 'Use my location'}</button>
        <button>Save location</button>
      </div>
    </form>
  );
}

function Staff() {
  const staff = useApi('/staff');
  const toast = useToast();
  const [adding, setAdding] = useState(false);
  const [f, setF] = useState({ full_name: '', email: '', password: '', role: 'trainer' });
  const [secret, setSecret] = useState(null);
  async function add(e) {
    e.preventDefault();
    try {
      await api.post('/staff', f);
      toast(`${f.full_name} can now sign in`);
      setAdding(false);
      setF({ full_name: '', email: '', password: '', role: 'trainer' });
      staff.reload();
    } catch (err) {
      toast(err.message, 'error');
    }
  }
  async function act(fn, ok) {
    try {
      await fn();
      if (ok) toast(ok);
      staff.reload();
    } catch (e) {
      toast(e.message, 'error');
    }
  }
  return (
    <section className="panel flush">
      <div className="panel-pad row-between">
        <p className="small muted">Trainers sign in with email and password, then see their clients and clock in.</p>
        <button className="small" onClick={() => setAdding(true)}>Add trainer or owner</button>
      </div>
      {!staff.data ? <Skeleton height={160} /> : (
        <div className="table-wrap">
          <table>
            <thead><tr><th>Person</th><th>Role</th><th className="right">Clients</th><th>Last sign-in</th><th /></tr></thead>
            <tbody>
              {staff.data.map((p) => (
                <tr key={p.id} style={{ opacity: p.active ? 1 : 0.5 }}>
                  <td><Person name={p.full_name} sub={p.email} /></td>
                  <td>{p.role === 'admin' ? 'Owner' : 'Trainer'} {p.on_shift && <span className="badge live" style={{ marginLeft: 6 }}><span className="pulse-dot" />On shift</span>}</td>
                  <td className="right num">{p.clients}</td>
                  <td className="muted nowrap">{ago(p.last_login_at)}</td>
                  <td className="right nowrap">
                    <button className="quiet small" onClick={() => act(async () => setSecret({ name: p.full_name, password: (await api.post(`/staff/${p.id}/reset-password`)).password }))}>Reset password</button>
                    <button className="quiet small" onClick={() => act(() => api.patch(`/staff/${p.id}`, { active: !p.active }), p.active ? `${p.full_name} deactivated` : `${p.full_name} reactivated`)}>{p.active ? 'Deactivate' : 'Reactivate'}</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {adding && (
        <Modal title="Add a team member" narrow onClose={() => setAdding(false)}>
          <form className="stack" onSubmit={add}>
            <label className="field">Full name<input value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} required /></label>
            <label className="field">Email<input type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} required /></label>
            <label className="field">Temporary password <span className="hint">8 or more characters. Ask them to change it after signing in.</span>
              <input type="text" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} required minLength={8} /></label>
            <label className="field">Role
              <select value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })}><option value="trainer">Trainer</option><option value="admin">Owner (full access)</option></select>
            </label>
            <div className="form-actions"><button type="button" className="ghost" onClick={() => setAdding(false)}>Cancel</button><button>Add</button></div>
          </form>
        </Modal>
      )}
      {secret && (
        <Modal title="Temporary password" subtitle={`For ${secret.name}. Shown only once.`} narrow onClose={() => setSecret(null)}>
          <div className="stack">
            <code style={{ fontSize: 20, padding: 14, background: 'var(--bg-deep)', borderRadius: 12, userSelect: 'all' }}>{secret.password}</code>
            <p className="small muted">They've been signed out everywhere. They can change it from Account after signing in.</p>
            <div className="form-actions"><button onClick={() => setSecret(null)}>Done</button></div>
          </div>
        </Modal>
      )}
    </section>
  );
}

function JoinLink({ s }) {
  const toast = useToast();
  const link = s.join_link;
  const msg = `Join ${s.name} on Veltrix to check in, track your streak and get your training plan: ${link}`;
  const [qr, setQr] = useState(null);
  useEffect(() => {
    QRCode.toDataURL(link, { width: 440, margin: 2, color: { dark: '#151217', light: '#ffffff' } }).then(setQr).catch(() => setQr(null));
  }, [link]);
  return (
    <section className="panel stack" style={{ maxWidth: 640 }}>
      <h3>Let members sign up themselves</h3>
      <p className="small muted">Share this link on WhatsApp or print the QR code at the front desk. Members create an account with their mobile number and a PIN, then answer a few questions to get their plan.</p>
      <div className="row">
        <input readOnly value={link} onFocus={(e) => e.target.select()} className="grow" style={{ flex: 1 }} aria-label="Join link" />
        <button className="secondary" onClick={() => navigator.clipboard.writeText(link).then(() => toast('Link copied'))}>Copy</button>
      </div>
      <div className="row">
        <a className="btn secondary" href={`https://wa.me/?text=${encodeURIComponent(msg)}`} target="_blank" rel="noreferrer">Share on WhatsApp</a>
      </div>
      <p className="small muted">Gym code: <strong style={{ color: 'var(--text)' }}>{s.code}</strong>. Members can also type it on the sign-in screen.</p>
      {qr && (
        <div className="row" style={{ alignItems: 'flex-end' }}>
          <img src={qr} alt={`QR code for ${link}`} width={220} height={220} style={{ borderRadius: 14, background: '#fff' }} />
          <a className="btn secondary small" href={qr} download={`${s.code}-join-qr.png`}>Download QR</a>
        </div>
      )}
    </section>
  );
}
