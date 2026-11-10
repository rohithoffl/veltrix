import { useState } from 'react';
import { PageHead, PageSkeleton, useToast } from '../../components/ui';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';

/** Two-step sign-in (authenticator app) for the Veltrix team. Costs nothing and has no SMS fees or SIM-swap risk. */
export default function PlatformSecurity() {
  const { me, reload } = useAuth();
  const toast = useToast();
  const [setup, setSetup] = useState(null);
  const [f, setF] = useState({ password: '', code: '' });
  const [busy, setBusy] = useState(false);
  if (!me) return <PageSkeleton />;

  async function start() {
    setBusy(true);
    try {
      setSetup(await api.post('/auth/platform/2fa/setup'));
      setF({ password: '', code: '' });
    } catch (e) {
      toast(e.message, 'error');
    } finally {
      setBusy(false);
    }
  }
  async function finish(path, done) {
    setBusy(true);
    try {
      await api.post(`/auth/platform/2fa/${path}`, { password: f.password, code: f.code });
      toast(done);
      setSetup(null);
      setF({ password: '', code: '' });
      await reload();
    } catch (e) {
      toast(e.message, 'error');
    } finally {
      setBusy(false);
    }
  }

  const fields = (
    <>
      <label className="field">Your password<input type="password" autoComplete="current-password" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} required /></label>
      <label className="field">6-digit code<input inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} value={f.code} onChange={(e) => setF({ ...f, code: e.target.value.replace(/\D/g, '') })} required /></label>
    </>
  );

  return (
    <>
      <PageHead title="Security" sub="Protect the Veltrix team sign-in" />
      <section className="panel stack" style={{ maxWidth: 560 }}>
        <div className="row-between">
          <h3>Two-step sign-in</h3>
          <span className={`badge ${me.totp_enabled ? 'good' : ''}`}>{me.totp_enabled ? 'On' : 'Off'}</span>
        </div>
        <p className="small muted">
          After your password, you type a 6-digit code from an authenticator app (Google Authenticator, Microsoft Authenticator, Authy or 1Password).
          Codes work without internet or SMS, and cannot be taken over by swapping your SIM.
        </p>

        {!me.totp_enabled && !setup && <div><button disabled={busy} onClick={start}>Set up two-step sign-in</button></div>}

        {!me.totp_enabled && setup && (
          <form className="stack" onSubmit={(e) => { e.preventDefault(); finish('enable', 'Two-step sign-in is on'); }}>
            <p className="small">1. In your authenticator app choose "Add account" and enter this key by hand:</p>
            <code style={{ display: 'block', padding: 12, borderRadius: 10, background: 'var(--bg-deep)', wordBreak: 'break-all', userSelect: 'all' }}>{setup.key}</code>
            <p className="small muted">The key is shown only now. Don't share a screenshot of it.</p>
            <p className="small">2. Type your password and the 6-digit code the app shows.</p>
            {fields}
            <div className="form-actions"><button type="button" className="ghost" onClick={() => setSetup(null)}>Cancel</button><button disabled={busy}>Turn on</button></div>
          </form>
        )}

        {me.totp_enabled && (
          <form className="stack" onSubmit={(e) => { e.preventDefault(); finish('disable', 'Two-step sign-in is off'); }}>
            <p className="small muted">To turn it off, confirm with your password and a current code.</p>
            {fields}
            <div className="form-actions"><button className="ghost" disabled={busy}>Turn off</button></div>
          </form>
        )}
      </section>
    </>
  );
}
