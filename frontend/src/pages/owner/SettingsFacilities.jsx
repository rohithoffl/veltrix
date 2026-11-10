import { useState } from 'react';
import { DeleteButton, Empty, Modal, Skeleton, useToast } from '../../components/ui';
import { api } from '../../lib/api';
import { useApi } from '../../lib/useApi';

/** The facilities a gym has (Steam, Sauna, Ice bath...). Which package includes which is set in Packages. */
export function Facilities() {
  const list = useApi('/gym/facilities');
  const toast = useToast();
  const [edit, setEdit] = useState(null);

  async function save(e) {
    e.preventDefault();
    try {
      if (edit.id) await api.put(`/gym/facilities/${edit.id}`, { name: edit.name, active: edit.active });
      else await api.post('/gym/facilities', { name: edit.name, active: edit.active });
      toast('Facility saved');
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
          Add what your gym offers, like Steam or Sauna. Then open a package under Packages and choose which facilities it includes
          and how many visits the member gets (for example 15 visits, within 15 days of the first one). Your desk records each visit
          on the Facilities page.
        </p>
        <button className="small" onClick={() => setEdit({ name: '', active: true })}>Add facility</button>
      </div>
      {!list.data ? <Skeleton height={140} /> : list.data.length === 0 ? <Empty title="No facilities yet">Add Steam to begin.</Empty> : (
        <div className="table-wrap">
          <table>
            <thead><tr><th>Facility</th><th className="right">Packages</th><th className="right">Today</th><th className="right">All visits</th><th>Status</th></tr></thead>
            <tbody>
              {list.data.map((f) => (
                <tr key={f.id} className="clickable" onClick={() => setEdit({ ...f })}>
                  <td>{f.name}</td>
                  <td className="right num">{f.packages}</td>
                  <td className="right num">{f.today}</td>
                  <td className="right num">{f.total_visits}</td>
                  <td>{f.active ? <span className="badge good">On</span> : <span className="badge">Off</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {edit && (
        <Modal title={edit.id ? `Edit ${edit.name}` : 'New facility'} narrow onClose={() => setEdit(null)}>
          <form className="stack" onSubmit={save}>
            <label className="field">Name<input value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} required maxLength={60} placeholder="Steam" /></label>
            <label className="check"><input type="checkbox" checked={edit.active} onChange={(e) => setEdit({ ...edit, active: e.target.checked })} />On <span className="small muted">Switch off to stop visits without deleting history.</span></label>
            <div className="form-actions">
              {edit.id && edit.total_visits === 0 && <span className="delete-slot"><DeleteButton path={`/gym/facilities/${edit.id}`} what="this facility" onDone={() => { setEdit(null); list.reload(); }} /></span>}
              <button type="button" className="ghost" onClick={() => setEdit(null)}>Cancel</button><button>Save facility</button>
            </div>
          </form>
        </Modal>
      )}
    </section>
  );
}
