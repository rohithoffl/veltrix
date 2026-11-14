/**
 * Chart hover pieces: a crosshair that replaces the flat band behind the hovered column.
 * Colours come from CSS variables, so a gym's colour scheme and light/dark mode flow through.
 */
export function Crosshair({ x, y, width, height }) {
  if (x == null || width == null) return null;
  const mid = x + width / 2;
  return (
    <g pointerEvents="none">
      <rect x={x} y={y} width={width} height={height} className="xhair-band" rx={6} />
      <line x1={mid} x2={mid} y1={y} y2={y + height} className="xhair-line" />
    </g>
  );
}

/** Active (hovered) bar: lifts and brightens. Spread into <Bar activeBar={...}>. */
export const LIFT = { className: 'bar-lift' };
