import { useCallback, useEffect, useState } from 'react';
import { api } from '../api';
import { getPosition } from '../geo';
import { fmtTime } from '../geo';

// Small reusable loader for GET endpoints. Pass null as the path to skip loading.
function useApi(path, token) {
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const reload = useCallback(() => {
    if (!path) return;
    api(path, { token })
      .then((d) => {
        setData(d);
        setError('');
      })
      .catch((e) => setError(e.message));
  }, [path, token]);
  useEffect(() => {
    reload();
  }, [reload]);
  return { data, error, reload };
}

export default function Trainer({ token }) {
  const shift = useApi('/trainers/shift', token);
  const clients = useApi('/trainers/clients', token);
  const [msg, setMsg] = useState('');
  const [busy, setBusy] = useState(false);

  const current = shift.data?.shift;

  async function clockIn() {
    setBusy(true);
    setMsg('');
    try {
      const pos = await getPosition();
      await api('/trainers/clock-in', { method: 'POST', token, body: pos });
      setMsg('Clocked in.');
      shift.reload();
    } catch (e) {
      setMsg(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function clockOut() {
    setBusy(true);
    setMsg('');
    try {
      await api('/trainers/clock-out', { method: 'POST', token });
      setMsg('Clocked out.');
      shift.reload();
    } catch (e) {
      setMsg(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section>
      <div className="card">
        <h2>Shift</h2>
        {current ? (
          <>
            <p>Clocked in since <strong>{fmtTime(current.clock_in)}</strong></p>
            <button className="danger" onClick={clockOut} disabled={busy}>Clock out</button>
          </>
        ) : (
          <>
            <p className="muted">You can only clock in while you are inside the gym area.</p>
            <button className="success" onClick={clockIn} disabled={busy}>
              {busy ? 'Checking location…' : 'Clock in'}
            </button>
          </>
        )}
        {(msg || shift.error) && <p className={msg.startsWith('Clocked') ? 'notice' : 'error'}>{msg || shift.error}</p>}
      </div>

      <div className="card">
        <h2>My PT clients</h2>
        {clients.error && <p className="error">{clients.error}</p>}
        {!clients.data ? (
          <p className="muted">Loading…</p>
        ) : clients.data.length === 0 ? (
          <p className="muted">No clients assigned yet. An admin assigns clients.</p>
        ) : (
          clients.data.map((c) => <ClientRow key={c.client_id} client={c} token={token} />)
        )}
      </div>
    </section>
  );
}

function ClientRow({ client, token }) {
  const [open, setOpen] = useState(false);
  const sessions = useApi(open ? `/trainers/clients/${client.client_id}/sessions` : null, token);
  const [form, setForm] = useState({ duration_minutes: 60, weight_kg: '', notes: '' });
  const [msg, setMsg] = useState('');

  async function save(e) {
    e.preventDefault();
    setMsg('');
    try {
      await api(`/trainers/clients/${client.client_id}/sessions`, {
        method: 'POST',
        token,
        body: {
          duration_minutes: Number(form.duration_minutes),
          weight_kg: form.weight_kg === '' ? null : Number(form.weight_kg),
          notes: form.notes,
        },
      });
      setForm({ duration_minutes: 60, weight_kg: '', notes: '' });
      setMsg('Session saved.');
      sessions.reload();
    } catch (err) {
      setMsg(err.message);
    }
  }

  return (
    <div style={{ borderBottom: '1px solid #e5e7eb', padding: '12px 0' }}>
      <div className="row" style={{ justifyContent: 'space-between' }}>
        <div>
          <strong>{client.full_name}</strong>
          <div className="muted">{client.email}</div>
        </div>
        <button className="ghost" onClick={() => setOpen(!open)}>{open ? 'Close' : 'Log session'}</button>
      </div>

      {open && (
        <div style={{ marginTop: 12 }}>
          <form onSubmit={save} className="stack">
            <div className="row">
              <input
                type="number"
                min="1"
                max="300"
                placeholder="Minutes"
                value={form.duration_minutes}
                onChange={(e) => setForm({ ...form, duration_minutes: e.target.value })}
                required
                style={{ width: 120 }}
              />
              <input
                type="number"
                step="0.1"
                placeholder="Weight (kg, optional)"
                value={form.weight_kg}
                onChange={(e) => setForm({ ...form, weight_kg: e.target.value })}
                style={{ width: 180 }}
              />
            </div>
            <textarea
              placeholder="What was done, progress notes"
              value={form.notes}
              onChange={(e) => setForm({ ...form, notes: e.target.value })}
              rows={3}
            />
            <div className="row">
              <button className="accent">Save session</button>
              {msg && <span className={msg === 'Session saved.' ? 'notice' : 'error'}>{msg}</span>}
            </div>
          </form>

          <h3 style={{ marginTop: 20, marginBottom: 8 }}>Recent sessions</h3>
          {sessions.error && <p className="error">{sessions.error}</p>}
          {!sessions.data ? (
            <p className="muted">Loading…</p>
          ) : sessions.data.length === 0 ? (
            <p className="muted">No sessions logged yet.</p>
          ) : (
            <table>
              <thead>
                <tr><th>When</th><th>Minutes</th><th>Weight</th><th>Notes</th></tr>
              </thead>
              <tbody>
                {sessions.data.map((s, i) => (
                  <tr key={i}>
                    <td>{new Date(s.session_date).toLocaleDateString('en-IN')}</td>
                    <td>{s.duration_minutes}</td>
                    <td>{s.weight_kg ?? '—'}</td>
                    <td>{s.notes}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}
    </div>
  );
}
