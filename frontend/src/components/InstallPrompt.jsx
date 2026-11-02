import { useEffect, useState } from 'react';
import { Icon } from './Icon';
import { Modal } from './ui';

const DISMISS_KEY = 'veltrix.installDismissed';

export function isStandalone() {
  return window.matchMedia?.('(display-mode: standalone)').matches || window.navigator.standalone === true;
}

function platform() {
  const ua = navigator.userAgent || '';
  if (/iPhone|iPad|iPod/i.test(ua) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1)) return 'ios';
  if (/Android/i.test(ua)) return 'android';
  return 'other';
}

function recentlyDismissed() {
  try {
    const at = Number(localStorage.getItem(DISMISS_KEY) || 0);
    return Date.now() - at < 3 * 24 * 3600 * 1000;
  } catch {
    return false;
  }
}

/**
 * "Add to home screen" sheet, shown automatically on a gym's link in a phone browser. On Android and
 * desktop Chrome it uses the browser's install prompt; on iPhone it shows the Share → Add to Home Screen steps.
 * `force` shows it even if dismissed recently (links shared from the welcome card).
 */
export function InstallPrompt({ gymName, force = false }) {
  const [prompt, setPrompt] = useState(() => window.__veltrixInstall || null);
  const [open, setOpen] = useState(false);
  const os = platform();

  useEffect(() => {
    const onReady = () => setPrompt(window.__veltrixInstall);
    window.addEventListener('veltrix:installable', onReady);
    return () => window.removeEventListener('veltrix:installable', onReady);
  }, []);

  useEffect(() => {
    if (isStandalone() || (!force && recentlyDismissed())) return undefined;
    if (os === 'other' && !prompt) return undefined;
    const t = setTimeout(() => setOpen(true), 900);
    return () => clearTimeout(t);
  }, [force, os, prompt]);

  if (!open) return null;
  const close = () => {
    try { localStorage.setItem(DISMISS_KEY, String(Date.now())); } catch { /* ignore */ }
    setOpen(false);
  };
  async function install() {
    prompt.prompt();
    const choice = await prompt.userChoice.catch(() => null);
    window.__veltrixInstall = null;
    setPrompt(null);
    if (choice?.outcome === 'accepted') setOpen(false);
  }
  const name = gymName || 'Veltrix';

  return (
    <Modal title={`Add ${name} to your home screen`} subtitle="Open it like an app: check in, see your plan and keep your streak in one tap." narrow onClose={close}>
      <div className="stack">
        {prompt ? (
          <button type="button" className="block" onClick={install}><Icon name="plus" size={18} className="" />Add to home screen</button>
        ) : os === 'ios' ? (
          <ol className="install-steps">
            <li>Tap <span className="install-key"><Icon name="share" size={16} className="" /> Share</span> at the bottom of Safari.</li>
            <li>Scroll down and tap <span className="install-key"><Icon name="plus" size={16} className="" /> Add to Home Screen</span>.</li>
            <li>Tap <strong>Add</strong>. Then open {name} from your home screen and sign in.</li>
          </ol>
        ) : (
          <ol className="install-steps">
            <li>Tap the <span className="install-key">⋮</span> menu at the top right of Chrome.</li>
            <li>Tap <span className="install-key">Add to Home screen</span> or <span className="install-key">Install app</span>.</li>
            <li>Open {name} from your home screen and sign in.</li>
          </ol>
        )}
        {os === 'ios' && !/Safari/i.test(navigator.userAgent.replace(/CriOS|FxiOS|EdgiOS/g, '')) && (
          <p className="small muted">On iPhone this works in Safari. If you opened the link in another app, open it in Safari first.</p>
        )}
        <button type="button" className="ghost" onClick={close}>Not now</button>
      </div>
    </Modal>
  );
}
