import { useEffect, useState } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import { useAuth } from '../lib/auth';
import { useApi } from '../lib/useApi';
import { Icon } from './Icon';
import { ModeToggle } from './ModeToggle';
import { GymBrand, GymLogo } from './GymLogo';
import { Logo, LogoMark } from './Logo';
import { ProBadge } from './ProLock';
import { Avatar, ErrorBoundary, Modal } from './ui';
import { setToken } from '../lib/api';
import { RETURN_KEY } from '../lib/support';

export const NAV = {
  admin: [
    { to: '/dashboard', label: 'Dashboard', icon: 'dashboard' },
    { to: '/members', label: 'Members', icon: 'members' },
    { to: '/leads', label: 'Leads', icon: 'leads', badge: 'leads', feature: 'leads' },
    { to: '/billing', label: 'Billing', icon: 'billing' },
    { to: '/coaching', label: 'Coaching', icon: 'coach', badge: 'coach', pro: 'coaching', showLocked: true },
    { to: '/floor', label: 'Floor', icon: 'floor' },
    { to: '/facilities', label: 'Facilities', icon: 'snow', feature: 'facilities' },
    { to: '/requests', label: 'Requests', icon: 'messages', badge: 'orders', shop: true },
    { to: '/store', label: 'Store', icon: 'store', shop: true },
    { to: '/scorecard', label: 'Scorecard', icon: 'progress' },
    { to: '/settings', label: 'Settings', icon: 'settings' },
  ],
  trainer: [
    { to: '/dashboard', label: 'Dashboard', icon: 'dashboard' },
    { to: '/members', label: 'Members', icon: 'members' },
    { to: '/leads', label: 'Leads', icon: 'leads', badge: 'leads', feature: 'leads' },
    { to: '/coaching', label: 'Coaching', icon: 'coach', badge: 'coach', pro: 'coaching' },
    { to: '/floor', label: 'Floor', icon: 'floor' },
    { to: '/facilities', label: 'Facilities', icon: 'snow', feature: 'facilities' },
    { to: '/requests', label: 'Requests', icon: 'messages', badge: 'orders', shop: true },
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
  platform: [
    { to: '/overview', label: 'Overview', icon: 'dashboard' },
    { to: '/gyms', label: 'Gyms', icon: 'gyms' },
    { to: '/invoices', label: 'Invoices', icon: 'billing' },
    { to: '/monitoring', label: 'Monitoring', icon: 'progress' },
    { to: '/security', label: 'Security', icon: 'settings' },
  ],
};

const DOCK_LIMIT = 5;
export const SHOP_KEYS = ['store', 'supplements', 'cafe', 'marketplace'];

/** The product credit. Fixed wording and size, so a gym's branding never pushes Veltrix out. */
function VeltrixCredit({ mobile = false }) {
  return (
    <div className={`veltrix-credit${mobile ? ' mobile' : ''}`}>
      <LogoMark size={16} />
      <span>© 2026 Veltrix</span>
    </div>
  );
}

function useBadges(role, coaching, shop, leads) {
  const orders = useApi(shop && (role === 'admin' || role === 'trainer') ? '/shop/orders/open-count' : null, { poll: 30000 });
  const coach = useApi(coaching && (role === 'admin' || role === 'trainer') ? '/coach/today' : null, { poll: 60000 });
  const member = useApi(coaching && role === 'member' ? '/coaching/summary' : null, { poll: 30000 });
  const lead = useApi(leads && (role === 'admin' || role === 'trainer') ? '/gym/leads/summary' : null, { poll: 60000 });
  return {
    leads: lead.data ? lead.data.due_today + lead.data.overdue : 0,
    coach: coach.data ? coach.data.kpi.needs_review + coach.data.kpi.unread_messages + coach.data.kpi.checkins_to_answer : 0,
    member: member.data?.unread || 0,
    orders: orders.data?.open || 0,
  };
}

/** Shown while the Veltrix team is inside a gym on a support session. Exit puts their own session back. */
function SupportBanner() {
  function exit() {
    let back = null;
    try {
      back = sessionStorage.getItem(RETURN_KEY);
      sessionStorage.removeItem(RETURN_KEY);
    } catch { /* ignore */ }
    setToken(back || null);
    window.location.assign(back ? '/gyms' : '/platform/login');
  }
  return (
    <div className="alert warn support-banner" role="status">
      <span className="grow">Support session: you are viewing this gym as its owner. It ends on its own after 30 minutes.</span>
      <button type="button" className="secondary small" onClick={exit}>Back to Veltrix</button>
    </div>
  );
}

export function Shell() {
  const { me, signOut } = useAuth();
  const role = me.role;
  const features = me.features || [];
  // Pro items are hidden on Free, except a few owners see with a Pro badge (so they know it exists).
  const hasShop = SHOP_KEYS.some((k) => features.includes(k));
  const simple = role === 'member' && Boolean(me.simple_ui);
  // The simple screens show three things only: Home, My plan and Account.
  const items = (NAV[role] || [])
    .filter((i) => !i.pro || features.includes(i.pro) || i.showLocked)
    .filter((i) => !i.shop || hasShop)
    .filter((i) => !i.feature || features.includes(i.feature))
    .filter((i) => !simple || ['/home', '/plan', '/account'].includes(i.to));
  useEffect(() => {
    document.body.classList.toggle('simple-ui', simple);
    return () => document.body.classList.remove('simple-ui');
  }, [simple]);
  const locked = (i) => i.pro && !features.includes(i.pro);
  const badges = useBadges(role, features.includes('coaching'), hasShop, features.includes('leads'));
  const [more, setMore] = useState(false);
  const location = useLocation();
  const dock = items.length > DOCK_LIMIT ? items.slice(0, DOCK_LIMIT - 1) : items;
  const overflow = items.length > DOCK_LIMIT ? items.slice(DOCK_LIMIT - 1) : [];
  const roleLabel = { admin: 'Owner', trainer: 'Trainer', member: `Member ${me.member_code || ''}`, platform: 'Veltrix team' }[role];
  const count = (item) => (item.badge ? badges[item.badge] : 0);

  return (
    <div className="shell">
      <aside className="sidebar">
        {me.gym && role !== 'platform' ? <GymBrand gym={me.gym} size={36} /> : <Logo size={30} />}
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
          <VeltrixCredit />
        </div>
      </aside>

      <div className="main">
        {me.support_session && <SupportBanner />}
        <header className="mobile-top">
          <span className="row" style={{ gap: 10 }}>
            {me.gym && role !== 'platform' ? <GymLogo gym={me.gym} size={32} /> : <LogoMark size={28} />}
            <span>
              <strong style={{ display: 'block', fontSize: 15, lineHeight: 1.2 }}>{role === 'platform' ? 'Veltrix' : me.gym?.name || 'Veltrix'}</strong>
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
        <VeltrixCredit mobile />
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
