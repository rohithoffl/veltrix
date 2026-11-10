import { useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Icon } from '../../components/Icon';
import { RecordPaymentModal } from '../../components/PaymentForm';
import { Empty, ErrorNote, PageHead, Person, Skeleton, useToast } from '../../components/ui';
import { api, openPdf } from '../../lib/api';
import { METHOD_LABEL, PURPOSE_LABEL, dateTime, paise, paiseExact } from '../../lib/format';
import { useApi } from '../../lib/useApi';

const iso = (d) => d.toLocaleDateString('en-CA');

export default function Billing() {
  const [params, setParams] = useSearchParams();
  const toast = useToast();
  async function sendInvoice(id) {
    try {
      const share = await api.post(`/billing/invoices/${id}/share`);
      if (!share.whatsapp_url) return toast('This invoice has no phone number to send to.', 'error');
      window.open(share.whatsapp_url, '_blank', 'noopener');
    } catch (e) {
      toast(e.message, 'error');
    }
  }
  const now = new Date();
  const [range, setRange] = useState({ from: iso(new Date(now.getFullYear(), now.getMonth(), 1)), to: iso(now), method: '', purpose: '' });
  const qs = new URLSearchParams({ date_from: range.from, date_to: range.to, page_size: '200' });
  if (range.method) qs.set('method', range.method);
  if (range.purpose) qs.set('purpose', range.purpose);
  const list = useApi(`/billing/payments?${qs}`);
  const recording = params.get('record') === '1';
  const settings = useApi('/gym/settings');

  return (
    <>
      <PageHead title="Billing" sub="Every payment, with a GST invoice for memberships and personal training.">
        <button onClick={() => setParams({ record: '1' })}>Record payment</button>
      </PageHead>

      {settings.data && !settings.data.gstin && (
        <div className="alert info">Your gym has no GSTIN saved, so members get receipts without GST. Add it in Settings to issue tax invoices.</div>
      )}
      {settings.data && !settings.data.payments_enabled && (
        <div className="alert info">Online payments are off until Razorpay is connected. Members pay at the desk and you record it here.</div>
      )}

      <section className="panel">
        <div className="form-grid">
          <label className="field">From<input type="date" value={range.from} max={range.to} onChange={(e) => setRange({ ...range, from: e.target.value })} /></label>
          <label className="field">To<input type="date" value={range.to} min={range.from} onChange={(e) => setRange({ ...range, to: e.target.value })} /></label>
          <label className="field">Method
            <select value={range.method} onChange={(e) => setRange({ ...range, method: e.target.value })}>
              <option value="">All methods</option>
              {Object.entries(METHOD_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </label>
          <label className="field">For
            <select value={range.purpose} onChange={(e) => setRange({ ...range, purpose: e.target.value })}>
              <option value="">Everything</option>
              {Object.entries(PURPOSE_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
          </label>
        </div>
      </section>

      {list.error && <ErrorNote error={list.error} onRetry={list.reload} />}
      {list.data && (
        <section className="kpi-strip" style={{ gridTemplateColumns: 'repeat(3, minmax(0,1fr))' }}>
          <div className="kpi"><span className="label">Received</span><span className="value">{paise(list.data.total_paise)}</span></div>
          <div className="kpi"><span className="label">Payments</span><span className="value">{list.data.count}</span></div>
          <div className="kpi"><span className="label">Refunded</span><span className="value">{paise(list.data.refunded_paise)}</span></div>
        </section>
      )}

      <section className="panel flush">
        {!list.data ? <div className="panel-pad stack-sm">{[0, 1, 2, 3].map((i) => <Skeleton key={i} height={44} />)}</div>
          : list.data.items.length === 0 ? <Empty title="No payments in this range">Change the dates, or record a payment taken at the desk.</Empty> : (
            <div className="table-wrap">
              <table>
                <thead><tr><th>Paid</th><th>Member</th><th>For</th><th>Method</th><th className="right">Amount</th><th>Invoice</th></tr></thead>
                <tbody>
                  {list.data.items.map((p) => (
                    <tr key={p.id}>
                      <td className="nowrap">{dateTime(p.paid_at)}</td>
                      <td><Person name={p.full_name} sub={p.member_code} /></td>
                      <td>{p.description}{p.reference && <span className="tiny faint" style={{ display: 'block' }}>Ref {p.reference}</span>}
                        {p.status !== 'paid' && <span className={`badge ${p.status === 'refunded' ? '' : 'warn'}`} style={{ marginLeft: 6 }}>{p.status.replace(/_/g, ' ')}</span>}</td>
                      <td>{METHOD_LABEL[p.method]}</td>
                      <td className="right num nowrap">{paiseExact(p.amount_paise)}</td>
                      <td>{p.invoice_id ? (
                        <button className="quiet small" onClick={() => openPdf(`/billing/invoices/${p.invoice_id}.pdf`, `${p.invoice_number}.pdf`).catch((e) => toast(e.message, 'error'))}>
                          <Icon name="download" size={15} className="" />{p.invoice_number}
                        </button>
                      ) : <span className="faint small">—</span>}
                        {p.invoice_id && (
                          <button className="quiet small" aria-label={`Send invoice ${p.invoice_number} on WhatsApp`} title="Send on WhatsApp"
                            onClick={() => sendInvoice(p.invoice_id)}><Icon name="whatsapp" size={15} className="" /></button>
                        )}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
      </section>
      {recording && <RecordPaymentModal onClose={() => setParams({})} onDone={() => list.reload()} />}
    </>
  );
}
