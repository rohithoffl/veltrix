import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { AuthLayout } from '../../components/AuthLayout';
import { InstallPrompt } from '../../components/InstallPrompt';
import { useGymTheme } from '../../lib/theme';
import { GYM_KEY, api } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { useGymLookup } from './Login';

export default function Join() {
  const { code } = useParams();
  const gym = useGymLookup(code);
  useGymTheme(gym ? gym.theme : null);
  const { signIn } = useAuth();
  const navigate = useNavigate();
  const [f, setF] = useState({ first_name: '', phone: '', pin: '', pin_again: '', consent: false, whatsapp_opt_in: false });
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const pin = (k) => (e) => setF({ ...f, [k]: e.target.value.replace(/\D/g, '').slice(0, 6) });

  async function submit(e) {
    e.preventDefault();
    setError('');
    if (f.pin !== f.pin_again) {
      setError("The two PINs don't match.");
      return;
    }
    setBusy(true);
    try {
      const res = await api.post('/auth/join', { gym_code: code, ...f });
      try {
        localStorage.setItem(GYM_KEY, code);
      } catch {
        /* ignore */
      }
      await signIn(res.access_token);
      navigate('/welcome', { replace: true });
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
        <p className="gym-tag">This join link doesn't match a gym on Veltrix. Ask your gym for the latest link.</p>
        <p style={{ marginTop: 24 }}><Link to="/login">Go to sign in</Link></p>
      </AuthLayout>
    );
  }

  return (
    <AuthLayout gym={gym || null}>
      {gym && <InstallPrompt gymName={gym.name} />}
      <h1>Join {gym ? gym.name : 'your gym'}</h1>
      <p className="gym-tag">Sign up from your phone. Nothing to install.</p>
      <form className="auth-form" onSubmit={submit}>
        <label className="field">First name<input value={f.first_name} onChange={(e) => setF({ ...f, first_name: e.target.value })} autoComplete="given-name" required maxLength={60} /></label>
        <label className="field">
          Mobile number
          <span className="phone-field"><span className="prefix">+91</span>
            <input type="tel" inputMode="numeric" autoComplete="tel-national" value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} required /></span>
        </label>
        <div className="form-grid">
          <label className="field">Choose a PIN <span className="hint">4 to 6 digits</span>
            <input className="pin-field" type="password" inputMode="numeric" autoComplete="new-password" value={f.pin} onChange={pin('pin')} required /></label>
          <label className="field">Type the PIN again
            <input className="pin-field" type="password" inputMode="numeric" autoComplete="new-password" value={f.pin_again} onChange={pin('pin_again')} required /></label>
        </div>
        <label className="check">
          <input type="checkbox" checked={f.consent} onChange={(e) => setF({ ...f, consent: e.target.checked })} />
          <span>I agree to {gym ? gym.name : 'the gym'} storing my details to run my membership and training plan.</span>
        </label>
        <label className="check">
          <input type="checkbox" checked={f.whatsapp_opt_in} onChange={(e) => setF({ ...f, whatsapp_opt_in: e.target.checked })} />
          <span>Send me a welcome and membership reminders on WhatsApp. I can turn this off any time.</span>
        </label>
        <p className="small muted">Your number is stored encrypted. Only your gym's owner can see it, to contact you about your membership.</p>
        {error && <div className="alert error" role="alert">{error}</div>}
        <button className="block" disabled={busy || !f.consent || f.pin.length < 4}>{busy ? 'Creating your account…' : 'Create my account'}</button>
        <p className="small muted">Already a member? <Link to={`/g/${code}`}>Sign in</Link></p>
      </form>
    </AuthLayout>
  );
}
