import { Suspense, lazy } from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { Shell } from './components/Shell';
import { ErrorBoundary, PageSkeleton, ToastProvider } from './components/ui';
import { AuthProvider, useAuth } from './lib/auth';
import { ThemeProvider, useGymTheme } from './lib/theme';
import Login from './pages/auth/Login';
import { ProLock } from './components/ProLock';
import { ConnectionBanner } from './components/ConnectionBanner';

const Join = lazy(() => import('./pages/auth/Join'));
const Enquire = lazy(() => import('./pages/auth/Enquire'));
const PlatformLogin = lazy(() => import('./pages/auth/PlatformLogin'));
const Onboarding = lazy(() => import('./pages/member/Onboarding'));
const Dashboard = lazy(() => import('./pages/owner/Dashboard'));
const Members = lazy(() => import('./pages/owner/Members'));
const MemberDetail = lazy(() => import('./pages/owner/MemberDetail'));
const Billing = lazy(() => import('./pages/owner/Billing'));
const Floor = lazy(() => import('./pages/owner/Floor'));
const Facilities = lazy(() => import('./pages/owner/Facilities'));
const Leads = lazy(() => import('./pages/owner/Leads'));
const Store = lazy(() => import('./pages/owner/Store'));
const Requests = lazy(() => import('./pages/owner/Requests'));
const Settings = lazy(() => import('./pages/owner/Settings'));
const CoachToday = lazy(() => import('./pages/coach/Today'));
const Clients = lazy(() => import('./pages/coach/Clients'));
const ClientRecord = lazy(() => import('./pages/coach/ClientRecord'));
const Shift = lazy(() => import('./pages/coach/Shift'));
const Home = lazy(() => import('./pages/member/Home'));
const Plan = lazy(() => import('./pages/member/Plan'));
const Progress = lazy(() => import('./pages/member/Progress'));
const Messages = lazy(() => import('./pages/member/Messages'));
const Account = lazy(() => import('./pages/member/Account'));
const Shop = lazy(() => import('./pages/member/Shop'));
const Achievements = lazy(() => import('./pages/member/Achievements'));
const LeaderboardPage = lazy(() => import('./pages/member/Leaderboard'));
const Records = lazy(() => import('./pages/member/Records'));
const Scorecard = lazy(() => import('./pages/coach/Scorecard'));
const TV = lazy(() => import('./pages/owner/TV'));
const Gyms = lazy(() => import('./pages/platform/Gyms'));
const GymDetail = lazy(() => import('./pages/platform/GymDetail'));
const Overview = lazy(() => import('./pages/platform/Overview'));
const Monitoring = lazy(() => import('./pages/platform/Monitoring'));
const VxInvoices = lazy(() => import('./pages/platform/VxInvoices'));
const PlatformSecurity = lazy(() => import('./pages/platform/Security'));

const HOME = { admin: '/dashboard', trainer: '/dashboard', member: '/home', platform: '/overview' };

function Splash({ text = 'Loading Veltrix…' }) {
  return (
    <div style={{ minHeight: '100vh', display: 'grid', placeItems: 'center' }} aria-busy="true">
      <span className="muted">{text}</span>
    </div>
  );
}

function Routed() {
  const { me, status, reload } = useAuth();
  // A signed-in person sees their gym's colours; the Veltrix team and signed-out pages see the default.
  useGymTheme(status === 'signed-in' ? me?.gym?.theme : null);

  if (status === 'loading') return <Splash />;
  if (status === 'offline') {
    return (
      <div style={{ minHeight: '100vh', display: 'grid', placeItems: 'center', padding: 20 }}>
        <div className="panel stack" style={{ maxWidth: 420 }}>
          <h2>Can't reach Veltrix</h2>
          <p className="muted">Check your internet connection. If the gym has just opened, the server may take up to a minute to wake up.</p>
          <button onClick={reload}>Try again</button>
        </div>
      </div>
    );
  }

  if (status !== 'signed-in') {
    return (
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/g/:code" element={<Login />} />
        <Route path="/join/:code" element={<Join />} />
        <Route path="/enquire/:code" element={<Enquire />} />
        <Route path="/platform/login" element={<PlatformLogin />} />
        <Route path="*" element={<Navigate to="/login" replace />} />
      </Routes>
    );
  }

  const role = me.role;
  const features = me.features || [];
  const coaching = features.includes('coaching');
  const home = role === 'trainer' && !coaching ? '/clients' : HOME[role];
  const needsOnboarding = role === 'member' && !me.has_profile;
  const allow = (roles, el) => (roles.includes(role) ? el : <Navigate to={home} replace />);
  const pro = (feature, el) => (features.includes(feature) ? el : <ProLock />);

  if (needsOnboarding) {
    return (
      <Routes>
        <Route path="/welcome" element={<Onboarding />} />
        <Route path="*" element={<Navigate to="/welcome" replace />} />
      </Routes>
    );
  }

  return (
    <Routes>
      <Route path="/welcome" element={role === 'member' ? <Onboarding /> : <Navigate to={home} replace />} />
      <Route path="/enquire/:code" element={<Enquire />} />
      <Route path="/tv" element={allow(['admin', 'trainer'], <TV />)} />
      <Route element={<Shell />}>
        <Route path="/dashboard" element={allow(['admin', 'trainer'], <Dashboard />)} />
        <Route path="/members" element={allow(['admin', 'trainer'], <Members />)} />
        <Route path="/members/:id" element={allow(['admin', 'trainer'], <MemberDetail />)} />
        <Route path="/billing" element={allow(['admin'], <Billing />)} />
        <Route path="/facilities" element={allow(['admin', 'trainer'], <Facilities />)} />
        <Route path="/leads" element={allow(['admin', 'trainer'], <Leads />)} />
        <Route path="/floor" element={allow(['admin', 'trainer'], <Floor />)} />
        <Route path="/store" element={allow(['admin'], <Store />)} />
        <Route path="/requests" element={allow(['admin', 'trainer'], <Requests />)} />
        <Route path="/settings" element={allow(['admin'], <Settings />)} />
        <Route path="/coaching" element={allow(['admin', 'trainer'], pro('coaching', <CoachToday />))} />
        <Route path="/clients" element={allow(['admin', 'trainer'], <Clients />)} />
        <Route path="/clients/:id" element={allow(['admin', 'trainer'], <ClientRecord />)} />
        <Route path="/shift" element={allow(['trainer', 'admin'], <Shift />)} />
        <Route path="/home" element={allow(['member'], <Home />)} />
        <Route path="/plan" element={allow(['member'], <Plan />)} />
        <Route path="/progress" element={allow(['member'], pro('coaching', <Progress />))} />
        <Route path="/messages" element={allow(['member'], pro('coaching', <Messages />))} />
        <Route path="/shop" element={allow(['member'], <Shop />)} />
        <Route path="/achievements" element={allow(['member'], <Achievements />)} />
        <Route path="/leaderboard" element={allow(['member'], <LeaderboardPage />)} />
        <Route path="/records" element={allow(['member'], <Records />)} />
        <Route path="/scorecard" element={allow(['admin', 'trainer'], <Scorecard />)} />
        <Route path="/account" element={allow(['member', 'trainer'], <Account />)} />
        <Route path="/overview" element={allow(['platform'], <Overview />)} />
        <Route path="/gyms" element={allow(['platform'], <Gyms />)} />
        <Route path="/gyms/:id" element={allow(['platform'], <GymDetail />)} />
        <Route path="/invoices" element={allow(['platform'], <VxInvoices />)} />
        <Route path="/monitoring" element={allow(['platform'], <Monitoring />)} />
        <Route path="/security" element={allow(['platform'], <PlatformSecurity />)} />
      </Route>
      <Route path="*" element={<Navigate to={home} replace />} />
    </Routes>
  );
}

export default function App() {
  return (
    <ErrorBoundary>
      <BrowserRouter>
        <ThemeProvider>
        <AuthProvider>
          <ToastProvider>
            <ConnectionBanner />
            <Suspense fallback={<div className="page"><PageSkeleton /></div>}>
              <Routed />
            </Suspense>
          </ToastProvider>
        </AuthProvider>
        </ThemeProvider>
      </BrowserRouter>
    </ErrorBoundary>
  );
}
