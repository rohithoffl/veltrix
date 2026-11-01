import { SCHEMES, resolveScheme } from '../lib/theme';

/** A small glowing tile that shows what a scheme looks like. */
function Swatch({ scheme, selected, onClick, label }) {
  return (
    <button
      type="button"
      className="theme-swatch"
      aria-pressed={selected}
      onClick={onClick}
      style={{ '--sa': scheme.a, '--sb': scheme.b, '--sc': scheme.c }}
    >
      <span className="theme-swatch-glow" aria-hidden="true" />
      <span className="theme-swatch-dots" aria-hidden="true">
        <i style={{ background: scheme.a }} /><i style={{ background: scheme.b }} /><i style={{ background: scheme.c }} />
      </span>
      <span className="theme-swatch-name">{label}</span>
    </button>
  );
}

/**
 * Picks a gym colour scheme. `value` is { key, a, b } as the API stores it; onChange gets the same shape.
 */
export function ThemePicker({ value, onChange }) {
  const v = value || { key: 'veltrix', a: null, b: null };
  const custom = v.key === 'custom';
  const customScheme = resolveScheme({ key: 'custom', a: v.a || '#ff7a45', b: v.b || '#3d7bff' });
  const preview = resolveScheme(custom ? { key: 'custom', a: customScheme.a, b: customScheme.b } : v);

  return (
    <div className="stack">
      <div className="theme-grid" role="group" aria-label="Colour scheme">
        {Object.entries(SCHEMES).map(([key, s]) => (
          <Swatch key={key} scheme={s} label={s.name} selected={v.key === key} onClick={() => onChange({ key, a: null, b: null })} />
        ))}
        <Swatch scheme={customScheme} label="Custom" selected={custom}
          onClick={() => onChange({ key: 'custom', a: customScheme.a, b: customScheme.b })} />
      </div>
      {custom && (
        <div className="row">
          <label className="field color-field">Main colour
            <span className="row" style={{ flexWrap: 'nowrap' }}>
              <input type="color" value={customScheme.a} onChange={(e) => onChange({ ...v, a: e.target.value, b: customScheme.b })} aria-label="Main colour" />
              <code>{customScheme.a}</code>
            </span>
          </label>
          <label className="field color-field">Highlight colour
            <span className="row" style={{ flexWrap: 'nowrap' }}>
              <input type="color" value={customScheme.b} onChange={(e) => onChange({ ...v, a: customScheme.a, b: e.target.value })} aria-label="Highlight colour" />
              <code>{customScheme.b}</code>
            </span>
          </label>
        </div>
      )}
      <div className="theme-preview" style={{ '--pa': preview.a, '--pb': preview.b, '--pc': preview.c }} aria-label="Preview">
        <div className="theme-preview-tile">
          <span className="small">Active members</span>
          <span className="dots" style={{ fontSize: 34 }}>128</span>
        </div>
        <div className="theme-preview-side">
          <span className="theme-preview-btn">Record payment</span>
          <span className="theme-preview-pill"><i />Inside now</span>
        </div>
      </div>
    </div>
  );
}

export function themeBody(v) {
  const t = v || { key: 'veltrix' };
  return t.key === 'custom' ? { theme: 'custom', theme_a: t.a, theme_b: t.b } : { theme: t.key };
}
