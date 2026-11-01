import { useEffect, useRef } from 'react';
import { rgbTriplet, useTheme } from '../lib/theme';

/**
 * A dot-matrix strip where a rep-shaped pulse travels left to right: a dip (the descent),
 * a taller rise (the climb), then a beat. The leading dot glows ember. Static when the
 * person prefers reduced motion.
 */
export function PulseField({ className = 'pulse-canvas' }) {
  const { scheme } = useTheme();
  const A = rgbTriplet(scheme.a);
  const B = rgbTriplet(scheme.b);
  const ref = useRef(null);

  useEffect(() => {
    const canvas = ref.current;
    const ctx = canvas.getContext('2d');
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    let raf = 0;
    let w = 0;
    let h = 0;
    const gap = 11;

    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      w = canvas.clientWidth;
      h = canvas.clientHeight;
      canvas.width = w * dpr;
      canvas.height = h * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };

    // y offset (0 = centre line, -1 = top) of the waveform at phase p in [0, 1)
    const wave = (p) => {
      if (p > 0.18 && p < 0.3) return Math.sin(((p - 0.18) / 0.12) * Math.PI) * 0.42; // descent
      if (p >= 0.3 && p < 0.44) return -Math.sin(((p - 0.3) / 0.14) * Math.PI) * 0.92; // taller climb
      if (p >= 0.52 && p < 0.58) return -Math.sin(((p - 0.52) / 0.06) * Math.PI) * 0.3; // beat
      return 0;
    };

    const draw = (t) => {
      ctx.clearRect(0, 0, w, h);
      const cols = Math.floor(w / gap);
      const rows = Math.floor(h / gap);
      const mid = (rows - 1) / 2;
      const head = reduce ? cols * 0.62 : ((t / 3600) % 1.25) * cols; // sweep, with a pause off-screen
      for (let c = 0; c < cols; c += 1) {
        const x = c * gap + gap / 2;
        const p = (c / cols) % 1;
        const target = mid + wave(p) * mid;
        const behind = head - c;
        const lit = behind >= 0 ? Math.max(0, 1 - behind / (cols * 0.55)) : 0;
        for (let r = 0; r < rows; r += 1) {
          const y = r * gap + gap / 2;
          const onLine = Math.abs(r - target) < 0.6;
          let alpha = 0.09;
          let color = A;
          let radius = 1.3;
          if (onLine) {
            alpha = 0.16 + lit * 0.84;
            radius = 1.5 + lit * 0.9;
            if (behind >= 0 && behind < 1.2) {
              color = B;
              alpha = 1;
              radius = 2.8;
            }
          }
          ctx.beginPath();
          ctx.fillStyle = `rgba(${color},${alpha})`;
          ctx.arc(x, y, radius, 0, Math.PI * 2);
          ctx.fill();
        }
      }
      if (!reduce) raf = requestAnimationFrame(draw);
    };

    resize();
    const ro = new ResizeObserver(() => {
      resize();
      if (reduce) draw(0);
    });
    ro.observe(canvas);
    raf = requestAnimationFrame(draw);
    return () => {
      cancelAnimationFrame(raf);
      ro.disconnect();
    };
  }, [A, B]);

  return <canvas ref={ref} className={className} aria-hidden="true" />;
}
