import { useEffect, useRef, useState } from 'react';
import QRCode from 'qrcode';
import { useSearchParams } from 'react-router-dom';
import { ErrorNote, Modal, PageHead, Person, Skeleton, Tabs, useToast } from '../../components/ui';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { LogoUploader } from '../../components/LogoUploader';
import { ago, rupees } from '../../lib/format';
import { getPosition } from '../../lib/geo';
import { useApi } from '../../lib/useApi';
import { Offers, Plans } from './SettingsPackages';
import { Rewards } from './SettingsRewards';
import { TickScrubber } from '../../components/TickScrubber';
import { Challenges } from './SettingsChallenges';
import { Facilities } from './SettingsFacilities';
import { WhatsAppSettings } from './SettingsWhatsApp';

function BrandingCard() {
  const { me, reload } = useAuth();
  return (
    <section className="panel stack">
      <h3>Your logo</h3>
      <LogoUploader base="/gym" gym={me.gym} onChanged={reload} />
    </section>
  );
}

/** The owner's UPI ID and scanner image. Members see these when they choose Pay by UPI. */
function PayCard() {
  const toast = useToast();
  const pay = useApi('/gym/pay');
  const [f, setF] = useState(null);
  const [busy, setBusy] = useState(false);
  const input = useRef(null);
  if (!pay.data) return pay.error ? <ErrorNote error={pay.error} onRetry={pay.reload} /> : <Skeleton height={140} />;
  const v = f || { upi_id: pay.data.upi_id, upi_name: pay.data.gym_name === pay.data.upi_name ? '' : pay.data.upi_name };
  async function save(e) {
    e.preventDefault();
    setBusy(true);
    try {
      await api.put('/gym/pay', { upi_id: v.upi_id, upi_name: v.upi_name });
      toast('Payment details saved');
      setF(null);
      pay.reload();
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      setBusy(false);
    }
  }
  async function pick(e) {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    if (!['image/png', 'image/jpeg', 'image/webp'].includes(file.type)) return toast('Please choose a PNG, JPG or WebP image.', 'error');
    if (file.size > 1024 * 1024) return toast('That image is over 1 MB. Please choose a smaller one.', 'error');
    setBusy(true);
    try {
      const data_url = await new Promise((res, rej) => { const r = new FileReader(); r.onload = () => res(r.result); r.onerror = () => rej(new Error("Couldn't read that file.")); r.readAsDataURL(file); });
      await api.put('/gym/pay/qr', { data_url });
      toast('Scanner saved');
      pay.reload();
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      setBusy(false);
    }
  }
  async function removeQr() {
    setBusy(true);
    try {
      await api.del('/gym/pay/qr');
      toast('Scanner removed');
      pay.reload();
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="panel stack">
      <h3>Pay by scanning (GPay, PhonePe, any UPI app)</h3>
      <p className="small muted">Members scan this to pay for memberships and store requests. Money goes straight to your account. Veltrix cannot see it arrive, so your desk confirms each payment and records it.</p>
      <form className="form-row" onSubmit={save}>
        <label className="field">UPI ID<input value={v.upi_id} placeholder="yourgym@okhdfcbank" maxLength={100} onChange={(e) => setF({ ...v, upi_id: e.target.value })} /></label>
        <label className="field">Name shown in the app<input value={v.upi_name} placeholder={pay.data.gym_name} maxLength={60} onChange={(e) => setF({ ...v, upi_name: e.target.value })} /></label>
        <button disabled={busy}>Save</button>
      </form>
      <p className="small muted">With a UPI ID, members get a scanner that already has the amount filled in. You can also upload your own scanner image from your payments app.</p>
      <div className="row" style={{ alignItems: 'center', gap: 16 }}>
        {pay.data.qr_image && <img src={pay.data.qr_image} alt="Your uploaded scanner" width={96} height={96} style={{ background: '#fff', borderRadius: 8, objectFit: 'contain' }} />}
        <button type="button" className="secondary small" disabled={busy} onClick={() => input.current?.click()}>{pay.data.qr_image ? 'Change scanner image' : 'Upload scanner image'}</button>
        {pay.data.qr_image && <button type="button" className="quiet small" disabled={busy} onClick={removeQr}>Remove</button>}
        <input ref={input} type="file" accept="image/png,image/jpeg,image/webp" hidden onChange={pick} />
      </div>
    </section>
  );
}

export default function Settings() {
  const { me } = useAuth();
  const promotions = (me.features || []).includes('promotions');
  const facilities = (me.features || []).includes('facilities');
  const [params, setParams] = useSearchParams();
  const tab = params.get('tab') || 'gym';
  const setTab = (t) => setParams(t === 'gym' ? {} : { tab: t });
  const s = useApi('/gym/settings');
  return (
    <>
      <PageHead title="Settings" sub="Your gym's details, packages, offers, rewards, WhatsApp, location and team." />
      <Tabs value={tab} onChange={setTab} tabs={[
        { key: 'gym', label: 'Gym and GST' }, { key: 'plans', label: 'Packages' }, ...(facilities ? [{ key: 'facilities', label: 'Facilities' }] : []), ...(promotions ? [{ key: 'offers', label: 'Offers' }] : []), { key: 'rewards', label: 'Rewards' }, { key: 'challenges', label: 'Challenges' },
        { key: 'whatsapp', label: 'WhatsApp' }, { key: 'location', label: 'Location' }, { key: 'staff', label: 'Team' }, { key: 'join', label: 'Join link' },
      ]} />
      {s.error && <ErrorNote error={s.error} onRetry={s.reload} />}
      {!s.data ? <Skeleton height={300} /> : (
        <>
          {tab === 'gym' && <><BrandingCard /><PayCard /><GymForm s={s} /></>}
          {tab === 'plans' && <Plans />}
          {tab === 'facilities' && facilities && <Facilities />}
          {tab === 'offers' && promotions && <Offers />}
          {tab === 'rewards' && <Rewards />}
          {tab === 'challenges' && <Challenges />}
          {tab === 'whatsapp' && <WhatsAppSettings />}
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
        autopilot_plans: f.autopilot_plans, streak_rest_days: Number(f.streak_rest_days),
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
      <div className="stack">
        <h3>Streaks</h3>
        <label className="field" style={{ maxWidth: 360 }}>Rest days allowed in any 7 days
          <select value={f.streak_rest_days} onChange={set('streak_rest_days')} aria-label="Rest days allowed in any 7 days">
            <option value="0">None: train every day</option>
            <option value="1">1 day a week</option>
            <option value="2">2 days a week (recommended)</option>
            <option value="3">3 days a week</option>
          </select>
        </label>
        <p className="small muted">
          {Number(f.streak_rest_days) === 0 ? 'A day without a counted workout breaks the streak (a streak freeze can cover it).'
            : `Members can rest any ${f.streak_rest_days} day${Number(f.streak_rest_days) === 1 ? '' : 's'} in any 7 days, together or apart (weekends, or Tuesday and Friday). A ${Number(f.streak_rest_days) + 1}${Number(f.streak_rest_days) + 1 === 2 ? 'nd' : Number(f.streak_rest_days) + 1 === 3 ? 'rd' : 'th'} rest day in 7 breaks the streak unless they have a streak freeze. Every 14 counted days earn a freeze (2 at most).`}
        </p>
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
      <TickScrubber label="Check-in radius" unit="m" min={20} max={300} step={5} value={f.radius_m} onChange={(v) => setF({ ...f, radius_m: v })} />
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
