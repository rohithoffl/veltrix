import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Icon } from '../../components/Icon';
import { Empty, ErrorNote, Modal, PageHead, PageSkeleton, Segmented, Tabs, useToast } from '../../components/ui';
import { api, openPdf } from '../../lib/api';
import { date, paise } from '../../lib/format';
import { useApi } from '../../lib/useApi';

const KINDS = [
  { value: 'trial', label: 'Trial' }, { value: 'subscription', label: 'Subscription' },
  { value: 'setup', label: 'Setup' }, { value: 'other', label: 'Other' },
];
const STATUS = { issued: ['Unpaid', 'warn'], paid: ['Paid', 'good'], void: ['Cancelled', ''] };
const iso = (d) => d.toLocaleDateString('en-CA');
const todayIso = () => iso(new Date());
const plusDays = (n) => { const d = new Date(); d.setDate(d.getDate() + n); return iso(d); };
const oneMonth = () => { const d = new Date(); d.setMonth(d.getMonth() + 1); d.setDate(d.getDate() - 1); return iso(d); };
const SETUP_LINE = { description: 'One-time setup and onboarding', qty: '1', price: '' };

/** Starting lines and period for each kind of invoice, from what is already saved about the gym. */
function preset(kind, gym) {
  if (kind === 'trial') {
    const ends = gym.trial_ends_on || gym.pro_until || plusDays(14);
    const days = Math.max(1, Math.round((new Date(`${ends}T00:00:00`) - new Date(`${todayIso()}T00:00:00`)) / 86400000));
    return { lines: [{ description: `Veltrix free trial, ${days} days`, qty: '1', price: '0' }], from: todayIso(), to: ends };
  }
  if (kind === 'subscription') {
    return { lines: [{ description: 'Veltrix subscription, 1 month', qty: '1', price: gym.monthly_fee_inr ? String(gym.monthly_fee_inr) : '' }],
      from: todayIso(), to: gym.paid_until && gym.paid_until > todayIso() ? gym.paid_until : oneMonth() };
  }
  if (kind === 'setup') return { lines: [{ ...SETUP_LINE }], from: '', to: '' };
  return { lines: [{ description: '', qty: '1', price: '' }], from: '', to: '' };
}

const lineAmount = (l) => Math.max(0, Math.round(Number(l.qty) || 0)) * Math.max(0, Math.round(Number(l.price) || 0)) * 100;

/** Sends the invoice to the gym on WhatsApp: asks the server for the link, then opens the chat with the message filled in. */
async function sendOnWhatsApp(id, toast) {
  try {
    const share = await api.post(`/platform/invoices/${id}/share`);
    if (!share.whatsapp_url) return toast('No valid phone number is saved for this gym. Add it under Details and branding.', 'error');
    window.open(share.whatsapp_url, '_blank', 'noopener');
  } catch (e) {
    toast(e.message, 'error');
  }
}

// ------------------------------------------------------------------ make an invoice

export function InvoiceModal({ gym, kind: startKind = 'subscription', onClose, onDone }) {
  const toast = useToast();
  const biz = useApi('/platform/business');
  const [kind, setKind] = useState(startKind);
  const first = preset(startKind, gym);
  const [lines, setLines] = useState(first.lines);
  const [touched, setTouched] = useState(false);
  const [f, setF] = useState({
    issued_on: todayIso(), due_on: '', period_from: first.from, period_to: first.to, notes: '', igst: false, gst_rate: null,
    bill_to_name: gym.name, bill_to_phone: gym.business?.phone || '', bill_to_address: gym.business?.address || '', bill_to_gstin: gym.business?.gstin || '',
  });
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);

  function pickKind(k) {
    setKind(k);
    if (!touched) {
      const p = preset(k, gym);
      setLines(p.lines);
      setF((x) => ({ ...x, period_from: p.from, period_to: p.to }));
    }
  }
  function setLine(i, patch) {
    setTouched(true);
    setLines((ls) => ls.map((l, j) => (j === i ? { ...l, ...patch } : l)));
  }

  if (!biz.data) return <Modal title="New invoice" onClose={onClose} narrow>{biz.error ? <ErrorNote error={biz.error} onRetry={biz.reload} /> : <PageSkeleton />}</Modal>;
  const hasGst = Boolean(biz.data.gstin);
  const rate = hasGst ? Number(f.gst_rate ?? biz.data.gst_rate) || 0 : 0;
  const taxable = lines.reduce((a, l) => a + lineAmount(l), 0);
  const tax = Math.round((taxable * Math.round(rate * 100)) / 10000);

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    try {
      const out = await api.post(`/platform/gyms/${gym.id}/invoices`, {
        kind, issued_on: f.issued_on || null, due_on: f.due_on || null, period_from: f.period_from || null, period_to: f.period_to || null,
        lines: lines.map((l) => ({ description: l.description, qty: Math.round(Number(l.qty) || 1), unit_price_inr: Math.round(Number(l.price) || 0) })),
        gst_rate: rate, igst: hasGst && rate > 0 && f.igst, notes: f.notes,
        bill_to_name: f.bill_to_name, bill_to_phone: f.bill_to_phone, bill_to_address: f.bill_to_address, bill_to_gstin: f.bill_to_gstin.trim().toUpperCase(),
      });
      setResult(out);
      onDone?.();
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      setBusy(false);
    }
  }

  if (result) {
    return (
      <Modal title={`Invoice ${result.number} is ready`} subtitle={`${paise(result.total_paise)} for ${gym.name}`} narrow onClose={onClose}>
        <div className="stack">
          {result.status === 'paid' && <p className="small muted">Nothing to collect on this one, so it is already marked paid.</p>}
          <div className="row">
            {result.share.whatsapp_url
              ? <a className="btn" href={result.share.whatsapp_url} target="_blank" rel="noreferrer"><Icon name="whatsapp" size={16} className="" />Send on WhatsApp</a>
              : <span className="small muted">No valid phone number is saved for this gym, so copy the message instead.</span>}
            <button className="secondary" onClick={() => openPdf(`/platform/invoices/${result.id}.pdf`, `${result.number}.pdf`).catch((e) => toast(e.message, 'error'))}>View PDF</button>
            <button className="ghost" onClick={() => navigator.clipboard?.writeText(result.share.message).then(() => toast('Message copied'), () => toast('Could not copy', 'error'))}>Copy message</button>
          </div>
          <pre style={{ background: 'var(--bg-deep)', padding: 14, borderRadius: 12, whiteSpace: 'pre-wrap', overflowWrap: 'anywhere', fontFamily: 'var(--font)', fontSize: 13 }}>{result.share.message}</pre>
          <p className="tiny muted">WhatsApp opens with this message ready; tap send there. The link opens the PDF without signing in and works for {result.share.expires_in_days} days.</p>
          <div className="form-actions"><button onClick={onClose}>Done</button></div>
        </div>
      </Modal>
    );
  }

  return (
    <Modal title="New invoice" subtitle={`To ${gym.name}. Enter prices before GST.`} onClose={onClose}>
      <form className="stack" onSubmit={submit}>
        <Segmented label="Invoice for" options={KINDS} value={kind} onChange={pickKind} />

        <div className="stack-sm">
          <span className="small" style={{ color: 'var(--text-2)', fontWeight: 500 }}>What you are charging</span>
          {lines.map((l, i) => (
            <div className="line-row" key={i}>
              <label className="field">{i === 0 && <span className="tiny muted">Description</span>}
                <input aria-label="Description" value={l.description} onChange={(e) => setLine(i, { description: e.target.value })} required maxLength={200} /></label>
              <label className="field">{i === 0 && <span className="tiny muted">Qty</span>}
                <input aria-label="Quantity" type="number" min="1" max="1000" value={l.qty} onChange={(e) => setLine(i, { qty: e.target.value })} required /></label>
              <label className="field">{i === 0 && <span className="tiny muted">Price each (₹)</span>}
                <input aria-label="Price each in rupees" type="number" min="0" step="1" value={l.price} onChange={(e) => setLine(i, { price: e.target.value })} required /></label>
              <button type="button" className="ghost icon" aria-label="Remove line" disabled={lines.length === 1} onClick={() => { setTouched(true); setLines(lines.filter((_, j) => j !== i)); }}>
                <Icon name="close" size={16} className="" /></button>
            </div>
          ))}
          <div className="row">
            <button type="button" className="quiet small" disabled={lines.length >= 12} onClick={() => { setTouched(true); setLines([...lines, { ...SETUP_LINE }]); }}>+ Setup fee</button>
            <button type="button" className="quiet small" disabled={lines.length >= 12} onClick={() => { setTouched(true); setLines([...lines, { description: '', qty: '1', price: '' }]); }}>+ Another line</button>
          </div>
        </div>

        <div className="form-grid" style={{ alignItems: 'end' }}>
          <label className="field">Invoice date<input type="date" value={f.issued_on} onChange={(e) => setF({ ...f, issued_on: e.target.value })} required /></label>
          <label className="field">Due by <span className="hint">Optional</span><input type="date" value={f.due_on} min={f.issued_on || undefined} onChange={(e) => setF({ ...f, due_on: e.target.value })} /></label>
          <label className="field">Covers from<input type="date" value={f.period_from} onChange={(e) => setF({ ...f, period_from: e.target.value })} /></label>
          <label className="field">Covers until <span className="hint">Moves "paid until" when paid</span><input type="date" value={f.period_to} min={f.period_from || undefined} onChange={(e) => setF({ ...f, period_to: e.target.value })} /></label>
        </div>

        {hasGst ? (
          <div className="form-grid">
            <label className="field">GST (%)<input type="number" min="0" max="28" step="0.01" value={f.gst_rate ?? biz.data.gst_rate} onChange={(e) => setF({ ...f, gst_rate: e.target.value })} /></label>
            <label className="check" style={{ alignSelf: 'end', paddingBottom: 10 }}><input type="checkbox" checked={f.igst} disabled={rate === 0} onChange={(e) => setF({ ...f, igst: e.target.checked })} />Customer is in another state (IGST)</label>
          </div>
        ) : (
          <p className="small muted">No GST is added, because no GSTIN is saved yet. Add yours under Invoices, Your details, if you are registered.</p>
        )}

        <details>
          <summary className="small" style={{ cursor: 'pointer' }}>Billed to: {f.bill_to_name}</summary>
          <div className="stack" style={{ marginTop: 12 }}>
            <div className="form-grid">
              <label className="field">Name<input value={f.bill_to_name} onChange={(e) => setF({ ...f, bill_to_name: e.target.value })} required maxLength={160} /></label>
              <label className="field">WhatsApp number<input value={f.bill_to_phone} onChange={(e) => setF({ ...f, bill_to_phone: e.target.value })} maxLength={30} inputMode="tel" /></label>
              <label className="field">GSTIN <span className="hint">Optional</span><input value={f.bill_to_gstin} onChange={(e) => setF({ ...f, bill_to_gstin: e.target.value.toUpperCase() })} maxLength={15} /></label>
            </div>
            <label className="field">Address<input value={f.bill_to_address} onChange={(e) => setF({ ...f, bill_to_address: e.target.value })} maxLength={300} /></label>
          </div>
        </details>

        <label className="field">Note on the invoice <span className="hint">Optional</span><textarea value={f.notes} onChange={(e) => setF({ ...f, notes: e.target.value })} maxLength={600} rows={2} /></label>

        <div className="panel stack-sm" style={{ alignItems: 'flex-end' }}>
          <span className="small muted">Before GST {paise(taxable)}</span>
          {hasGst && <span className="small muted">GST {rate}% {paise(tax)}</span>}
          <strong className="num" style={{ fontSize: 20 }}>Total {paise(taxable + tax)}</strong>
        </div>
        <div className="form-actions"><button disabled={busy}>{busy ? 'Creating…' : 'Create invoice'}</button></div>
      </form>
    </Modal>
  );
}

// ------------------------------------------------------------------ one gym's invoices

function MarkPaid({ invoice, onClose, onDone }) {
  const toast = useToast();
  const [f, setF] = useState({ method: 'upi', reference: '', paid_on: todayIso(), extend_paid_until: Boolean(invoice.period_to) });
  const [busy, setBusy] = useState(false);
  async function save(e) {
    e.preventDefault();
    setBusy(true);
    try {
      await api.post(`/platform/invoices/${invoice.id}/mark-paid`, { method: f.method, reference: f.reference, paid_on: f.paid_on || null, extend_paid_until: f.extend_paid_until });
      toast('Marked paid and the payment is recorded');
      onDone();
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal title={`Mark ${invoice.number} paid`} subtitle={`${paise(invoice.total_paise)} from ${invoice.bill_to_name}. This also records the payment.`} narrow onClose={onClose}>
      <form className="stack" onSubmit={save}>
        <div className="form-grid">
          <label className="field">Received on<input type="date" value={f.paid_on} onChange={(e) => setF({ ...f, paid_on: e.target.value })} /></label>
          <label className="field">Method
            <select value={f.method} onChange={(e) => setF({ ...f, method: e.target.value })}>{['upi', 'bank', 'cash', 'card', 'razorpay', 'other'].map((m) => <option key={m} value={m}>{m}</option>)}</select></label>
        </div>
        <label className="field">Reference <span className="hint">UTR or receipt number</span><input value={f.reference} onChange={(e) => setF({ ...f, reference: e.target.value })} maxLength={120} /></label>
        <label className="check"><input type="checkbox" checked={f.extend_paid_until} onChange={(e) => setF({ ...f, extend_paid_until: e.target.checked })} />Move "paid until" to the end of the period this covers</label>
        <div className="form-actions"><button disabled={busy}>{busy ? 'Saving…' : 'Mark paid'}</button></div>
      </form>
    </Modal>
  );
}

function CancelInvoice({ invoice, onClose, onDone }) {
  const toast = useToast();
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  async function save(e) {
    e.preventDefault();
    setBusy(true);
    try {
      await api.post(`/platform/invoices/${invoice.id}/void`, { reason });
      toast('Invoice cancelled');
      onDone();
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal title={`Cancel ${invoice.number}?`} subtitle="The number stays used and the invoice is kept for your records. Links already sent stop working." narrow onClose={onClose}>
      <form className="stack" onSubmit={save}>
        <label className="field">Reason<input value={reason} onChange={(e) => setReason(e.target.value)} required minLength={3} maxLength={300} placeholder="For example: wrong amount, issued again" /></label>
        <div className="form-actions"><button className="danger" disabled={busy}>{busy ? 'Cancelling…' : 'Cancel invoice'}</button></div>
      </form>
    </Modal>
  );
}

function InvoiceTable({ rows, onChanged, showGym = false }) {
  const toast = useToast();
  const [paying, setPaying] = useState(null);
  const [cancelling, setCancelling] = useState(null);
  return (
    <>
      <div className="table-wrap">
        <table>
          <thead><tr><th>Invoice</th>{showGym && <th>Gym</th>}<th>Date</th><th>For</th><th className="right">Total</th><th>Status</th><th /></tr></thead>
          <tbody>
            {rows.map((i) => {
              const [label, tone] = STATUS[i.status] || [i.status, ''];
              return (
                <tr key={i.id}>
                  <td><strong>{i.number}</strong></td>
                  {showGym && <td>{i.tenant_id ? <Link to={`/gyms/${i.tenant_id}`}>{i.bill_to_name}</Link> : <span className="muted">{i.bill_to_name} (gym removed)</span>}</td>}
                  <td className="muted small">{date(i.issued_on)}</td>
                  <td className="muted small">{(KINDS.find((k) => k.value === i.kind) || {}).label}</td>
                  <td className="right num">{paise(i.total_paise)}</td>
                  <td><span className={`badge ${tone}`}>{label}</span></td>
                  <td className="right" style={{ whiteSpace: 'nowrap' }}>
                    <button className="quiet small" onClick={() => openPdf(`/platform/invoices/${i.id}.pdf`, `${i.number}.pdf`).catch((e) => toast(e.message, 'error'))}>PDF</button>
                    {i.status !== 'void' && <button className="quiet small" onClick={() => sendOnWhatsApp(i.id, toast)}>WhatsApp</button>}
                    {i.status === 'issued' && i.tenant_id && <button className="quiet small" onClick={() => setPaying(i)}>Mark paid</button>}
                    {i.status === 'issued' && <button className="quiet small" onClick={() => setCancelling(i)}>Cancel</button>}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {paying && <MarkPaid invoice={paying} onClose={() => setPaying(null)} onDone={() => { setPaying(null); onChanged(); }} />}
      {cancelling && <CancelInvoice invoice={cancelling} onClose={() => setCancelling(null)} onDone={() => { setCancelling(null); onChanged(); }} />}
    </>
  );
}

/** The Invoices tab of a gym. `startKind` opens the new-invoice form straight away (used right after onboarding). */
export function GymInvoices({ gym, reload, startKind }) {
  const list = useApi(`/platform/gyms/${gym.id}/invoices`);
  const [making, setMaking] = useState(startKind || null);
  const changed = () => { list.reload(); reload(); };
  return (
    <div className="stack-lg">
      <section className="panel stack">
        <div className="row-between">
          <div><h3>Invoices to {gym.name}</h3><p className="small muted" style={{ marginTop: 4 }}>Make an invoice for the trial, the subscription and the setup fee, then send it on WhatsApp to the number saved for this gym.</p></div>
          <button onClick={() => setMaking('subscription')}><Icon name="plus" size={16} className="" />New invoice</button>
        </div>
        {list.error && <ErrorNote error={list.error} onRetry={list.reload} />}
        {list.data && list.data.length === 0 && <p className="muted">No invoices yet.</p>}
        {list.data && list.data.length > 0 && <InvoiceTable rows={list.data} onChanged={changed} />}
      </section>
      {making && <InvoiceModal gym={gym} kind={making} onClose={() => setMaking(null)} onDone={list.reload} />}
    </div>
  );
}

// ------------------------------------------------------------------ all invoices, and Veltrix's own details

function BusinessForm() {
  const toast = useToast();
  const b = useApi('/platform/business');
  const [f, setF] = useState(null);
  const [busy, setBusy] = useState(false);
  if (!b.data) return b.error ? <ErrorNote error={b.error} onRetry={b.reload} /> : <PageSkeleton />;
  const v = f || { ...b.data };
  const set = (patch) => setF({ ...v, ...patch });
  async function save(e) {
    e.preventDefault();
    setBusy(true);
    try {
      const { updated_at, ...body } = v;
      await api.put('/platform/business', { ...body, gstin: v.gstin.trim().toUpperCase(), invoice_prefix: v.invoice_prefix.trim().toUpperCase(), gst_rate: Number(v.gst_rate) });
      toast('Saved. New invoices use these details.');
      setF(null);
      b.reload();
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      setBusy(false);
    }
  }
  return (
    <form className="panel stack" onSubmit={save}>
      <div><h3>Your business details</h3><p className="small muted" style={{ marginTop: 4 }}>Printed on every invoice you make. An invoice keeps the details it was made with, so changing them here does not alter old invoices.</p></div>
      <div className="form-grid">
        <label className="field">Business name<input value={v.name} onChange={(e) => set({ name: e.target.value })} required minLength={2} maxLength={120} /></label>
        <label className="field">Phone<input value={v.phone} onChange={(e) => set({ phone: e.target.value })} maxLength={30} /></label>
        <label className="field">Email<input type="email" value={v.email} onChange={(e) => set({ email: e.target.value })} maxLength={160} /></label>
        <label className="field">GSTIN <span className="hint">Empty = no GST on your invoices</span><input value={v.gstin} onChange={(e) => set({ gstin: e.target.value.toUpperCase() })} maxLength={15} /></label>
        <label className="field">Default GST (%)<input type="number" min="0" max="28" step="0.01" value={v.gst_rate} onChange={(e) => set({ gst_rate: e.target.value })} /></label>
        <label className="field">Number prefix <span className="hint">Up to 4 letters or digits</span><input value={v.invoice_prefix} onChange={(e) => set({ invoice_prefix: e.target.value.toUpperCase() })} maxLength={4} required /></label>
        <label className="field">UPI ID <span className="hint">Shown under "How to pay"</span><input value={v.upi_id} onChange={(e) => set({ upi_id: e.target.value })} maxLength={80} /></label>
      </div>
      <label className="field">Address<input value={v.address} onChange={(e) => set({ address: e.target.value })} maxLength={300} /></label>
      <label className="field">Bank details <span className="hint">Account name, number and IFSC, as you want them printed</span><textarea rows={3} value={v.bank_details} onChange={(e) => set({ bank_details: e.target.value })} maxLength={400} /></label>
      <label className="field">Terms <span className="hint">For example: payable within 7 days</span><textarea rows={2} value={v.terms} onChange={(e) => set({ terms: e.target.value })} maxLength={600} /></label>
      <div className="form-actions"><button disabled={busy || !f}>{busy ? 'Saving…' : 'Save details'}</button></div>
    </form>
  );
}

export default function Invoices() {
  const [tab, setTab] = useState('list');
  const [status, setStatus] = useState('');
  const list = useApi(`/platform/invoices${status ? `?status=${status}` : ''}`);
  return (
    <>
      <PageHead title="Invoices" sub="What you have billed gyms. Make a new one from the gym's own page." />
      <Tabs value={tab} onChange={setTab} tabs={[{ key: 'list', label: 'Invoices' }, { key: 'details', label: 'Your details' }]} />
      {tab === 'details' && <BusinessForm />}
      {tab === 'list' && (
        <section className="panel stack">
          <Segmented label="Show" value={status} onChange={setStatus} options={[{ value: '', label: 'All' }, { value: 'issued', label: 'Unpaid' }, { value: 'paid', label: 'Paid' }, { value: 'void', label: 'Cancelled' }]} />
          {list.error && <ErrorNote error={list.error} onRetry={list.reload} />}
          {!list.data && !list.error && <PageSkeleton />}
          {list.data && list.data.length === 0 && <Empty title="No invoices here">Open a gym, go to its Invoices tab and make one.</Empty>}
          {list.data && list.data.length > 0 && <InvoiceTable rows={list.data} onChanged={list.reload} showGym />}
        </section>
      )}
    </>
  );
}
