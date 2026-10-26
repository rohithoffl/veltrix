import { useState } from 'react';
import { ErrorNote, Modal, PageHead, Skeleton, useToast } from '../../components/ui';
import { api } from '../../lib/api';
import { ago, date, paise } from '../../lib/format';
import { useApi } from '../../lib/useApi';

const blank = { code: '', name: '', phone: '', address: '', owner_name: '', owner_email: '', owner_password: '', platform_plan: 'trial' };

export default function Gyms() {
  const gyms = useApi('/platform/gyms');
  const toast = useToast();
  const [adding, setAdding] = useState(false);
  const [f, setF] = useState(blank);
  const [created, setCreated] = useState(null);
  const [editing, setEditing] = useState(null);

  async function create(e) {
    e.preventDefault();
    try {
      await api.post('/platform/gyms', f);
      setCreated(f);
      setAdding(false);
      setF(blank);
      gyms.reload();
    } catch (err) {
      toast(err.message, 'error');
    }
  }
  async function save(e) {
    e.preventDefault();
    try {
      await api.patch(`/platform/gyms/${editing.id}`, { active: editing.active, platform_plan: editing.platform_plan, platform_notes: editing.platform_notes });
      toast('Gym updated');
      setEditing(null);
      gyms.reload();
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  const total = (gyms.data || []).reduce((a, g) => ({ members: a.members + g.active_members, rev: a.rev + g.revenue_month_paise }), { members: 0, rev: 0 });
  return (
    <>
      <PageHead title="Gyms" sub={gyms.data ? `${gyms.data.length} gyms, ${total.members} active members, ${paise(total.rev)} processed this month` : ' '}>
        <button onClick={() => setAdding(true)}>Onboard a gym</button>
      </PageHead>
      {gyms.error && <ErrorNote error={gyms.error} onRetry={gyms.reload} />}
      <section className="panel flush">
        {!gyms.data ? <div className="panel-pad"><Skeleton height={200} /></div> : (
          <div className="table-wrap">
            <table>
              <thead><tr><th>Gym</th><th>Plan</th><th className="right">Active members</th><th className="right">Trainers</th><th className="right">This month</th><th>Last activity</th><th>Status</th></tr></thead>
              <tbody>
                {gyms.data.map((g) => (
                  <tr key={g.id} className="clickable" onClick={() => setEditing({ ...g })}>
                    <td><strong>{g.name}</strong><span className="small muted" style={{ display: 'block' }}>{g.code}, since {date(g.created_at)}</span></td>
                    <td>{g.platform_plan}</td>
                    <td className="right num">{g.active_members} <span className="faint">/ {g.members}</span></td>
                    <td className="right num">{g.trainers}</td>
                    <td className="right num nowrap">{paise(g.revenue_month_paise)}</td>
                    <td className="muted nowrap">{ago(g.last_activity)}</td>
                    <td>{g.active ? <span className="badge good">Live</span> : <span className="badge bad">Paused</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {adding && (
        <Modal title="Onboard a gym" subtitle="Creates the gym, its owner account and starter plans (monthly to annual, plus PT)." narrow onClose={() => setAdding(false)}>
          <form className="stack" onSubmit={create}>
            <div className="form-grid">
              <label className="field">Gym name<input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value, code: f.code || '' })} required /></label>
              <label className="field">Gym code <span className="hint">Lowercase, used in links</span>
                <input value={f.code} onChange={(e) => setF({ ...f, code: e.target.value.toLowerCase().replace(/[^a-z0-9-]/g, '') })} required minLength={3} maxLength={30} placeholder="irontemple" /></label>
            </div>
            <div className="form-grid">
              <label className="field">Gym phone<input value={f.phone} onChange={(e) => setF({ ...f, phone: e.target.value })} /></label>
              <label className="field">Veltrix plan<select value={f.platform_plan} onChange={(e) => setF({ ...f, platform_plan: e.target.value })}><option value="trial">Trial</option><option value="starter">Starter</option><option value="pro">Pro</option></select></label>
            </div>
            <label className="field">Address<input value={f.address} onChange={(e) => setF({ ...f, address: e.target.value })} /></label>
            <hr className="divider" />
            <div className="form-grid">
              <label className="field">Owner name<input value={f.owner_name} onChange={(e) => setF({ ...f, owner_name: e.target.value })} required /></label>
              <label className="field">Owner email<input type="email" value={f.owner_email} onChange={(e) => setF({ ...f, owner_email: e.target.value })} required /></label>
            </div>
            <label className="field">Owner's temporary password <span className="hint">8+ characters. They should change it after signing in.</span>
              <input value={f.owner_password} onChange={(e) => setF({ ...f, owner_password: e.target.value })} required minLength={8} /></label>
            <div className="form-actions"><button type="button" className="ghost" onClick={() => setAdding(false)}>Cancel</button><button>Create gym</button></div>
          </form>
        </Modal>
      )}
      {created && (
        <Modal title={`${created.name} is live`} narrow onClose={() => setCreated(null)}>
          <div className="stack">
            <p>Send the owner these details:</p>
            <pre style={{ background: 'var(--bg-deep)', padding: 16, borderRadius: 12, whiteSpace: 'pre-wrap', fontFamily: 'var(--font)' }}>
{`Sign in: ${window.location.origin}/g/${created.code}
Choose "Owner or trainer"
Email: ${created.owner_email}
Temporary password: ${created.owner_password}`}
            </pre>
            <p className="small muted">First steps for them: set the gym location, check plan prices, add trainers, then share the join link.</p>
            <div className="form-actions"><button onClick={() => setCreated(null)}>Done</button></div>
          </div>
        </Modal>
      )}
      {editing && (
        <Modal title={editing.name} subtitle={editing.code} narrow onClose={() => setEditing(null)}>
          <form className="stack" onSubmit={save}>
            <label className="field">Veltrix plan<input value={editing.platform_plan} onChange={(e) => setEditing({ ...editing, platform_plan: e.target.value })} /></label>
            <label className="field">Notes<textarea value={editing.platform_notes} onChange={(e) => setEditing({ ...editing, platform_notes: e.target.value })} /></label>
            <label className="check"><input type="checkbox" checked={editing.active} onChange={(e) => setEditing({ ...editing, active: e.target.checked })} />Live (untick to pause: nobody at this gym can sign in)</label>
            <div className="form-actions"><button type="button" className="ghost" onClick={() => setEditing(null)}>Cancel</button><button>Save</button></div>
          </form>
        </Modal>
      )}
    </>
  );
}
