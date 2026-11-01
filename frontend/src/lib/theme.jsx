/**
 * Colour schemes and light/dark mode.
 *
 * A scheme is three colours: `a` (primary: buttons, active states), `b` (hot: live and urgent signals,
 * highlights) and `c` (a third glow for variety). Each gym picks a scheme when Veltrix onboards it; the
 * keys must match backend/app/themes.py. Mode (dark or light) is each viewer's own choice, kept on the device.
 */
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';

export const SCHEMES = {
  veltrix: { name: 'Veltrix', a: '#cda2e3', b: '#ff7a45', c: '#6f7cff' },
  ocean: { name: 'Ocean', a: '#7cc8ff', b: '#2fd6c3', c: '#4b5bff' },
  forest: { name: 'Forest', a: '#9fe0a0', b: '#f2c46d', c: '#2fa97c' },
  sunset: { name: 'Sunset', a: '#ffb38a', b: '#ff4f6d', c: '#ffcf5c' },
  royal: { name: 'Royal', a: '#b9a2ff', b: '#ffcf5c', c: '#4a4dff' },
  rose: { name: 'Rose', a: '#ffa6d1', b: '#ff5c8a', c: '#a77bff' },
  citrus: { name: 'Citrus', a: '#d9f26b', b: '#ff9f43', c: '#3fd0a0' },
  mono: { name: 'Mono', a: '#d6d6dc', b: '#9a9aa6', c: '#5c5c66' },
};
export const DEFAULT_SCHEME = 'veltrix';
const MODE_KEY = 'veltrix.mode';

function hexToRgb(hex) {
  const n = parseInt(hex.slice(1), 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
}

function mix(h1, h2, t = 0.5) {
  const [a, b] = [hexToRgb(h1), hexToRgb(h2)];
  return `#${a.map((v, i) => Math.round(v + (b[i] - v) * t).toString(16).padStart(2, '0')).join('')}`;
}

function luminance(hex) {
  const [r, g, b] = hexToRgb(hex).map((v) => {
    const c = v / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

/** Text colour that reads on top of `hex`: a dark ink tinted with the colour, or white. */
function inkFor(hex) {
  return luminance(hex) > 0.36 ? mix(hex, '#0d0b10', 0.86) : '#ffffff';
}

/** Turns a gym's stored theme ({key, a, b}) into concrete colours. */
export function resolveScheme(theme) {
  if (theme?.key === 'custom' && theme.a && theme.b) {
    return { key: 'custom', name: 'Custom', a: theme.a, b: theme.b, c: mix(theme.a, theme.b, 0.5) };
  }
  const key = SCHEMES[theme?.key] ? theme.key : DEFAULT_SCHEME;
  return { key, ...SCHEMES[key] };
}

function readMode() {
  try {
    const m = localStorage.getItem(MODE_KEY);
    if (m === 'light' || m === 'dark') return m;
  } catch {
    /* storage blocked */
  }
  return 'dark';
}

const ThemeContext = createContext(null);

export function ThemeProvider({ children }) {
  const [mode, setMode] = useState(readMode);
  const [theme, setTheme] = useState(null);
  const scheme = useMemo(() => resolveScheme(theme), [theme]);

  useEffect(() => {
    const root = document.documentElement;
    root.dataset.mode = mode;
    root.style.colorScheme = mode;
    root.style.setProperty('--a', scheme.a);
    root.style.setProperty('--b', scheme.b);
    root.style.setProperty('--c', scheme.c);
    root.style.setProperty('--a-ink', inkFor(scheme.a));
    root.style.setProperty('--b-ink', inkFor(scheme.b));
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute('content', mode === 'dark' ? '#0e0c10' : '#ebeaee');
  }, [mode, scheme]);

  const toggleMode = useCallback(() => {
    setMode((m) => {
      const next = m === 'dark' ? 'light' : 'dark';
      try {
        localStorage.setItem(MODE_KEY, next);
      } catch {
        /* storage blocked: the choice lasts for this visit */
      }
      return next;
    });
  }, []);

  const value = useMemo(() => {
    const dark = mode === 'dark';
    return {
      mode,
      toggleMode,
      scheme,
      setTheme,
      chart: {
        a: scheme.a,
        b: scheme.b,
        c: scheme.c,
        grid: dark ? '#26222b' : '#dcd8e1',
        axis: dark ? '#7d7585' : '#6b6574',
        cursor: dark ? 'rgba(255,255,255,0.05)' : 'rgba(0,0,0,0.05)',
      },
    };
  }, [mode, scheme, toggleMode]);

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme() {
  return useContext(ThemeContext);
}

/** Applies a gym's scheme while mounted (e.g. on its sign-in page) and the default again afterwards. */
export function useGymTheme(theme) {
  const { setTheme } = useTheme();
  const key = theme ? `${theme.key}|${theme.a}|${theme.b}` : '';
  useEffect(() => {
    setTheme(theme || null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, setTheme]);
}

export function rgbTriplet(hex) {
  return hexToRgb(hex).join(',');
}
