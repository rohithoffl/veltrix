import { useRef, useState } from 'react';
import { GymLogo } from './GymLogo';
import { useToast } from './ui';
import { api } from '../lib/api';

const MAX_BYTES = 1024 * 1024;
const TYPES = ['image/png', 'image/jpeg', 'image/webp'];

function readAsDataUrl(file) {
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(r.result);
    r.onerror = () => reject(new Error("Couldn't read that file."));
    r.readAsDataURL(file);
  });
}

/**
 * Upload or remove a gym's logo. `base` is '/gym' for the owner and `/platform/gyms/{id}` for the Veltrix team.
 * The server re-checks and re-encodes the image; the checks here just give a friendly message first.
 */
export function LogoUploader({ base, gym, onChanged }) {
  const toast = useToast();
  const input = useRef(null);
  const [busy, setBusy] = useState(false);

  async function pick(e) {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    if (!TYPES.includes(file.type)) return toast('Please choose a PNG, JPG or WebP image.', 'error');
    if (file.size > MAX_BYTES) return toast('That image is over 1 MB. Please choose a smaller one.', 'error');
    setBusy(true);
    try {
      await api.put(`${base}/logo`, { data_url: await readAsDataUrl(file) });
      toast('Logo saved');
      onChanged?.();
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    setBusy(true);
    try {
      await api.del(`${base}/logo`);
      toast('Logo removed');
      onChanged?.();
    } catch (err) {
      toast(err.message, 'error');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="row" style={{ gap: 16, alignItems: 'center' }}>
      <GymLogo gym={gym} size={72} />
      <div className="stack-sm">
        <span className="small muted">Square works best. PNG, JPG or WebP, up to 1 MB. Shown on the sign-in page, the menu and invoices.</span>
        <div className="row">
          <button type="button" className="secondary small" disabled={busy} onClick={() => input.current?.click()}>{gym?.logo_v ? 'Change logo' : 'Upload logo'}</button>
          {gym?.logo_v && <button type="button" className="quiet small" disabled={busy} onClick={remove}>Remove</button>}
        </div>
        <input ref={input} type="file" accept="image/png,image/jpeg,image/webp" hidden onChange={pick} />
      </div>
    </div>
  );
}
