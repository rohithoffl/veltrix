import { useState } from 'react';
import { DeleteButton, Empty, Modal, Segmented, Skeleton, useToast } from '../../components/ui';
import { api } from '../../lib/api';
import { useApi } from '../../lib/useApi';

const blank = { name: '', kind: 'streak', threshold: 30, gift: 'store_item', gift_text: 'Any one item from the gym store, free', active: true };

/** Owner-set rewards: reach a streak or a number of visits, collect a gift at the desk. */
export function Rewards() {
  const list = useApi('/gym/rewards');
  const toast = useToast();
  const [edit, setEdit] = useState(null);

  async function save(e) {
    e.preventDefault();
    const body = { name: edit.name, kind: edit.kind, threshold: Number(edit.threshold), gift: edit.gift, gift_text: edit.gift_text, active: edit.active };
    try {
      if (edit.id) await api.put(`/gym/rewards/${edit.id}`, body);
      else await api.post('/gym/rewards', body);
      toast('Reward saved');
      setEdit(null);
      list.reload();
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  return (
    <section className="panel flush">
      <div className="panel-pad row-between">
        <p className="small muted" style={{ maxWidth: 620 }}>
          Members see their progress in the app and get a "ready to collect" note when they reach a reward. You or a trainer
          hand it over from the member's page. Streak rewards can be earned again with each new streak.
        </p>
        <button className="small" onClick={() => setEdit({ ...blank })}>Add reward</button>
      </div>
      {!list.data ? <Skeleton height={160} /> : list.data.length === 0 ? <Empty title="No rewards yet">Add one, like a free shake for a 30-day streak.</Empty> : (
        <div className="table-wrap">
          <table>
            <thead><tr><th>Reward</th><th>Reached by</th><th>Gift</th><th className="right">Earned</th><th className="right">Handed over</th><th>Status</th></tr></thead>
            <tbody>
              {list.data.map((r) => (
                <tr key={r.id} className="clickable" onClick={() => setEdit({ ...r })}>
                  <td>{r.name}</td>
                  <td className="nowrap">{r.threshold} {r.kind === 'streak' ? 'day streak' : 'visits'}</td>
                  <td className="muted small">{r.gift_text || (r.gift === 'store_item' ? 'A free store item' : '—')}</td>
                  <td className="right num">{r.earned}</td>
                  <td className="right num">{r.given}</td>
                  <td>{r.active ? <span className="badge good">On</span> : <span className="badge">Off</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {edit && (
        <Modal title={edit.id ? `Edit ${edit.name}` : 'New reward'} narrow onClose={() => setEdit(null)}>
          <form className="stack" onSubmit={save}>
            <label className="field">Name<input value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} placeholder="30-day streak" required minLength={2} maxLength={60} /></label>
            <div className="stack-sm">
              <span className="small" style={{ color: 'var(--text-2)', fontWeight: 500 }}>Earned by</span>
              <Segmented label="Earned by" value={edit.kind} onChange={(k) => setEdit({ ...edit, kind: k })} options={[{ value: 'streak', label: 'A streak' }, { value: 'visits', label: 'Total visits' }]} />
            </div>
            <label className="field">{edit.kind === 'streak' ? 'Streak length (days)' : 'Number of visits'}
              <input type="number" min="1" max="1000" value={edit.threshold} onChange={(e) => setEdit({ ...edit, threshold: e.target.value })} required />
            </label>
            <div className="stack-sm">
              <span className="small" style={{ color: 'var(--text-2)', fontWeight: 500 }}>Gift</span>
              <Segmented label="Gift" value={edit.gift} onChange={(g) => setEdit({ ...edit, gift: g })} options={[{ value: 'store_item', label: 'A free store item' }, { value: 'custom', label: 'Something else' }]} />
            </div>
            <label className="field">What they get <span className="hint">Shown to members</span>
              <input value={edit.gift_text} onChange={(e) => setEdit({ ...edit, gift_text: e.target.value })} maxLength={160}
                placeholder={edit.gift === 'store_item' ? 'Any one item from the gym store, free' : '₹500 off the next renewal'} />
            </label>
            {edit.gift === 'store_item' && <p className="small muted">When it's handed over, the member picks an item and one comes off the stock.</p>}
            <label className="check"><input type="checkbox" checked={edit.active} onChange={(e) => setEdit({ ...edit, active: e.target.checked })} />On</label>
            <div className="form-actions">{edit.id && <span className="delete-slot"><DeleteButton path={`/gym/rewards/${edit.id}`} what="this reward" onDone={() => { setEdit(null); list.reload(); }} /></span>}<button type="button" className="ghost" onClick={() => setEdit(null)}>Cancel</button><button>Save reward</button></div>
          </form>
        </Modal>
      )}
    </section>
  );
}
