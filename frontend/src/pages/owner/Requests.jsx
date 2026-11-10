import { useState } from 'react';
import { Empty, ErrorNote, Modal, PageHead, Segmented, Skeleton, useToast } from '../../components/ui';
import { api } from '../../lib/api';
import { date, rupees } from '../../lib/format';
import { useApi } from '../../lib/useApi';

const LABEL = { requested: 'Waiting', closed: 'Closed', cancelled: 'Cancelled' };

function CloseModal({ order, onClose, onDone }) {
  const toast = useToast();
  const [method, setMethod] = useState('cash');
  const [reference, setReference] = useState('');
  const [busy, setBusy] = useState(false);
  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    try {
      await api.post(`/shop/orders/${order.id}/close`, { method, reference });
      toast('Request closed and payment recorded');
      onDone();
    } catch (err) {
      toast(err.message, 'error');
      setBusy(false);
    }
  }
  return (
    <Modal title="Close this request" subtitle={`${order.member_name}: ${rupees(order.total_paise / 100)}`} narrow onClose={onClose}>
      <form className="stack" onSubmit={submit}>
        <p className="small muted">Close it only after you have handed over the items and received the payment.</p>
        <label className="field">How did they pay?
          <select value={method} onChange={(e) => setMethod(e.target.value)}>
            <option value="cash">Cash</option><option value="upi">UPI (scanner)</option><option value="card">Card</option>
          </select>
        </label>
        {method === 'upi' && <label className="field">UPI reference (optional)<input value={reference} maxLength={80} onChange={(e) => setReference(e.target.value)} /></label>}
        <button disabled={busy}>{busy ? 'Saving…' : `Items handed over, ${rupees(order.total_paise / 100)} received`}</button>
      </form>
    </Modal>
  );
}

export default function Requests() {
  const [status, setStatus] = useState('requested');
  const list = useApi(`/shop/orders?status=${status}`, { poll: status === 'requested' ? 20000 : 0 });
  const toast = useToast();
  const [closing, setClosing] = useState(null);

  async function decline(o) {
    if (!window.confirm(`Decline ${o.member_name}'s request? The member will see it as cancelled.`)) return;
    try {
      await api.post(`/shop/orders/${o.id}/decline`);
      toast('Request declined');
    } catch (e) {
      toast(e.message, 'error');
    }
    list.reload();
  }

  return (
    <>
      <PageHead title="Requests" sub="Members ask for items here. Hand them over, take the payment, then close the request." />
      <Segmented label="Show" value={status} onChange={setStatus} options={[{ value: 'requested', label: 'Waiting' }, { value: 'closed', label: 'Closed' }, { value: 'cancelled', label: 'Cancelled' }]} />
      {list.error && <ErrorNote error={list.error} onRetry={list.reload} />}
      {!list.data ? <Skeleton height={160} /> : list.data.length === 0 ? (
        <Empty title={status === 'requested' ? 'No requests waiting' : 'Nothing here'}>New requests from members appear here and in the menu count.</Empty>
      ) : (
        <div className="grid-3">
          {list.data.map((o) => (
            <div key={o.id} className="panel stack-sm">
              <div className="row-between">
                <strong>{o.member_name}{o.member_code ? ` (${o.member_code})` : ''}</strong>
                <span className={`badge ${o.status === 'requested' ? 'orchid' : ''}`}>{LABEL[o.status]}</span>
              </div>
              <ul className="stack-sm" style={{ margin: 0, paddingLeft: 18 }}>
                {o.lines.map((l, i) => <li key={i}>{l.qty} x {l.name}</li>)}
              </ul>
              {o.note && <span className="small">Note: {o.note}</span>}
              <div className="row-between">
                <span className="muted">To collect: <strong>{rupees(o.total_paise / 100)}</strong></span>
                <span className="tiny faint">{date(o.created_at)}</span>
              </div>
              {o.status === 'requested' && (
                <div className="row">
                  <button className="small" onClick={() => setClosing(o)}>Handed over and paid</button>
                  <button className="quiet small" onClick={() => decline(o)}>Decline</button>
                </div>
              )}
              {o.status === 'cancelled' && <span className="tiny faint">{o.cancelled_by === 'member' ? 'Cancelled by the member' : 'Declined by the desk'}</span>}
            </div>
          ))}
        </div>
      )}
      {closing && <CloseModal order={closing} onClose={() => setClosing(null)} onDone={() => { setClosing(null); list.reload(); }} />}
    </>
  );
}
