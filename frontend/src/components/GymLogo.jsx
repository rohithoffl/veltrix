import { useState } from 'react';
import { API_URL } from '../lib/api';

/**
 * The gym's own logo (square, rounded) with initials as the fallback. The image is served by the API
 * (see /auth/gym/{code}/logo) and cached by version, so a new upload shows up straight away.
 * The Veltrix mark is a separate component and is never replaced by this one.
 */
export function GymLogo({ gym, size = 36 }) {
  const [failed, setFailed] = useState(false);
  const name = gym?.name || '';
  const initials = name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]).join('').toUpperCase() || 'G';
  const showImage = gym?.code && gym?.logo_v && !failed;
  return (
    <span className="gym-logo" style={{ width: size, height: size, fontSize: size * 0.4 }} aria-hidden="true">
      {showImage ? (
        <img
          src={`${API_URL}/auth/gym/${encodeURIComponent(gym.code)}/logo?v=${encodeURIComponent(gym.logo_v)}`}
          alt=""
          width={size}
          height={size}
          loading="eager"
          decoding="async"
          onError={() => setFailed(true)}
        />
      ) : (
        initials
      )}
    </span>
  );
}

/** Gym logo + name as one lockup (used on the sign-in banner, the sidebar and the mobile top bar). */
export function GymBrand({ gym, size = 36, stacked = false }) {
  return (
    <span className={`gym-brand${stacked ? ' stacked' : ''}`}>
      <GymLogo gym={gym} size={size} />
      <span className="gym-brand-name" style={{ fontSize: Math.max(15, size * 0.5) }}>{gym?.name}</span>
    </span>
  );
}
