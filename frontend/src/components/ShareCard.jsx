import { useEffect, useState } from 'react';
import { useAuth } from '../lib/auth';
import { useTheme } from '../lib/theme';
import { Icon } from './Icon';
import { Modal, useToast } from './ui';

const W = 1080;
const H = 1350;

function wrap(ctx, text, maxWidth) {
  const words = text.split(' ');
  const lines = [];
  let line = '';
  words.forEach((w) => {
    const test = line ? `${line} ${w}` : w;
    if (ctx.measureText(test).width > maxWidth && line) { lines.push(line); line = w; } else line = test;
  });
  if (line) lines.push(line);
  return lines;
}

/**
 * Draws a shareable 1080 x 1350 card (Instagram portrait) in the gym's colours:
 * { kicker: 'Badge unlocked', title: 'Habit formed', detail: 'A 30-day streak', big: '30' }.
 */
async function drawCard({ kicker, title, detail, big }, { a, b, c }, gym, name) {
  await document.fonts?.ready;
  const canvas = document.createElement('canvas');
  canvas.width = W;
  canvas.height = H;
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = '#0e0c10';
  ctx.fillRect(0, 0, W, H);
  const glow = (x, y, r, color) => {
    const g = ctx.createRadialGradient(x, y, 0, x, y, r);
    g.addColorStop(0, `${color}cc`);
    g.addColorStop(1, `${color}00`);
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, W, H);
  };
  glow(W * 0.9, H * 0.1, 760, a);
  glow(W * 0.05, H * 0.95, 700, b);
  glow(W * 0.5, H * 0.55, 420, c);
  // dot grid
  ctx.fillStyle = 'rgba(255,255,255,0.07)';
  for (let x = 30; x < W; x += 36) for (let y = 30; y < H; y += 36) ctx.fillRect(x, y, 3, 3);

  const font = (w, s) => `${w} ${s}px "Instrument Sans Variable", "Instrument Sans", system-ui, sans-serif`;
  ctx.fillStyle = '#ffffff';
  ctx.font = font(600, 40);
  ctx.fillText(gym, 80, 120);
  ctx.fillStyle = 'rgba(255,255,255,0.7)';
  ctx.font = font(500, 34);
  ctx.fillText(kicker.toUpperCase(), 80, big ? 560 : 470);

  if (big) {
    ctx.fillStyle = b;
    let size = 300;
    ctx.font = font(800, size);
    while (ctx.measureText(big).width > W - 160 && size > 120) { size -= 10; ctx.font = font(800, size); }
    ctx.fillText(big, 70, 180 + size * 0.85);
  }
  ctx.fillStyle = '#ffffff';
  ctx.font = font(700, 104);
  let y = big ? 680 : 590;
  wrap(ctx, title, W - 160).forEach((l) => { ctx.fillText(l, 80, y); y += 112; });
  if (detail) {
    ctx.fillStyle = 'rgba(255,255,255,0.78)';
    ctx.font = font(500, 46);
    y += 10;
    wrap(ctx, detail, W - 160).forEach((l) => { ctx.fillText(l, 80, y); y += 58; });
  }
  ctx.fillStyle = '#ffffff';
  ctx.font = font(600, 52);
  ctx.fillText(name, 80, H - 170);
  ctx.fillStyle = 'rgba(255,255,255,0.6)';
  ctx.font = font(500, 32);
  ctx.fillText(`Training at ${gym}`, 80, H - 120);
  ctx.textAlign = 'right';
  ctx.fillText('veltrix', W - 80, H - 120);
  return new Promise((resolve) => canvas.toBlob(resolve, 'image/png'));
}

/** A preview of the card with Share (phone share sheet: WhatsApp, Instagram…) and Download. */
export function ShareCardModal({ card, onClose }) {
  const { me } = useAuth();
  const { scheme } = useTheme();
  const toast = useToast();
  const [blob, setBlob] = useState(null);
  const [url, setUrl] = useState(null);
  const first = me.full_name.split(' ')[0];

  useEffect(() => {
    let u = null;
    drawCard(card, scheme, me.gym?.name || 'Veltrix', first).then((b) => { setBlob(b); u = URL.createObjectURL(b); setUrl(u); });
    return () => u && URL.revokeObjectURL(u);
  }, [card, scheme, me.gym?.name, first]);

  const file = blob && new File([blob], 'veltrix.png', { type: 'image/png' });
  const canShareFile = Boolean(file && navigator.canShare?.({ files: [file] }));
  const text = `${card.kicker}: ${card.title}${card.detail ? ` (${card.detail})` : ''} at ${me.gym?.name}`;

  async function share() {
    try {
      await navigator.share({ files: [file], text });
    } catch (e) {
      if (e.name !== 'AbortError') toast("Couldn't open sharing. Download the image instead.", 'error');
    }
  }

  return (
    <Modal title="Share it" subtitle="Post it to your WhatsApp status or Instagram story." narrow onClose={onClose}>
      <div className="stack">
        {url ? <img src={url} alt={card.title} style={{ width: '100%', maxHeight: '58vh', objectFit: 'contain', borderRadius: 18 }} /> : <div className="skeleton" style={{ aspectRatio: '4 / 5' }} />}
        <div className="form-actions">
          {url && <a className="btn secondary" href={url} download={`${card.title.replace(/\W+/g, '-').toLowerCase()}.png`}>Download</a>}
          {canShareFile ? (
            <button type="button" onClick={share}><Icon name="share" size={18} className="" />Share</button>
          ) : (
            <a className="btn" href={`https://wa.me/?text=${encodeURIComponent(text)}`} target="_blank" rel="noreferrer"><Icon name="whatsapp" size={18} className="" />WhatsApp</a>
          )}
        </div>
      </div>
    </Modal>
  );
}
