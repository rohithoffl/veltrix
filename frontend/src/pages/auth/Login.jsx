import { useEffect, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { InstallPrompt } from '../../components/InstallPrompt';
import { AuthLayout } from '../../components/AuthLayout';
import { useGymTheme } from '../../lib/theme';
import { Segmented } from '../../components/ui';
import { GYM_KEY, api, takeExpiredNotice } from '../../lib/api';
import { useAuth } from '../../lib/auth';

function readGym() {
  try {
    return localStorage.getItem(GYM_KEY) || '';
  } catch {
    return '';
  }
}

export function useGymLookup(code) {
  const [gym, setGym] = useState(null);
  useEffect(() => {
    const c = code.trim().toLowerCase();
    if (c.length < 3) {
      setGym(null);
      return undefined;
    }
    const t = setTimeout(() => {
      api.get(`/auth/gym/${encodeURIComponent(c)}`).then(setGym).catch(() => setGym(false));
    }, 350);
    return () => clearTimeout(t);
  }, [code]);
  return gym;
}

export default function Login() {
  const params = useParams();
  const { signIn } = useAuth();
  const navigate = useNavigate();
  const [mode, setMode] = useState('member');
  const [code, setCode] = useState(params.code || readGym());
  const [search] = useSearchParams();
  const [phone, setPhone] = useState((search.get('phone') || '').replace(/\D/g, '').slice(-10));
  const [pin, setPin] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState(() => (takeExpiredNotice() ? 'You were signed out. Please sign in again.' : ''));
  const [busy, setBusy] = useState(false);
  const gym = useGymLookup(code);
  useGymTheme(gym ? gym.theme : null);
  const codeLocked = Boolean(params.code);

  async function submit(e) {
    e.preventDefault();
    setError('');
    setBusy(true);
    try {
      const gymCode = code.trim().toLowerCase();
      const res =
        mode === 'member'
          ? await api.post('/auth/member/login', { gym_code: gymCode, phone, pin })
          : await api.post('/auth/staff/login', { gym_code: gymCode, email, password });
      try {
        localStorage.setItem(GYM_KEY, gymCode);
      } catch {
        /* ignore */
      }
      await signIn(res.access_token);
      navigate('/', { replace: true });
    } catch (err) {
      setError(err.message);
      setPin('');
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthLayout gym={gym || null} audience={mode} top={<Link to="/platform/login" className="small faint">Veltrix team</Link>}>
      {codeLocked && gym && <InstallPrompt gymName={gym.name} force={search.get('welcome') === '1'} />}
      <h1>Sign in</h1>
      <p className="gym-tag">
        {gym ? <>to <strong>{gym.name}</strong></> : 'Use the gym code your gym gave you.'}
      </p>
      <form className="auth-form" onSubmit={submit} noValidate>
        <Segmented
          label="I am a"
          value={mode}
          onChange={(m) => {
            setMode(m);
            setError('');
          }}
          options={[
            { value: 'member', label: 'Member' },
            { value: 'staff', label: 'Owner or trainer' },
          ]}
        />
        {!codeLocked && (
          <label className="field">
            Gym code
            <input
              value={code}
              onChange={(e) => setCode(e.target.value.replace(/\s/g, ''))}
              placeholder="e.g. irontemple"
              autoCapitalize="none"
              autoCorrect="off"
              spellCheck={false}
              required
            />
            {gym === false && <span className="bad tiny">No gym uses that code. Check with your gym.</span>}
          </label>
        )}
        {mode === 'member' ? (
          <>
            <label className="field">
              Mobile number
              <span className="phone-field">
                <span className="prefix">+91</span>
                <input type="tel" inputMode="numeric" autoComplete="tel-national" placeholder="98123 77788" value={phone}
                  onChange={(e) => setPhone(e.target.value)} required />
              </span>
            </label>
            <label className="field">
              PIN
              <input className="pin-field" type="password" inputMode="numeric" autoComplete="current-password" maxLength={6}
                placeholder="••••" value={pin} onChange={(e) => setPin(e.target.value.replace(/\D/g, ''))} required />
            </label>
          </>
        ) : (
          <>
            <label className="field">
              Email
              <input type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} required />
            </label>
            <label className="field">
              Password
              <input type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required />
            </label>
          </>
        )}
        {error && <div className="alert error" role="alert">{error}</div>}
        <button className="block" disabled={busy || !code || (mode === 'member' ? !phone || pin.length < 4 : !email || !password)}>
          {busy ? 'Signing in…' : 'Sign in'}
        </button>
        {mode === 'member' ? (
          <p className="small muted">
            New to the gym?{' '}
            {gym ? <Link to={`/join/${gym.code}`}>Create your account</Link> : 'Open the join link your gym shared, or enter the gym code first.'}
            <br />
            Forgot your PIN? Ask the front desk to reset it.
          </p>
        ) : (
          <p className="small muted">Forgot your password? Ask your gym owner to reset it.</p>
        )}
      </form>
    </AuthLayout>
  );
}
