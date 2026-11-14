import { LEVEL_STYLE } from '../lib/play';
import { Component, createContext, useCallback, useContext, useEffect, useId, useLayoutEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { avatarColor, initials } from '../lib/format';
import { api } from '../lib/api';
import { Icon } from './Icon';

/* ---------------------------------------------------------------- toasts */
const ToastContext = createContext(() => {});

export function ToastProvider({ children }) {
  const [items, setItems] = useState([]);
  const push = useCallback((message, kind = 'ok') => {
    const id = Math.random().toString(36).slice(2);
    setItems((xs) => [...xs, { id, message, kind }]);
    setTimeout(() => setItems((xs) => xs.filter((x) => x.id !== id)), kind === 'error' ? 6500 : 3800);
  }, []);
  return (
    <ToastContext.Provider value={push}>
      {children}
      <div className="toasts" role="status" aria-live="polite">
        {items.map((t) => (
          <div key={t.id} className={`toast ${t.kind}`}>
            <Icon name={t.kind === 'error' ? 'close' : 'check'} size={18} className={t.kind === 'error' ? 'bad' : 'good'} />
            <span>{t.message}</span>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}
export const useToast = () => useContext(ToastContext);

/* ---------------------------------------------------------------- modal */
/** `tone="stone"` gives quick, high-frequency actions the warm off-white sheet (a side drawer on desktop, a bottom sheet on phones). */
export function Modal({ title, subtitle, onClose, children, narrow = false, footer, tone = '' }) {
  const ref = useRef(null);
  const titleId = useId();
  // Callers pass a fresh onClose on every render. If the effect depended on it, each keystroke would re-run it and
  // pull focus back to the dialog, so typing stopped after one character. Keep the latest one in a ref instead.
  const closeRef = useRef(onClose);
  closeRef.current = onClose;
  useEffect(() => {
    const prev = document.activeElement;
    const onKey = (e) => e.key === 'Escape' && closeRef.current();
    document.addEventListener('keydown', onKey);
    document.body.style.overflow = 'hidden';
    ref.current?.focus();
    return () => {
      document.removeEventListener('keydown', onKey);
      document.body.style.overflow = '';
      prev?.focus?.();
    };
  }, []);
  // Rendered into <body> so no ancestor with backdrop-filter/transform (like .panel)
  // can trap the fixed-position backdrop inside its own box.
  return createPortal(
    <div className={`modal-backdrop${tone ? ` ${tone}` : ''}`} onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className={`modal ${narrow ? 'narrow' : ''}${tone ? ` ${tone}` : ''}`} role="dialog" aria-modal="true" aria-labelledby={titleId} tabIndex={-1} ref={ref}>
        <div className="modal-head">
          <div>
            <h2 id={titleId}>{title}</h2>
            {subtitle && <p>{subtitle}</p>}
          </div>
          <button className="ghost icon" onClick={onClose} aria-label="Close">
            <Icon name="close" size={18} className="" />
          </button>
        </div>
        <div className="modal-body">{children}</div>
        {footer && <div className="panel-pad" style={{ borderTop: '1px solid var(--line-soft)' }}>{footer}</div>}
      </div>
    </div>,
    document.body,
  );
}

/* ---------------------------------------------------------------- bits */
export function Avatar({ name, size = 32 }) {
  return (
    <span className="avatar" style={{ background: avatarColor(name), width: size, height: size, fontSize: size * 0.39 }} aria-hidden="true">
      {initials(name)}
    </span>
  );
}

export function Person({ name, sub, level }) {
  return (
    <span className="person">
      {level ? <span className="level-ring" style={{ '--lv': LEVEL_STYLE[level]?.color }} title={level}><Avatar name={name} /></span> : <Avatar name={name} />}
      <span className="who">
        <strong>{name}</strong>
        {(sub || level) && <span>{sub}{level && <span className="level-tag" style={{ '--lv': LEVEL_STYLE[level]?.color }}>{level}</span>}</span>}
      </span>
    </span>
  );
}

export function Skeleton({ height = 18, width = '100%', style }) {
  return <div className="skeleton" style={{ height, width, ...style }} />;
}

export function PageSkeleton() {
  return (
    <div className="stack-lg" aria-busy="true" aria-label="Loading">
      <Skeleton height={36} width="40%" />
      <Skeleton height={110} />
      <div className="grid-2">
        <Skeleton height={260} />
        <Skeleton height={260} />
      </div>
    </div>
  );
}

export function Empty({ title, children, action }) {
  return (
    <div className="empty">
      <strong>{title}</strong>
      {children && <span>{children}</span>}
      {action}
    </div>
  );
}

export function ErrorNote({ error, onRetry }) {
  if (!error) return null;
  return (
    <div className="alert error" role="alert">
      <span className="grow">{error.message || String(error)}</span>
      {onRetry && <button className="small secondary" onClick={() => onRetry()}>Try again</button>}
    </div>
  );
}

export function PageHead({ title, sub, children }) {
  return (
    <div className="page-head">
      <div>
        <h1>{title}</h1>
        {sub && <p>{sub}</p>}
      </div>
      {children && <div className="row">{children}</div>}
    </div>
  );
}

/**
 * Measures the active button inside a control so a single indicator can glide to it.
 * Purely visual: the buttons keep their own state, roles and handlers.
 */
function useSlider(activeKey) {
  const ref = useRef(null);
  const [box, setBox] = useState(null);
  const [settled, setSettled] = useState(false);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return undefined;
    const measure = () => {
      const on = el.querySelector('[data-on="true"]');
      if (!on) return setBox(null);
      const next = { x: on.offsetLeft, y: on.offsetTop, w: on.offsetWidth, h: on.offsetHeight };
      return setBox((b) => (b && b.x === next.x && b.y === next.y && b.w === next.w && b.h === next.h ? b : next));
    };
    measure();
    let ro = null;
    if (typeof ResizeObserver !== 'undefined') {
      ro = new ResizeObserver(measure);
      ro.observe(el);
      el.querySelectorAll('button').forEach((b) => ro.observe(b));
    }
    document.fonts?.ready?.then(measure);
    return () => ro?.disconnect();
  }, [activeKey]);
  useEffect(() => {
    const t = requestAnimationFrame(() => setSettled(true));
    return () => cancelAnimationFrame(t);
  }, []);
  return [ref, box, settled];
}

function SlidingPill({ box, settled }) {
  if (!box) return null;
  return (
    <span
      className={`slider${settled ? ' settled' : ''}`}
      aria-hidden="true"
      style={{ width: box.w, height: box.h, transform: `translate(${box.x}px, ${box.y}px)` }}
    />
  );
}

export function Tabs({ tabs, value, onChange }) {
  const [ref, box, settled] = useSlider(value);
  return (
    <div className="tabs" role="tablist" ref={ref}>
      <SlidingPill box={box} settled={settled} />
      {tabs.map((t) => {
        const key = typeof t === 'string' ? t : t.key;
        const label = typeof t === 'string' ? t : t.label;
        return (
          <button key={key} role="tab" data-on={value === key} aria-selected={value === key} onClick={() => onChange(key)}>
            {label}
          </button>
        );
      })}
    </div>
  );
}

export function Segmented({ options, value, onChange, label }) {
  const [ref, box, settled] = useSlider(value);
  return (
    <div className="segmented" role="group" aria-label={label} ref={ref}>
      <SlidingPill box={box} settled={settled} />
      {options.map((o) => (
        <button key={o.value} type="button" data-on={value === o.value} aria-pressed={value === o.value} onClick={() => onChange(o.value)}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function Meter({ value }) {
  const pct = Math.max(0, Math.min(100, Math.round((value || 0) * 100)));
  return (
    <div className="meter" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
      <span style={{ width: `${pct}%` }} />
    </div>
  );
}

/** A 4 to 6 digit PIN typed into separate boxes, with paste and backspace support. */
export function PinInput({ value, onChange, length = 4, label, autoFocus = false, idPrefix }) {
  const refs = useRef([]);
  const digits = Array.from({ length }, (_, i) => value[i] || '');
  const set = (i, d) => {
    const next = digits.slice();
    next[i] = d;
    onChange(next.join('').slice(0, length));
  };
  return (
    <div className="pin-input" role="group" aria-label={label}>
      {digits.map((d, i) => (
        <input
          key={i}
          id={i === 0 ? idPrefix : undefined}
          ref={(el) => (refs.current[i] = el)}
          inputMode="numeric"
          autoComplete="one-time-code"
          aria-label={`${label} digit ${i + 1}`}
          maxLength={1}
          value={d}
          autoFocus={autoFocus && i === 0}
          type="password"
          onChange={(e) => {
            const v = e.target.value.replace(/\D/g, '');
            if (v.length > 1) {
              onChange(v.slice(0, length));
              refs.current[Math.min(v.length, length) - 1]?.focus();
              return;
            }
            set(i, v);
            if (v && i < length - 1) refs.current[i + 1]?.focus();
          }}
          onKeyDown={(e) => {
            if (e.key === 'Backspace' && !digits[i] && i > 0) refs.current[i - 1]?.focus();
          }}
          onPaste={(e) => {
            const v = e.clipboardData.getData('text').replace(/\D/g, '').slice(0, length);
            if (v) {
              e.preventDefault();
              onChange(v);
              refs.current[Math.min(v.length, length) - 1]?.focus();
            }
          }}
        />
      ))}
    </div>
  );
}

/* ---------------------------------------------------------------- error boundary */
export class ErrorBoundary extends Component {
  state = { error: null };
  static getDerivedStateFromError(error) {
    return { error };
  }
  componentDidCatch(error, info) {
    console.error('Veltrix UI error', error, info);
  }
  render() {
    if (this.state.error) {
      return (
        <div className="page">
          <div className="panel stack">
            <h2>This screen hit a problem</h2>
            <p className="muted">Reload the page to try again. If it keeps happening, tell the Veltrix team what you were doing.</p>
            <div className="row">
              <button onClick={() => window.location.reload()}>Reload</button>
            </div>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}


/* ---------------------------------------------------------------- delete with a second step */
/** Delete button that asks "Sure?" in place instead of using a browser pop-up. Shows the server's reason if it refuses. */
export function DeleteButton({ path, what, onDone, small = false, style }) {
  const toast = useToast();
  const [ask, setAsk] = useState(false);
  const [busy, setBusy] = useState(false);
  async function go() {
    setBusy(true);
    try {
      await api.del(path);
      toast(`${what} deleted`);
      onDone?.();
    } catch (e) {
      toast(e.message, 'error');
      setAsk(false);
    } finally {
      setBusy(false);
    }
  }
  const cls = small ? 'small' : '';
  if (!ask) return <button type="button" className={`danger ${cls}`} style={style} onClick={(e) => { e.stopPropagation(); setAsk(true); }}>Delete</button>;
  return (
    <span className="row" style={{ gap: 6, ...style }} onClick={(e) => e.stopPropagation()}>
      <span className="small muted">Delete {what}?</span>
      <button type="button" className={`danger ${cls}`} disabled={busy} onClick={go}>{busy ? 'Deleting…' : 'Yes, delete'}</button>
      <button type="button" className={`ghost ${cls}`} disabled={busy} onClick={() => setAsk(false)}>Keep</button>
    </span>
  );
}
