let uid = 0;

/** The Veltrix mark: a rep's descent and a taller climb back up, with the counted rep as a dot. */
export function LogoMark({ size = 32, title = 'Veltrix' }) {
  const id = `vx-rise-${(uid += 1)}`;
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" fill="none" role="img" aria-label={title}>
      <defs>
        <linearGradient id={id} x1="30" y1="54" x2="52" y2="10" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#CDA2E3" />
          <stop offset="1" stopColor="#FF7A45" />
        </linearGradient>
      </defs>
      <path d="M12 16 L29 50" stroke="#CDA2E3" strokeWidth="9" strokeLinecap="round" />
      <path d="M29 50 L47 13" stroke={`url(#${id})`} strokeWidth="9" strokeLinecap="round" />
      <circle cx="54" cy="6.5" r="4.5" fill="#FF7A45" />
    </svg>
  );
}

export function Logo({ size = 30 }) {
  return (
    <span className="brand">
      <LogoMark size={size} />
      <span className="brand-word" style={{ fontSize: size * 0.72 }}>veltrix</span>
    </span>
  );
}
