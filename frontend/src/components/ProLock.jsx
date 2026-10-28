import { useAuth } from '../lib/auth';
import { Icon } from './Icon';
import { Modal } from './ui';

const PERKS = [
  'Personalised AI training plans with daily calorie and protein targets',
  'Indian meal plans for veg, egg, non-veg, Jain and vegan members',
  'Coach review: health flags and pain go to a trainer before the plan',
  'Weekly check-ins, progress charts and chat with the coach',
  'Contest prep timelines',
  'Automatic WhatsApp welcome and renewal reminders',
  'Every dashboard chart, with click-through details and CSV export',
];

function Body({ compact }) {
  const { me } = useAuth();
  const owner = me?.role === 'admin';
  return (
    <div className="stack">
      <span className="badge orchid" style={{ alignSelf: 'flex-start' }}>Veltrix Pro</span>
      <h2 style={{ fontSize: compact ? 20 : 24 }}>{owner ? 'Unlock this with Veltrix Pro' : 'This is part of Veltrix Pro'}</h2>
      <p className="muted">
        {owner
          ? `${me.gym?.name} is on the Free plan. Pro adds:`
          : 'Your gym is on the Free plan. Ask the front desk about Pro, which adds:'}
      </p>
      <ul className="stack-sm" style={{ listStyle: 'none', padding: 0, margin: 0 }}>
        {PERKS.map((p) => (
          <li key={p} className="row" style={{ alignItems: 'flex-start', flexWrap: 'nowrap' }}>
            <Icon name="check" size={18} className="good" />
            <span>{p}</span>
          </li>
        ))}
      </ul>
      {owner && <p className="small muted">To upgrade, contact the Veltrix team who set up your account.</p>}
    </div>
  );
}

/** Full-page lock for a Pro-only screen. */
export function ProLock() {
  return <section className="panel raised" style={{ maxWidth: 640 }}><Body /></section>;
}

/** Pop-up lock, e.g. when a Free owner clicks a chart. */
export function ProLockModal({ onClose }) {
  return (
    <Modal title="Veltrix Pro" narrow onClose={onClose}>
      <Body compact />
      <div className="form-actions" style={{ marginTop: 16 }}><button onClick={onClose}>Got it</button></div>
    </Modal>
  );
}

/** Small badge for nav items and panels. */
export function ProBadge() {
  return <span className="badge orchid" style={{ marginLeft: 'auto', fontSize: 11, padding: '1px 8px' }}>Pro</span>;
}
