/** Level colours (same order as backend services/levels.py LEVELS). */
export const LEVEL_STYLE = {
  Rookie: { color: '#9a94a3', label: 'Rookie' },
  Regular: { color: '#5aa9ff', label: 'Regular' },
  Grinder: { color: '#3fd0a0', label: 'Grinder' },
  Beast: { color: '#ff7a45', label: 'Beast' },
  Legend: { color: '#ffcf5c', label: 'Legend' },
};

export function formatRecord(value, unit) {
  if (unit === 'seconds' && value >= 60) {
    const m = Math.floor(value / 60);
    const s = Math.round(value % 60);
    return `${m}:${String(s).padStart(2, '0')}`;
  }
  if (unit === 'seconds') return `${value} s`;
  if (unit === 'reps') return `${value} reps`;
  return `${Number(value) % 1 ? Number(value).toFixed(1) : Number(value)} kg`;
}

/** Bursts confetti over the page for a moment. No library: a canvas that removes itself. */
export function confetti() {
  if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return;
  const canvas = document.createElement('canvas');
  Object.assign(canvas.style, { position: 'fixed', inset: '0', width: '100%', height: '100%', pointerEvents: 'none', zIndex: 9999 });
  document.body.appendChild(canvas);
  const ctx = canvas.getContext('2d');
  const W = (canvas.width = window.innerWidth * devicePixelRatio);
  const H = (canvas.height = window.innerHeight * devicePixelRatio);
  const root = getComputedStyle(document.documentElement);
  const colors = [root.getPropertyValue('--a'), root.getPropertyValue('--b'), root.getPropertyValue('--c'), '#ffcf5c', '#ffffff'].map((c) => c.trim() || '#ffcf5c');
  const bits = Array.from({ length: 160 }, () => ({
    x: W / 2 + (Math.random() - 0.5) * W * 0.3, y: H * 0.35, r: (4 + Math.random() * 6) * devicePixelRatio,
    vx: (Math.random() - 0.5) * 22 * devicePixelRatio, vy: (-10 - Math.random() * 16) * devicePixelRatio,
    a: Math.random() * Math.PI, va: (Math.random() - 0.5) * 0.4, c: colors[Math.floor(Math.random() * colors.length)],
  }));
  const start = performance.now();
  (function frame(now) {
    const t = now - start;
    ctx.clearRect(0, 0, W, H);
    bits.forEach((b) => {
      b.vy += 0.55 * devicePixelRatio; b.vx *= 0.99; b.x += b.vx; b.y += b.vy; b.a += b.va;
      ctx.save(); ctx.translate(b.x, b.y); ctx.rotate(b.a); ctx.globalAlpha = Math.max(0, 1 - t / 2600);
      ctx.fillStyle = b.c; ctx.fillRect(-b.r / 2, -b.r / 4, b.r, b.r / 2); ctx.restore();
    });
    if (t < 2600) requestAnimationFrame(frame); else canvas.remove();
  })(start);
}
