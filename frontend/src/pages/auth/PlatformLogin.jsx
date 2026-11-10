import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { AuthLayout } from '../../components/AuthLayout';
import { api, takeExpiredNotice } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { RETURN_KEY } from '../../lib/support';

export default function PlatformLogin() {
  const { signIn } = useAuth();
  const navigate = useNavigate();
  const [f, setF] = useState({ email: '', password: '', code: '' });
  const [needCode, setNeedCode] = useState(false);
  const [error, setError] = useState(() => (takeExpiredNotice() ? 'You were signed out. Please sign in again.' : ''));
  const [busy, setBusy] = useState(false);
  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      const res = await api.post('/auth/platform/login', needCode ? f : { email: f.email, password: f.password });
      try { sessionStorage.removeItem(RETURN_KEY); } catch { /* ignore */ }
      await signIn(res.access_token);
      navigate('/overview', { replace: true });
    } catch (err) {
      if (err.status === 428) {
        // Two-step sign-in is on for this account: ask for the 6-digit code and send it with the same details.
        setNeedCode(true);
        setError('');
      } else {
        setError(err.message);
      }
    } finally {
      setBusy(false);
    }
  }
  return (
    <AuthLayout top={<Link to="/login" className="small faint">Gym sign-in</Link>}>
      <h1>Veltrix team</h1>
      <p className="gym-tag">Onboard gyms and manage their accounts.</p>
      <form className="auth-form" onSubmit={submit}>
        <label className="field">Email<input type="email" autoComplete="username" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} required disabled={needCode} /></label>
        <label className="field">Password<input type="password" autoComplete="current-password" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} required disabled={needCode} /></label>
        {needCode && (
          <label className="field">6-digit code <span className="hint">From your authenticator app</span>
            <input inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} value={f.code}
              onChange={(e) => setF({ ...f, code: e.target.value.replace(/\D/g, '') })} required autoFocus /></label>
        )}
        {error && <div className="alert error" role="alert">{error}</div>}
        <button className="block" disabled={busy}>{busy ? 'Signing in…' : needCode ? 'Verify and sign in' : 'Sign in'}</button>
      </form>
    </AuthLayout>
  );
}
