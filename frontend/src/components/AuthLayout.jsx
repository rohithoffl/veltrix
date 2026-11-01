import { useEffect, useState } from 'react';
import { Logo } from './Logo';
import { ModeToggle } from './ModeToggle';
import { PulseField } from './PulseField';

const LINES = [
  ['Members show up. Veltrix keeps count.', 'Geofenced check-ins and streaks, with no front-desk register.'],
  ['Renewals on time, without the reminder calls.', 'Who is due this week, and a WhatsApp message ready for each.'],
  ['A plan in a minute. A coach one message away.', 'Training splits, Indian meals and weekly check-ins.'],
  ['Every rupee accounted for.', 'Cash, UPI and online payments with GST invoices.'],
];

export function AuthLayout({ children, top }) {
  const [i, setI] = useState(0);
  useEffect(() => {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return undefined;
    const t = setInterval(() => setI((x) => (x + 1) % LINES.length), 5200);
    return () => clearInterval(t);
  }, []);

  return (
    <div className="auth">
      <section className="auth-brand" aria-label="Veltrix">
        <Logo size={36} />
        <h2 className="auth-motto">Strong gyms<br />run on rhythm.</h2>
        <p className="auth-lede">
          Check-ins, renewals, coaching and payments, kept in step for owners, trainers and members.
        </p>
        <PulseField />
        <div className="auth-lines" aria-live="off">
          {LINES.map(([a, b], n) => (
            <p key={a} className="auth-line" data-hidden={n !== i}>
              {a}
              <span>{b}</span>
            </p>
          ))}
        </div>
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
