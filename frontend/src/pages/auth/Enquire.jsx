import { useEffect, useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { AuthLayout } from '../../components/AuthLayout';
import { useGymTheme } from '../../lib/theme';
import { api } from '../../lib/api';

/** Public enquiry form: no sign-in. A gym shares this link or QR on Instagram, a poster or the front desk. */
export default function Enquire() {
  const { code } = useParams();
  const [params] = useSearchParams();
  const [gym, setGym] = useState(null);        // null while loading, false when the link does not work
  useGymTheme(gym ? gym.theme : null);
  const [f, setF] = useState({ name: '', phone: '', interest: '', message: '', consent: false, website: '' });
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState('');

  useEffect(() => {
    let live = true;
    api.get(`/auth/gym/${encodeURIComponent(code)}/enquiry`).then((g) => live && setGym(g)).catch(() => live && setGym(false));
    return () => { live = false; };
  }, [code]);

  async function submit(e) {
    e.preventDefault();
    setError('');
    setBusy(true);
    try {
      const res = await api.post(`/auth/gym/${encodeURIComponent(code)}/enquiry`, { ...f, src: params.get('src') || '' });
      setDone(res.message || 'Thanks! We will get in touch with you soon.');
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  if (gym === false) {
    return (
      <AuthLayout>
        <h1>Link not recognised</h1>
        <p className="gym-tag">This enquiry link isn't active. Ask the gym for its latest link.</p>
        <p style={{ marginTop: 24 }}><Link to="/login">Go to sign in</Link></p>
      </AuthLayout>
    );
  }

  if (done) {
    return (
      <AuthLayout gym={gym || null}>
        <h1>Thank you</h1>
        <p className="gym-tag" role="status">{done}</p>
      </AuthLayout>
    );
  }

  return (
    <AuthLayout gym={gym || null}>
      <h1>Enquire at {gym ? gym.name : 'the gym'}</h1>
      <p className="gym-tag">Leave your details and the team will call or message you. It takes a minute.</p>
      <form className="auth-form" onSubmit={submit}>
        <label className="field">Your name<input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} autoComplete="name" required maxLength={100} /></label>
        <label className="field">
          Mobile number
          <span className="phone-field"><span className="prefix">+91</span>
            <input type="tel" inputMode="numeric" autoComplete="tel-national" value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} required /></span>
        </label>
        {gym && gym.interests && (
          <label className="field">What are you looking for? <span className="hint">Optional</span>
            <select value={f.interest} onChange={(e) => setF({ ...f, interest: e.target.value })}>
              <option value="">Choose one</option>
              {gym.interests.map((i) => <option key={i} value={i}>{i}</option>)}
            </select>
          </label>
        )}
        <label className="field">Anything you'd like us to know? <span className="hint">Optional</span>
          <textarea rows={3} maxLength={300} value={f.message} onChange={(e) => setF({ ...f, message: e.target.value })} />
        </label>
        {/* Hidden from people; automated form-fillers tend to complete it, and those enquiries are dropped. */}
        <div aria-hidden="true" style={{ position: 'absolute', left: '-9999px', width: 1, height: 1, overflow: 'hidden' }}>
          <label>Leave this empty<input tabIndex={-1} autoComplete="off" value={f.website} onChange={(e) => setF({ ...f, website: e.target.value })} /></label>
        </div>
        <label className="check">
          <input type="checkbox" checked={f.consent} onChange={(e) => setF({ ...f, consent: e.target.checked })} />
          <span>I agree to {gym ? gym.name : 'the gym'} contacting me on this number about membership.</span>
        </label>
        <p className="small muted">Your number is stored encrypted and only used by the gym to reply to you.</p>
        {error && <div className="alert error" role="alert">{error}</div>}
        <button className="block" disabled={busy || !f.consent || !gym}>{busy ? 'Sending…' : 'Send my enquiry'}</button>
      </form>
    </AuthLayout>
  );
}
