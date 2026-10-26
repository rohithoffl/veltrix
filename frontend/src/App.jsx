import { useState } from 'react';
import { BrowserRouter, NavLink, Navigate, Route, Routes } from 'react-router-dom';
import Login from './pages/Login';
import Attendance from './pages/Attendance';
import Memberships from './pages/Memberships';
import Shop from './pages/Shop';
import Trainer from './pages/Trainer';
import Admin from './pages/Admin';
import { TOKEN_KEY, decodeToken, isExpired } from './auth';

const ICONS = {
  attendance: <><rect x="3" y="4" width="18" height="18" rx="3" /><path d="M16 2v4M8 2v4M3 10h18" /></>,
  memberships: <><rect x="2" y="5" width="20" height="14" rx="3" /><path d="M2 10h20" /></>,
  shop: <><path d="M6 2 3 6v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V6l-3-4z" /><path d="M3 6h18M16 10a4 4 0 0 1-8 0" /></>,
  trainer: <><circle cx="12" cy="8" r="4" /><path d="M4 21a8 8 0 0 1 16 0" /></>,
  admin: <><rect x="3" y="3" width="7" height="9" rx="1.5" /><rect x="14" y="3" width="7" height="5" rx="1.5" /><rect x="14" y="12" width="7" height="9" rx="1.5" /><rect x="3" y="16" width="7" height="5" rx="1.5" /></>,
};

const NAV = [
  { to: '/attendance', label: 'Attendance', icon: 'attendance', roles: ['member', 'trainer', 'admin'] },
  { to: '/memberships', label: 'Memberships', icon: 'memberships', roles: ['member', 'admin'] },
  { to: '/shop', label: 'Fridge Store', icon: 'shop', roles: ['member', 'admin'] },
  { to: '/trainer', label: 'Trainer', icon: 'trainer', roles: ['trainer', 'admin'] },
  { to: '/admin', label: 'Admin', icon: 'admin', roles: ['admin'] },
];

function Icon({ name }) {
  return (
    <svg className="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {ICONS[name]}
    </svg>
  );
}

function readStoredToken() {
  const token = localStorage.getItem(TOKEN_KEY);
  const payload = decodeToken(token);
  return payload && !isExpired(payload) ? token : null;
}

export default function App() {
  const [token, setToken] = useState(readStoredToken);

  if (!token) {
    return (
      <Login
        onLogin={(newToken) => {
          localStorage.setItem(TOKEN_KEY, newToken);
          setToken(newToken);
        }}
      />
    );
  }

  const role = decodeToken(token)?.role;
  const links = NAV.filter((n) => n.roles.includes(role));
  const home = links[0]?.to || '/attendance';

  const logout = () => {
    localStorage.removeItem(TOKEN_KEY);
    setToken(null);
  };

  // Each page is only reachable for the roles that may use it. Anything else goes to the user's home page.
  const guard = (roles, element) => (roles.includes(role) ? element : <Navigate to={home} replace />);

  return (
    <BrowserRouter>
      <div className="app-shell">
        {/* Desktop and tablet: persistent sidebar */}
        <aside className="sidebar">
          <div className="brand">
            <span className="brand-mark">V</span>
            <strong>Veltrix</strong>
          </div>
          <nav className="sidebar-nav">
            {links.map((l) => (
              <NavLink key={l.to} to={l.to}>
                <Icon name={l.icon} />
                <span>{l.label}</span>
              </NavLink>
            ))}
          </nav>
          <button className="ghost sidebar-logout" onClick={logout}>Log out</button>
        </aside>

        <div className="main">
          <header className="mobile-header">
            <div className="brand">
              <span className="brand-mark">V</span>
              <strong>Veltrix</strong>
            </div>
            <button className="ghost small" onClick={logout}>Log out</button>
          </header>

          <main className="container">
            <Routes>
              <Route path="/attendance" element={guard(['member', 'trainer', 'admin'], <Attendance token={token} />)} />
              <Route path="/memberships" element={guard(['member', 'admin'], <Memberships token={token} />)} />
              <Route path="/shop" element={guard(['member', 'admin'], <Shop token={token} />)} />
              <Route path="/trainer" element={guard(['trainer', 'admin'], <Trainer token={token} />)} />
              <Route path="/admin" element={guard(['admin'], <Admin token={token} />)} />
              <Route path="*" element={<Navigate to={home} replace />} />
            </Routes>
          </main>
        </div>

        {/* Mobile: floating bottom nav */}
        <nav className="bottom-nav" aria-label="Main">
          {links.map((l) => (
            <NavLink key={l.to} to={l.to} aria-label={l.label}>
              <Icon name={l.icon} />
              <span>{l.label}</span>
            </NavLink>
          ))}
        </nav>
      </div>
    </BrowserRouter>
  );
}
