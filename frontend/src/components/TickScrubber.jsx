import { useEffect, useRef, useState } from 'react';

/**
 * A horizontal tick-mark scrubber: the tactile replacement for a plain range slider.
 * Drag, tap or use the arrow keys. Ticks up to the value light up, and the ticks near the thumb rise
 * with a springy lag. It is a controlled input with the same contract as <input type="range">:
 * `value` is a string or number ('' means "not set yet") and `onChange` gets the new value as a string.
 */

const clamp = (n, lo, hi) => Math.min(hi, Math.max(lo, n));

/** Follows `target` with spring physics. Snaps straight there when the person prefers reduced motion. */
function useSpring(target, stiffness = 240, damping = 20) {
  const [pos, setPos] = useState(target);
  const s = useRef({ x: target, v: 0, raf: 0 });
  useEffect(() => {
    const st = s.current;
    if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) {
      st.x = target;
      setPos(target);
      return undefined;
    }
    let last = performance.now();
    const frame = (now) => {
      const dt = Math.min(0.032, (now - last) / 1000);
      last = now;
      st.v += (-stiffness * (st.x - target) - damping * st.v) * dt;
      st.x += st.v * dt;
      if (Math.abs(st.x - target) < 0.002 && Math.abs(st.v) < 0.002) {
        st.x = target;
        st.v = 0;
        setPos(target);
        return;
      }
      setPos(st.x);
      st.raf = requestAnimationFrame(frame);
    };
    st.raf = requestAnimationFrame(frame);
    return () => cancelAnimationFrame(st.raf);
  }, [target, stiffness, damping]);
  return pos;
}

export function TickScrubber({ value, onChange, min, max, step = 1, label, unit = '', required = false, major }) {
  const trackRef = useRef(null);
  const dragging = useRef(false);
  const count = Math.round((max - min) / step) + 1;
  const num = value === '' || value == null || Number.isNaN(Number(value)) ? null : Number(value);
  const idx = num == null ? null : clamp(Math.round((num - min) / step), 0, count - 1);
  const pos = useSpring(idx ?? 0);
  const every = major || (count > 24 ? 5 : count > 10 ? 2 : 1);

  const commit = (i) => {
    const next = String(min + clamp(i, 0, count - 1) * step);
    if (next === String(value)) return;
    onChange(next);
    if (navigator.vibrate) navigator.vibrate(4);
  };
  const indexAt = (clientX) => {
    const r = trackRef.current.getBoundingClientRect();
    return Math.round(clamp((clientX - r.left) / r.width, 0, 1) * (count - 1));
  };
  const onKeyDown = (e) => {
    const cur = idx ?? -1;
    const keys = { ArrowRight: cur + 1, ArrowUp: cur + 1, ArrowLeft: cur - 1, ArrowDown: cur - 1, PageUp: cur + every, PageDown: cur - every, Home: 0, End: count - 1 };
    if (!(e.key in keys)) return;
    e.preventDefault();
    commit(keys[e.key]);
  };

  return (
    <div className="scrub" data-set={num != null}>
      <div className="scrub-head">
        <span className="scrub-label">{label}</span>
        <span className="scrub-read"><b className="dots">{num == null ? '—' : num}</b>{unit && <span>{unit}</span>}</span>
      </div>
      <div
        ref={trackRef}
        className="scrub-track"
        role="slider"
        tabIndex={0}
        aria-label={typeof label === 'string' ? label : undefined}
        aria-valuemin={min}
        aria-valuemax={max}
        aria-valuenow={num ?? undefined}
        aria-valuetext={num == null ? 'Not set' : `${num}${unit ? ` ${unit}` : ''}`}
        onKeyDown={onKeyDown}
        onPointerDown={(e) => {
          dragging.current = true;
          e.currentTarget.setPointerCapture?.(e.pointerId);
          commit(indexAt(e.clientX));
        }}
        onPointerMove={(e) => dragging.current && commit(indexAt(e.clientX))}
        onPointerUp={() => { dragging.current = false; }}
        onPointerCancel={() => { dragging.current = false; }}
      >
        {Array.from({ length: count }, (_, i) => {
          const near = Math.exp(-((i - pos) ** 2) / (2 * 1.7 ** 2));
          return (
            <i
              key={i}
              className={`${idx != null && i <= idx ? 'lit ' : ''}${i === idx ? 'at ' : ''}${i % every === 0 ? 'major' : ''}`}
              style={{ '--near': near.toFixed(3) }}
            />
          );
        })}
      </div>
      <div className="scrub-scale"><span>{min}</span><span>{max}{unit ? ` ${unit}` : ''}</span></div>
      {required && <input className="scrub-native" tabIndex={-1} aria-hidden="true" required value={value ?? ''} onChange={() => {}} />}
    </div>
  );
}
