import { useState } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import { useAuth } from '../lib/auth';
import { useApi } from '../lib/useApi';
import { Icon } from './Icon';
import { ModeToggle } from './ModeToggle';
import { Logo, LogoMark } from './Logo';
import { ProBadge } from './ProLock';
import { Avatar, ErrorBoundary, Modal } from './ui';

export const NAV = {
  admin: [
    { to: '/dashboard', label: 'Dashboard', icon: 'dashboard' },
    { to: '/members', label: 'Members', icon: 'members' },
    { to: '/billing', label: 'Billing', icon: 'billing' },
    { to: '/coaching', label: 'Coaching', icon: 'coach', badge: 'coach', pro: 'coaching', showLocked: true },
    { to: '/floor', label: 'Floor', icon: 'floor' },
    { to: '/store', label: 'Store', icon: 'store' },
    { to: '/scorecard', label: 'Scorecard', icon: 'progress' },
    { to: '/settings', label: 'Settings', icon: 'settings' },
  ],
  trainer: [
    { to: '/dashboard', label: 'Dashboard', icon: 'dashboard' },
    { to: '/members', label: 'Members', icon: 'members' },
    { to: '/coaching', label: 'Coaching', icon: 'coach', badge: 'coach', pro: 'coaching' },
    { to: '/floor', label: 'Floor', icon: 'floor' },
    { to: '/clients', label: 'My clients', icon: 'plan' },
    { to: '/scorecard', label: 'Scorecard', icon: 'progress' },
    { to: '/shift', label: 'My shift', icon: 'shift' },
    { to: '/account', label: 'Account', icon: 'account' },
  ],
  member: [
    { to: '/home', label: 'Home', icon: 'home' },
    { to: '/plan', label: 'My plan', icon: 'plan' },
    { to: '/progress', label: 'Progress', icon: 'progress', pro: 'coaching' },
    { to: '/messages', label: 'Messages', icon: 'messages', badge: 'member', pro: 'coaching' },
    { to: '/account', label: 'Account', icon: 'account' },
  ],
  platform: [{ to: '/gyms', label: 'Gyms', icon: 'gyms' }],
};

const DOCK_LIMIT = 5;

function useBadges(role, coaching) {
  const coach = useApi(coaching && (role === 'admin' || role === 'trainer') ? '/coach/today' : null, { poll: 60000 });
  const member = useApi(coaching && role === 'member' ? '/coaching/summary' : null, { poll: 30000 });
  return {
    coach: coach.data ? coach.data.kpi.needs_review + coach.data.kpi.unread_messages + coach.data.kpi.checkins_to_answer : 0,
    member: member.data?.unread || 0,
  };
}

export function Shell() {
  const { me, signOut } = useAuth();
  const role = me.role;
  const features = me.features || [];
  // Pro items are hidden on Free, except a few owners see with a Pro badge (so they know it exists).
  const items = (NAV[role] || []).filter((i) => !i.pro || features.includes(i.pro) || i.showLocked);
  const locked = (i) => i.pro && !features.includes(i.pro);
  const badges = useBadges(role, features.includes('coaching'));
  const [more, setMore] = useState(false);
  const location = useLocation();
  const dock = items.length > DOCK_LIMIT ? items.slice(0, DOCK_LIMIT - 1) : items;
  const overflow = items.length > DOCK_LIMIT ? items.slice(DOCK_LIMIT - 1) : [];
  const roleLabel = { admin: 'Owner', trainer: 'Trainer', member: `Member ${me.member_code || ''}`, platform: 'Veltrix team' }[role];
  const count = (item) => (item.badge ? badges[item.badge] : 0);

  return (
    <div className="shell">
      <aside className="sidebar">
        <Logo size={30} />
        {me.gym && <div className="gym-name">{me.gym.name}</div>}
        <nav className="nav" aria-label="Main">
          {items.map((item) => (
            <NavLink key={item.to} to={item.to}>
              <Icon name={item.icon} />
              <span>{item.label}</span>
              {locked(item) ? <ProBadge /> : count(item) > 0 && <span className="count">{count(item)}</span>}
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-foot">
          <div className="row-between" style={{ padding: '0 4px 0 8px' }}>
            {me.tier && role !== 'platform' ? (
              <span className={`badge ${me.tier === 'pro' ? 'orchid' : ''}`}>
                {me.tier === 'pro' ? 'Veltrix Pro' : 'Veltrix Free'}
              </span>
            ) : <span />}
            <ModeToggle />
          </div>
          <div className="me">
            <Avatar name={me.full_name} size={34} />
            <div className="who">
              <strong>{me.full_name}</strong>
              <span>{roleLabel}</span>
            </div>
            <button className="quiet icon" onClick={signOut} aria-label="Sign out" title="Sign out">
              <Icon name="logout" size={18} className="" />
            </button>
          </div>
        </div>
      </aside>

      <div className="main">
        <header className="mobile-top">
          <span className="row" style={{ gap: 10 }}>
            <LogoMark size={28} />
            <span>
              <strong style={{ display: 'block', fontSize: 15, lineHeight: 1.2 }}>{me.gym?.name || 'Veltrix'}</strong>
              <span className="tiny muted">{roleLabel}</span>
            </span>
          </span>
          <span className="row" style={{ gap: 4, flexWrap: 'nowrap' }}>
            <ModeToggle />
            <button className="quiet small" onClick={signOut}>Sign out</button>
          </span>
        </header>
        <main className="page" id="main">
          <ErrorBoundary key={location.pathname}>
            <Outlet />
          </ErrorBoundary>
        </main>
      </div>

      <nav className="dock" aria-label="Main">
        {dock.map((item) => (
          <NavLink key={item.to} to={item.to}>
            <Icon name={item.icon} size={22} />
            <span>{item.label}</span>
            {count(item) > 0 && <span className="count">{count(item)}</span>}
          </NavLink>
        ))}
        {overflow.length > 0 && (
          <button type="button" onClick={() => setMore(true)} aria-haspopup="dialog">
            <Icon name="more" size={22} />
            <span>More</span>
          </button>
        )}
      </nav>
      {more && (
        <Modal title="More" narrow onClose={() => setMore(false)}>
          <div className="sheet-links">
            {overflow.map((item) => (
              <NavLink key={item.to} to={item.to} onClick={() => setMore(false)}>
                <Icon name={item.icon} />
                {item.label}
              </NavLink>
            ))}
          </div>
        </Modal>
      )}
    </div>
  );
}
