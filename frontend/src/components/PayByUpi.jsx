import { useEffect, useState } from 'react';
import QRCode from 'qrcode';
import { ErrorNote, Modal } from './ui';
import { rupees } from '../lib/format';
import { useApi } from '../lib/useApi';

/** UPI deep link. With an amount the payer's app opens with it filled in; the note helps the desk match the payment. */
export function upiLink({ upi_id, upi_name }, amount, note) {
  const q = [`pa=${encodeURIComponent(upi_id)}`, `pn=${encodeURIComponent(upi_name || '')}`, 'cu=INR'];
  if (amount > 0) q.push(`am=${Number(amount).toFixed(2)}`);
  if (note) q.push(`tn=${encodeURIComponent(note.slice(0, 50))}`);
  return `upi://pay?${q.join('&')}`;
}

/**
 * Shows the gym's UPI scanner so a member can pay by scanning. Nothing here confirms the payment: the desk checks
 * it arrived and records it, which is when the membership or order is completed.
 */
export function PayByUpi({ amount, note, title = 'Pay by UPI', then, onClose }) {
  const pay = useApi('/gym/pay');
  const [qr, setQr] = useState(null);
  const p = pay.data;
  const link = p?.upi_id ? upiLink(p, amount, note) : null;
  useEffect(() => {
    if (!link) return;
    let live = true;
    QRCode.toDataURL(link, { width: 280, margin: 1 }).then((u) => live && setQr(u)).catch(() => {});
    return () => { live = false; };
  }, [link]);
  const image = link ? qr : p?.qr_image;
  return (
    <Modal title={title} subtitle={amount > 0 ? `Amount: ${rupees(amount)}` : undefined} narrow onClose={onClose}>
      {pay.error && <ErrorNote error={pay.error} onRetry={pay.reload} />}
      {p && !p.enabled && <p className="muted">This gym hasn't added its UPI scanner yet. Please pay at the front desk.</p>}
      {p?.enabled && (
        <div className="stack" style={{ alignItems: 'center', textAlign: 'center' }}>
          {image && <img src={image} alt={`UPI scanner for ${p.gym_name}`} width={240} height={240} style={{ background: '#fff', padding: 8, borderRadius: 12, objectFit: 'contain' }} />}
          {p.upi_id && <span className="small muted">UPI ID: <strong>{p.upi_id}</strong></span>}
          {!link && amount > 0 && <span className="small">Enter {rupees(amount)} in your app.</span>}
          {link && <a className="button secondary small" href={link}>Open my UPI app</a>}
          <p className="small muted">{then || 'After you pay, show the confirmation to the front desk. They will confirm it and update your account.'}</p>
        </div>
      )}
    </Modal>
  );
}
