import { useCallback, useEffect, useState } from 'react';
import { api } from '../api';
import { getPosition, fmtTime, todayISO } from '../geo';

const TABS = ['Attendance', 'Inventory', 'Members', 'Trainers', 'Gym location'];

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

export default function Admin({ token }) {
  const [tab, setTab] = useState('Attendance');
  return (
    <section>
      <h2>Admin</h2>
      <div className="tabs">
        {TABS.map((t) => (
          <button key={t} className={`ghost ${t === tab ? 'active' : ''}`} onClick={() => setTab(t)}>
            {t}
          </button>
        ))}
      </div>
      {tab === 'Attendance' && <AttendanceTab token={token} />}
      {tab === 'Inventory' && <InventoryTab token={token} />}
      {tab === 'Members' && <MembersTab token={token} />}
      {tab === 'Trainers' && <TrainersTab token={token} />}
      {tab === 'Gym location' && <GymTab token={token} />}
    </section>
  );
}

function AttendanceTab({ token }) {
  const [day, setDay] = useState(todayISO());
  const { data, error } = useApi(`/admin/attendance?date=${day}`, token);
  return (
    <div className="card">
      <div className="row" style={{ marginBottom: 12 }}>
        <label>Date <input type="date" value={day} onChange={(e) => setDay(e.target.value)} /></label>
      </div>
      {error && <p className="error">{error}</p>}
      {!data ? (
        <p className="muted">Loading…</p>
      ) : data.length === 0 ? (
        <p className="muted">No check-ins on this day.</p>
      ) : (
        <table>
          <thead>
            <tr><th>Name</th><th>In</th><th>Out</th><th>App min</th><th>Counted today</th><th>Streak</th></tr>
          </thead>
          <tbody>
            {data.map((r) => (
              <tr key={`${r.user_id}-${r.entered_at}`}>
                <td>{r.full_name}</td>
                <td>{fmtTime(r.entered_at)}</td>
                <td>{r.left_at ? fmtTime(r.left_at) : 'inside'}</td>
                <td>{r.app_minutes}</td>
                <td>{r.qualified ? '✓' : '—'}</td>
                <td>{r.current_streak}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

function InventoryTab({ token }) {
  const { data, error, reload } = useApi('/admin/inventory', token);
  const [form, setForm] = useState({ name: '', price_inr: '', stock: '' });
  const [msg, setMsg] = useState('');

  async function add(e) {
    e.preventDefault();
    setMsg('');
    try {
      await api('/admin/inventory', {
        method: 'POST',
        token,
        body: { name: form.name, price_inr: Number(form.price_inr), stock: Number(form.stock) },
      });
      setForm({ name: '', price_inr: '', stock: '' });
      reload();
    } catch (err) {
      setMsg(err.message);
    }
  }

  async function patch(id, changes) {
    setMsg('');
    try {
      await api(`/admin/inventory/${id}`, { method: 'PATCH', token, body: changes });
      reload();
    } catch (err) {
      setMsg(err.message);
    }
  }

  return (
    <div className="card">
      <form onSubmit={add} className="row" style={{ marginBottom: 16 }}>
        <input placeholder="Item name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
        <input type="number" min="0" placeholder="Price ₹" value={form.price_inr} onChange={(e) => setForm({ ...form, price_inr: e.target.value })} required style={{ width: 120 }} />
        <input type="number" min="0" placeholder="Stock" value={form.stock} onChange={(e) => setForm({ ...form, stock: e.target.value })} required style={{ width: 120 }} />
        <button>Add item</button>
      </form>
      {(msg || error) && <p className="error">{msg || error}</p>}
      {!data ? (
        <p className="muted">Loading…</p>
      ) : (
        <table>
          <thead>
            <tr><th>Item</th><th>Price ₹</th><th>Stock</th><th>Status</th></tr>
          </thead>
          <tbody>
            {data.map((item) => (
              <tr key={item.id}>
                <td>{item.name}</td>
                <td>
                  <input
                    type="number"
                    defaultValue={item.price_inr}
                    key={`p-${item.id}-${item.price_inr}`}
                    onBlur={(e) => Number(e.target.value) !== item.price_inr && patch(item.id, { price_inr: Number(e.target.value) })}
                    style={{ width: 100 }}
                  />
                </td>
                <td>
                  <input
                    type="number"
                    defaultValue={item.stock}
                    key={`s-${item.id}-${item.stock}`}
                    onBlur={(e) => Number(e.target.value) !== item.stock && patch(item.id, { stock: Number(e.target.value) })}
                    style={{ width: 100 }}
                  />
                </td>
                <td>
                  <button className="ghost" onClick={() => patch(item.id, { active: !item.active })}>
                    {item.active ? 'Hide' : 'Show'}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

function MembersTab({ token }) {
  const { data, error, reload } = useApi('/admin/users', token);
  const [form, setForm] = useState({ full_name: '', email: '', password: '', role: 'member' });
  const [msg, setMsg] = useState('');

  async function create(e) {
    e.preventDefault();
    setMsg('');
    try {
      await api('/admin/users', { method: 'POST', token, body: form });
      setForm({ full_name: '', email: '', password: '', role: 'member' });
      setMsg('Account created.');
      reload();
    } catch (err) {
      setMsg(err.message);
    }
  }

  async function grant(userId) {
    setMsg('');
    try {
      const res = await api(`/admin/memberships/${userId}/grant`, { method: 'POST', token, body: { days: 30 } });
      setMsg(`Membership extended to ${res.valid_until}.`);
      reload();
    } catch (err) {
      setMsg(err.message);
    }
  }

  return (
    <div className="card">
      <form onSubmit={create} className="row" style={{ marginBottom: 16 }}>
        <input placeholder="Full name" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} required />
        <input type="email" placeholder="Email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} required />
        <input type="password" placeholder="Temporary password (8+)" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} required minLength={8} />
        <select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
          <option value="member">Member</option>
          <option value="trainer">Trainer</option>
          <option value="admin">Admin</option>
        </select>
        <button>Create</button>
      </form>
      {(msg || error) && <p className={msg.includes('created') || msg.includes('extended') ? 'notice' : 'error'}>{msg || error}</p>}
      {!data ? (
        <p className="muted">Loading…</p>
      ) : (
        <table>
          <thead>
            <tr><th>Name</th><th>Email</th><th>Role</th><th>Membership until</th><th /></tr>
          </thead>
          <tbody>
            {data.map((u) => (
              <tr key={u.id}>
                <td>{u.full_name}</td>
                <td>{u.email}</td>
                <td>{u.role}</td>
                <td>{u.valid_until || '—'}</td>
                <td>
                  {u.role === 'member' && (
                    <button className="ghost" onClick={() => grant(u.id)}>+30 days</button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

function TrainersTab({ token }) {
  const users = useApi('/admin/users', token);
  const assignments = useApi('/admin/pt-assignments', token);
  const [form, setForm] = useState({ trainer_id: '', client_id: '' });
  const [msg, setMsg] = useState('');

  const trainers = users.data?.filter((u) => u.role === 'trainer') || [];
  const members = users.data?.filter((u) => u.role === 'member') || [];

  async function assign(e) {
    e.preventDefault();
    setMsg('');
    try {
      await api('/admin/pt-assignments', { method: 'POST', token, body: form });
      setMsg('Client assigned.');
      assignments.reload();
    } catch (err) {
      setMsg(err.message);
    }
  }

  async function remove(id) {
    try {
      await api(`/admin/pt-assignments/${id}`, { method: 'DELETE', token });
      assignments.reload();
    } catch (err) {
      setMsg(err.message);
    }
  }

  return (
    <div className="card">
      <form onSubmit={assign} className="row" style={{ marginBottom: 16 }}>
        <select value={form.trainer_id} onChange={(e) => setForm({ ...form, trainer_id: e.target.value })} required>
          <option value="">Select trainer</option>
          {trainers.map((t) => <option key={t.id} value={t.id}>{t.full_name}</option>)}
        </select>
        <select value={form.client_id} onChange={(e) => setForm({ ...form, client_id: e.target.value })} required>
          <option value="">Select member</option>
          {members.map((m) => <option key={m.id} value={m.id}>{m.full_name}</option>)}
        </select>
        <button>Assign</button>
      </form>
      {msg && <p className={msg === 'Client assigned.' ? 'notice' : 'error'}>{msg}</p>}
      {!assignments.data ? (
        <p className="muted">Loading…</p>
      ) : assignments.data.length === 0 ? (
        <p className="muted">No assignments yet.</p>
      ) : (
        <table>
          <thead>
            <tr><th>Trainer</th><th>Client</th><th /></tr>
          </thead>
          <tbody>
            {assignments.data.map((a) => (
              <tr key={a.id}>
                <td>{a.trainer_name}</td>
                <td>{a.client_name}</td>
                <td><button className="ghost" onClick={() => remove(a.id)}>Remove</button></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

function GymTab({ token }) {
  const { data, error, reload } = useApi('/admin/gym-location', token);
  const [form, setForm] = useState({ name: 'Main gym', latitude: '', longitude: '', radius_m: 50 });
  const [msg, setMsg] = useState('');

  useEffect(() => {
    if (data?.configured) setForm({ name: data.name, latitude: data.latitude, longitude: data.longitude, radius_m: data.radius_m });
  }, [data]);

  async function useMyLocation() {
    setMsg('');
    try {
      const pos = await getPosition();
      setForm((f) => ({ ...f, latitude: pos.latitude, longitude: pos.longitude }));
      setMsg('Location captured. Stand at the gym entrance when you press this.');
    } catch (err) {
      setMsg(err.message);
    }
  }

  async function save(e) {
    e.preventDefault();
    setMsg('');
    try {
      await api('/admin/gym-location', {
        method: 'PUT',
        token,
        body: {
          name: form.name,
          latitude: Number(form.latitude),
          longitude: Number(form.longitude),
          radius_m: Number(form.radius_m),
        },
      });
      setMsg('Gym location saved.');
      reload();
    } catch (err) {
      setMsg(err.message);
    }
  }

  return (
    <div className="card">
      <p className="muted">
        Check-in and trainer clock-in only work inside this circle. Use a radius of 50 m or more, because phone GPS
        can be off by a few metres.
      </p>
      {error && <p className="error">{error}</p>}
      <form onSubmit={save} className="stack" style={{ maxWidth: 420 }}>
        <input placeholder="Name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
        <input placeholder="Latitude" value={form.latitude} onChange={(e) => setForm({ ...form, latitude: e.target.value })} required />
        <input placeholder="Longitude" value={form.longitude} onChange={(e) => setForm({ ...form, longitude: e.target.value })} required />
        <label>Radius (metres)
          <input type="number" min="20" max="1000" value={form.radius_m} onChange={(e) => setForm({ ...form, radius_m: e.target.value })} required />
        </label>
        <div className="row">
          <button type="button" className="ghost" onClick={useMyLocation}>Use my current location</button>
          <button>Save</button>
        </div>
      </form>
      {msg && <p className={msg.includes('saved') || msg.includes('captured') ? 'notice' : 'error'}>{msg}</p>}
    </div>
  );
}
