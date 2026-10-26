import { useState } from 'react';
import { api } from '../api';
import { TENANT_KEY } from '../auth';

export default function Login({ onLogin }) {
  const [tenantId, setTenantId] = useState(localStorage.getItem(TENANT_KEY) || '');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError('');
    try {
      const data = await api('/auth/login', {
        method: 'POST',
        body: { tenant_id: tenantId.trim(), email: email.trim(), password },
      });
      localStorage.setItem(TENANT_KEY, tenantId.trim());
      onLogin(data.access_token);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card login">
      <h2>Veltrix</h2>
      {error && <p className="error">{error}</p>}
      <form onSubmit={submit} className="stack">
        <input
          placeholder="Gym ID"
          value={tenantId}
          onChange={(e) => setTenantId(e.target.value)}
          required
        />
        <input
          type="email"
          placeholder="Email"
          autoComplete="username"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          required
        />
        <input
          type="password"
          placeholder="Password"
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
        />
        <button disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</button>
      </form>
    </div>
  );
}
