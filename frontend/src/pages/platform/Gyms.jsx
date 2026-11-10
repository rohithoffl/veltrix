import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Empty, ErrorNote, Modal, PageHead, Skeleton, Tabs, useToast } from '../../components/ui';
import { GymLogo } from '../../components/GymLogo';
import { api } from '../../lib/api';
import { ThemePicker, themeBody } from '../../components/ThemePicker';
import { ago, date, paise } from '../../lib/format';
import { useApi } from '../../lib/useApi';

const blank = { code: '', name: '', phone: '', address: '', owner_name: '', owner_email: '', owner_password: '', platform_plan: 'trial', tier: 'pro', pro_days: 14, look: { key: 'veltrix', a: null, b: null } };

export default function Gyms() {
  const gyms = useApi('/platform/gyms');
  const toast = useToast();
  const [adding, setAdding] = useState(false);
  const [f, setF] = useState(blank);
  const [created, setCreated] = useState(null);
  const [filter, setFilter] = useState('all');
  const navigate = useNavigate();

  async function create(e) {
    e.preventDefault();
    try {
      const { look, ...rest } = f;
      const made = await api.post('/platform/gyms', { ...rest, ...themeBody(look), pro_days: f.tier === 'pro' && f.pro_days ? Number(f.pro_days) : null });
      setCreated({ ...f, id: made.id });
      setAdding(false);
      setF(blank);
      gyms.reload();
    } catch (err) {
      toast(err.message, 'error');
    }
  }
  const all = gyms.data || [];
  const counts = all.reduce((a, g) => ({ ...a, [g.lifecycle]: (a[g.lifecycle] || 0) + 1 }), {});
  const rows = filter === 'all' ? all : all.filter((g) => g.lifecycle === filter);
  const LC = { trial: ['Trial', 'orchid'], subscribed: ['Subscribed', 'good'], suspended: ['Suspended', 'bad'], closed: ['Closed', ''] };
  const total = all.reduce((a, g) => ({ members: a.members + g.active_members, rev: a.rev + g.revenue_month_paise }), { members: 0, rev: 0 });
  return (
    <>
      <PageHead title="Gyms" sub={gyms.data ? `${all.length} gyms, ${total.members} active members, ${paise(total.rev)} processed this month` : ' '}>
        <button onClick={() => setAdding(true)}>Onboard a gym</button>
      </PageHead>
      <Tabs value={filter} onChange={setFilter} tabs={[
        { key: 'all', label: `All (${all.length})` }, { key: 'trial', label: `Trial (${counts.trial || 0})` },
        { key: 'subscribed', label: `Subscribed (${counts.subscribed || 0})` }, { key: 'suspended', label: `Suspended (${counts.suspended || 0})` },
        { key: 'closed', label: `Closed (${counts.closed || 0})` }]} />
      {gyms.error && <ErrorNote error={gyms.error} onRetry={gyms.reload} />}
      <section className="panel flush">
        {!gyms.data ? <div className="panel-pad"><Skeleton height={200} /></div> : rows.length === 0 ? (
          <div className="panel-pad"><Empty title="No gyms here">{filter === 'all' ? 'Onboard the first gym to get started.' : 'Nothing in this list.'}</Empty></div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead><tr><th>Gym</th><th>Status</th><th className="right">Active members</th><th className="right">This month</th><th>Last activity</th><th>Health</th></tr></thead>
              <tbody>
                {rows.map((g) => {
                  const [label, tone] = LC[g.lifecycle] || [g.lifecycle, ''];
                  const end = g.lifecycle === 'trial' ? g.trial_ends_on || g.pro_until : g.lifecycle === 'subscribed' ? g.paid_until : null;
                  return (
                    <tr key={g.id} className="clickable" tabIndex={0} onClick={() => navigate(`/gyms/${g.id}`)}
                      onKeyDown={(e) => { if (e.key === 'Enter') navigate(`/gyms/${g.id}`); }}>
                      <td><span className="row" style={{ gap: 10, flexWrap: 'nowrap' }}><GymLogo gym={g} size={32} />
                        <span><strong>{g.name}</strong><span className="small muted" style={{ display: 'block' }}>{g.code}, since {date(g.created_at)}</span></span></span></td>
                      <td><span className={`badge ${tone}`}>{label}</span>
                        <span className="tiny muted" style={{ display: 'block', marginTop: 4 }}>{end ? `${g.lifecycle === 'trial' ? 'ends' : 'paid until'} ${date(end)}` : g.lifecycle === 'subscribed' ? `${paise(g.monthly_fee_inr * 100)} / month` : ''}</span></td>
                      <td className="right num">{g.active_members} <span className="faint">/ {g.members}</span></td>
                      <td className="right num nowrap">{paise(g.revenue_month_paise)}</td>
                      <td className="muted nowrap">{ago(g.last_activity)}</td>
                      <td>{g.health === 'overdue' || g.health === 'trial_ended' ? <span className="badge bad">{g.health === 'overdue' ? 'Payment overdue' : 'Trial ended'}</span> : g.using ? <span className="badge good">In use</span> : <span className="badge">Quiet this week</span>}</td>
                    </tr>
                  );
                })}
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
              <label className="field">Tier
                <select value={f.tier} onChange={(e) => setF({ ...f, tier: e.target.value, platform_plan: e.target.value === 'pro' ? 'trial' : 'free' })}>
                  <option value="pro">Pro trial</option><option value="free">Free</option>
                </select>
              </label>
              {f.tier === 'pro' && <label className="field">Trial length (days) <span className="hint">Empty = Pro with no end</span>
                <input type="number" min="1" max="1100" value={f.pro_days} onChange={(e) => setF({ ...f, pro_days: e.target.value })} /></label>}
            </div>
            <label className="field">Address<input value={f.address} onChange={(e) => setF({ ...f, address: e.target.value })} /></label>
            <div className="stack-sm">
              <span className="small" style={{ color: 'var(--text-2)', fontWeight: 500 }}>Colour scheme <span className="faint">(the gym's app and sign-in page use it)</span></span>
              <ThemePicker value={f.look} onChange={(look) => setF({ ...f, look })} />
            </div>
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
            <div className="form-actions">
              <button className="secondary" onClick={() => setCreated(null)}>Done</button>
              <button onClick={() => navigate(`/gyms/${created.id}?invoice=${created.platform_plan === 'trial' ? 'trial' : 'subscription'}`)}>Create invoice</button>
            </div>
          </div>
        </Modal>
      )}
    </>
  );
}
