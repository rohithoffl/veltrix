import { useEffect, useState } from 'react';
import { GymBrand } from './GymLogo';
import { Logo, LogoMark } from './Logo';
import { ModeToggle } from './ModeToggle';
import { PulseField } from './PulseField';

const LINES = [
  ['Members show up. Veltrix keeps count.', 'Geofenced check-ins and streaks, with no front-desk register.'],
  ['Renewals on time, without the reminder calls.', 'Who is due this week, and a WhatsApp message ready for each.'],
  ['A plan in a minute. A coach one message away.', 'Training splits, Indian meals and weekly check-ins.'],
  ['Every rupee accounted for.', 'Cash, UPI and online payments with GST invoices.'],
];

/** The pitch under the banner when we know who is signing in (the sign-in page passes `audience`). */
const PITCH = {
  member: ['A plan in a minute. A coach one message away.', 'Training splits, Indian meals and weekly check-ins.'],
  staff: ['Every rupee, renewal and check-in in one place.', 'Built for busy gym floors.'],
};

/**
 * Sign-in banner. When a gym is known it takes the place of "Veltrix" at the top, and Veltrix moves to the
 * bottom-right corner of the banner, so the gym's identity leads without the product disappearing.
 */
export function AuthLayout({ children, top, gym, audience }) {
  const [i, setI] = useState(0);
  useEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return undefined;
    const t = setInterval(() => setI((x) => (x + 1) % LINES.length), 5200);
    return () => clearInterval(t);
  }, []);
  const branded = Boolean(gym && gym.name);

  return (
    <div className="auth">
      <section className="auth-brand" aria-label={branded ? gym.name : 'Veltrix'}>
        {branded ? <GymBrand gym={gym} size={44} /> : <Logo size={36} />}
        <h2 className="auth-motto">Strong gyms<br />run on rhythm.</h2>
        <p className="auth-lede">
          Check-ins, renewals, coaching and payments, kept in step for owners, trainers and members.
        </p>
        <PulseField />
        <div className="auth-lines" aria-live="off">
          {PITCH[audience] ? (
            <p key={audience} className="auth-line auth-pitch">
              {PITCH[audience][0]}
              <span>{PITCH[audience][1]}</span>
            </p>
          ) : LINES.map(([a, b], n) => (
            <p key={a} className="auth-line" data-hidden={n !== i}>
              {a}
              <span>{b}</span>
            </p>
          ))}
        </div>
        {branded && (
          <div className="auth-powered" aria-label="Powered by Veltrix">
            <span>Powered by</span>
            <LogoMark size={20} />
            <strong>veltrix</strong>
          </div>
        )}
      </section>
      <section className="auth-side">
        <div className="auth-top">{top}<ModeToggle /></div>
        <div className="auth-form-wrap">{children}</div>
        <footer className="auth-foot">
          <span>© 2026 Veltrix</span>
          <span>Built for Indian gyms</span>
        </footer>
      </section>
    </div>
  );
}
