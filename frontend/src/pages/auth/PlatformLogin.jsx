import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { AuthLayout } from '../../components/AuthLayout';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';

export default function PlatformLogin() {
  const { signIn } = useAuth();
  const navigate = useNavigate();
  const [f, setF] = useState({ email: '', password: '' });
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      const res = await api.post('/auth/platform/login', f);
      await signIn(res.access_token);
      navigate('/gyms', { replace: true });
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <AuthLayout top={<Link to="/login" className="small faint">Gym sign-in</Link>}>
      <h1>Veltrix team</h1>
      <p className="gym-tag">Onboard gyms and manage their accounts.</p>
      <form className="auth-form" onSubmit={submit}>
        <label className="field">Email<input type="email" autoComplete="username" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} required /></label>
        <label className="field">Password<input type="password" autoComplete="current-password" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} required /></label>
        {error && <div className="alert error" role="alert">{error}</div>}
        <button className="block" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
      </form>
    </AuthLayout>
  );
}
