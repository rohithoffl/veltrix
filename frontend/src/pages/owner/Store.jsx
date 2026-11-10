import { useState } from 'react';
import { DeleteButton, ErrorNote, PageHead, Skeleton, useToast } from '../../components/ui';
import { api } from '../../lib/api';
import { rupees } from '../../lib/format';
import { useApi } from '../../lib/useApi';

export default function Store() {
  const inv = useApi('/shop/inventory');
  const toast = useToast();
  const sections = useApi('/shop/sections');
  const [f, setF] = useState({ name: '', category: 'Drinks', section: 'store', price_inr: '', stock: '' });
  const label = Object.fromEntries((sections.data || []).map((x) => [x.key, x.label]));

  async function patch(id, changes, ok) {
    try {
      await api.patch(`/shop/inventory/${id}`, changes);
      if (ok) toast(ok);
      inv.reload();
    } catch (e) {
      toast(e.message, 'error');
    }
  }
  async function add(e) {
    e.preventDefault();
    try {
      await api.post('/shop/inventory', { ...f, price_inr: Number(f.price_inr), stock: Number(f.stock) });
      toast(`${f.name} added`);
      setF({ name: '', category: f.category, section: f.section, price_inr: '', stock: '' });
      inv.reload();
    } catch (err) {
      toast(err.message, 'error');
    }
  }

  return (
    <>
      <PageHead title="Store" sub="What members can request. Stock drops when a request is closed at the desk. Shelves such as supplements, cafe and marketplace are switched on for your gym by Veltrix." />
      <section className="panel">
        <form className="form-row" onSubmit={add}>
          <label className="field">Item<input value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} required maxLength={120} /></label>
          {(sections.data || []).length > 1 && (
            <label className="field">Shelf
              <select value={f.section} onChange={(e) => setF({ ...f, section: e.target.value })}>
                {sections.data.map((x) => <option key={x.key} value={x.key}>{x.label}</option>)}
              </select>
            </label>
          )}
          <label className="field">Category<input value={f.category} onChange={(e) => setF({ ...f, category: e.target.value })} required maxLength={40} /></label>
          <label className="field">Price (₹)<input type="number" min="0" value={f.price_inr} onChange={(e) => setF({ ...f, price_inr: e.target.value })} required /></label>
          <label className="field">Stock<input type="number" min="0" value={f.stock} onChange={(e) => setF({ ...f, stock: e.target.value })} required /></label>
          <button>Add item</button>
        </form>
      </section>
      {inv.error && <ErrorNote error={inv.error} onRetry={inv.reload} />}
      <section className="panel flush">
        {!inv.data ? <div className="panel-pad"><Skeleton height={220} /></div> : (
          <div className="table-wrap">
            <table>
              <thead><tr><th>Item</th><th>Shelf</th><th>Category</th><th className="right">Price</th><th className="right">Stock</th><th className="right">Sold in 30 days</th><th /></tr></thead>
              <tbody>
                {inv.data.map((i) => (
                  <tr key={i.id} style={{ opacity: i.active ? 1 : 0.5 }}>
                    <td>{i.name}</td>
                    <td className="muted">{label[i.section] || i.section}</td>
                    <td className="muted">{i.category}</td>
                    <td className="right">
                      <input aria-label={`Price of ${i.name}`} type="number" min="0" defaultValue={i.price_inr} key={`p${i.price_inr}`} style={{ width: 96, textAlign: 'right', minHeight: 36, padding: '6px 10px' }}
                        onBlur={(e) => Number(e.target.value) !== i.price_inr && patch(i.id, { price_inr: Number(e.target.value) }, `${i.name} now ${rupees(e.target.value)}`)} />
                    </td>
                    <td className="right">
                      <input aria-label={`Stock of ${i.name}`} type="number" min="0" defaultValue={i.stock} key={`s${i.stock}`} style={{ width: 84, textAlign: 'right', minHeight: 36, padding: '6px 10px', borderColor: i.stock <= 3 ? 'var(--warn)' : undefined }}
                        onBlur={(e) => Number(e.target.value) !== i.stock && patch(i.id, { stock: Number(e.target.value) }, 'Stock updated')} />
                    </td>
                    <td className="right num">{i.sold_30d}</td>
                    <td className="right"><span className="row" style={{ justifyContent: 'flex-end', gap: 4 }}>
                      <button className="quiet small" onClick={() => patch(i.id, { active: !i.active }, i.active ? `${i.name} hidden from members` : `${i.name} back on sale`)}>{i.active ? 'Hide' : 'Show'}</button>
                      <DeleteButton small path={`/shop/inventory/${i.id}`} what={i.name} onDone={inv.reload} />
                    </span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}
