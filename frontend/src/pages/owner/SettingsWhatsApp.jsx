import { useState } from 'react';
import { ProLock } from '../../components/ProLock';
import { ErrorNote, Skeleton, useToast } from '../../components/ui';
import { api } from '../../lib/api';
import { dateTime } from '../../lib/format';
import { useApi } from '../../lib/useApi';

const SOURCE = {
  own: ["Sending from your gym's own WhatsApp number.", 'good'],
  shared: ["Sending from Veltrix's WhatsApp number, with your gym's name in every message.", 'good'],
  twilio: ["Sending through Veltrix's Twilio WhatsApp number, with your gym's name in every message.", 'good'],
  none: ["WhatsApp isn't connected yet. The Veltrix team connects it for you.", 'warn'],
};

export function WhatsAppSettings() {
  const s = useApi('/gym/whatsapp');
  const log = useApi('/gym/whatsapp/log');
  const toast = useToast();
  const [f, setF] = useState(null);
  const [testPhone, setTestPhone] = useState('');
  const [busy, setBusy] = useState(false);
  const [advanced, setAdvanced] = useState(false);

  if (s.error) return <ErrorNote error={s.error} onRetry={s.reload} />;
  if (!s.data) return <Skeleton height={260} />;
  if (!s.data.pro) return <ProLock />;
  const v = f || { ...s.data, wa_token: '' };
  const [srcText, srcTone] = SOURCE[s.data.source];

  async function save(e) {
    e.preventDefault();
    setBusy(true);
    try {
      await api.put('/gym/whatsapp', {
        wa_welcome: v.wa_welcome, wa_renewal: v.wa_renewal, wa_renewal_days: Number(v.wa_renewal_days),
        wa_phone_number_id: v.wa_phone_number_id || '', wa_token: v.wa_token || '', use_shared_number: Boolean(v.use_shared_number),
      });
      toast('WhatsApp settings saved');
      setF(null);
      s.reload();
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      setBusy(false);
    }
  }
  async function test() {
    setBusy(true);
    try {
      await api.post('/gym/whatsapp/test', { phone: testPhone });
      toast('Test message sent. Check WhatsApp on that phone.');
      log.reload();
    } catch (err) {
      toast(err.message, 'error');
      log.reload();
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="stack-lg">
      <form className="panel stack" onSubmit={save} style={{ maxWidth: 720 }}>
        <div className="row-between">
          <h3>Automatic WhatsApp messages</h3>
          <span className={`badge ${srcTone}`}>{s.data.source === 'none' ? 'Not connected' : 'Connected'}</span>
        </div>
        {s.data.sandbox && (
          <div className="alert warn">
            <span>
              <strong>Test mode (Twilio Sandbox).</strong> A phone only receives messages after it sends
              {' '}<strong>{s.data.sandbox_join || 'the join code from your Twilio console'}</strong> on WhatsApp to
              {' '}<strong>{s.data.sandbox_number}</strong>. That lasts 3 days, then send it again. Fine for demos, not for real members.
            </span>
          </div>
        )}
        <p className="small muted">{srcText} Only members who agreed to WhatsApp updates get messages ({s.data.members_opted_in} of {s.data.members_total} members). {s.data.sent_30d} sent in the last 30 days{s.data.failed_30d ? `, ${s.data.failed_30d} failed` : ''}.</p>
        <label className="check"><input type="checkbox" checked={v.wa_welcome} onChange={(e) => setF({ ...v, wa_welcome: e.target.checked })} />
          <span>Welcome new members<br /><span className="small muted">Sent when someone joins from your link or is added at the desk, with their member ID and sign-in link.</span></span>
        </label>
        <label className="check"><input type="checkbox" checked={v.wa_renewal} onChange={(e) => setF({ ...v, wa_renewal: e.target.checked })} />
          <span>Remind members before their membership ends<br /><span className="small muted">Sent once per membership, every morning at 10.</span></span>
        </label>
        {v.wa_renewal && (
          <label className="field" style={{ maxWidth: 260 }}>Days before the end date
            <input type="number" min="1" max="30" value={v.wa_renewal_days} onChange={(e) => setF({ ...v, wa_renewal_days: e.target.value })} /></label>
        )}
        <button type="button" className="quiet small" style={{ alignSelf: 'flex-start' }} onClick={() => setAdvanced(!advanced)}>
          {advanced ? 'Hide' : 'Use'} your gym's own WhatsApp number
        </button>
        {advanced && (
          <div className="panel stack" style={{ background: 'var(--bg-deep)' }}>
            <p className="small muted">Needs a WhatsApp Business account on Meta with the same message templates approved. The Veltrix team can set this up for you.</p>
            <label className="field">Phone number ID<input inputMode="numeric" value={v.wa_phone_number_id || ''} onChange={(e) => setF({ ...v, wa_phone_number_id: e.target.value.replace(/\D/g, ''), use_shared_number: false })} /></label>
            <label className="field">Access token <span className="hint">{s.data.own_number_saved ? 'Saved. Leave empty to keep it.' : 'Permanent System User token'}</span>
              <input type="password" value={v.wa_token} onChange={(e) => setF({ ...v, wa_token: e.target.value, use_shared_number: false })} autoComplete="off" /></label>
            {s.data.own_number_saved && (
              <label className="check"><input type="checkbox" checked={Boolean(v.use_shared_number)} onChange={(e) => setF({ ...v, use_shared_number: e.target.checked })} />Stop using our number and go back to Veltrix's</label>
            )}
          </div>
        )}
        <div className="form-actions"><button disabled={busy}>{busy ? 'Saving…' : 'Save'}</button></div>
      </form>

      <section className="panel stack" style={{ maxWidth: 720 }}>
        <h3>Send a test message</h3>
        <p className="small muted">Sends the welcome message to any number. In test mode, only phones that joined the sandbox (or are on Meta's test list) receive it.</p>
        <div className="row">
          <span className="phone-field" style={{ maxWidth: 300, flex: 1 }}><span className="prefix">+91</span>
            <input type="tel" inputMode="numeric" value={testPhone} onChange={(e) => setTestPhone(e.target.value)} aria-label="Phone number for the test" /></span>
          <button className="secondary" disabled={busy || s.data.source === 'none' || testPhone.replace(/\D/g, '').length < 10} onClick={test}>Send test</button>
        </div>
      </section>

      <section className="panel flush">
        <div className="panel-pad"><h3>Recent messages</h3></div>
        {!log.data ? <Skeleton height={120} /> : log.data.length === 0 ? <p className="panel-pad muted">Nothing sent yet.</p> : (
          <div className="table-wrap">
            <table>
              <thead><tr><th>When</th><th>To</th><th>Message</th><th>Result</th></tr></thead>
              <tbody>
                {log.data.map((n) => (
                  <tr key={n.id}>
                    <td className="nowrap">{dateTime(n.created_at)}</td>
                    <td>{n.full_name ? `${n.full_name} (${n.member_code})` : `Test to ${n.ref}`}</td>
                    <td>{{ welcome: 'Welcome', renewal: `Renewal reminder (ends ${n.ref})`, test: 'Test' }[n.kind]}</td>
                    <td>{n.status === 'sent' ? <span className="badge good">Sent</span>
                      : n.status === 'failed' ? <><span className="badge bad">Failed</span><span className="tiny muted" style={{ display: 'block', marginTop: 4 }}>{n.hint}</span></>
                        : <span className="badge">Skipped: {n.detail}</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
