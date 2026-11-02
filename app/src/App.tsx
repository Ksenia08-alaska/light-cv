import { lazy, Suspense, type ReactNode } from 'react';
import { Navigate, Route, Routes, useLocation } from 'react-router-dom';
import { useAuth } from './lib/auth';
import { Loading } from './components/ui';
import Layout from './components/Layout';
import { Login, Signup, Forgot, Reset, Invite, Verify, Confirm } from './pages/auth/Auth';

const Dashboard = lazy(() => import('./pages/app/Dashboard'));
const Campaigns = lazy(() => import('./pages/app/Campaigns'));
const CampaignNew = lazy(() => import('./pages/app/CampaignNew'));
const CampaignView = lazy(() => import('./pages/app/CampaignView'));
const ApplicationView = lazy(() => import('./pages/app/ApplicationView'));
const Pool = lazy(() => import('./pages/app/Pool'));
const Team = lazy(() => import('./pages/app/Team'));
const Settings = lazy(() => import('./pages/app/Settings'));
const Requests = lazy(() => import('./pages/app/Requests'));
const BillingPage = lazy(() => import('./pages/app/Credits').then((m) => ({ default: m.BillingPage })));
const CandidateFlow = lazy(() => import('./pages/candidate/CandidateFlow'));
const Health = lazy(() => import('./pages/app/Health'));
const HealthReport = lazy(() => import('./pages/app/HealthReport'));
const Adapt = lazy(() => import('./pages/pulse/Adapt'));
const Pulse = lazy(() => import('./pages/pulse/Pulse'));
const PulseMe = lazy(() => import('./pages/pulse/Me'));

function Private({ children }: { children: ReactNode }) {
  const { me, loading } = useAuth();
  const loc = useLocation();
  if (loading) return <Loading />;
  if (!me) return <Navigate to={`/login?next=${encodeURIComponent(loc.pathname + loc.search)}`} replace />;
  if (!me.organization) return <Navigate to="/login" replace />;
  return <>{children}</>;
}

function PublicOnly({ children }: { children: ReactNode }) {
  const { me, loading } = useAuth();
  if (loading) return <Loading />;
  if (me?.organization) return <Navigate to="/app" replace />;
  return <>{children}</>;
}

export default function App() {
  return (
    <Suspense fallback={<Loading />}>
      <Routes>
        <Route path="/" element={<Navigate to="/app" replace />} />
        <Route path="/login" element={<PublicOnly><Login /></PublicOnly>} />
        <Route path="/signup" element={<PublicOnly><Signup /></PublicOnly>} />
        <Route path="/forgot" element={<Forgot />} />
        <Route path="/reset/:uid/:token" element={<Reset />} />
        <Route path="/invite/:token" element={<Invite />} />
        <Route path="/verify/:token" element={<Verify />} />
        <Route path="/confirm/:token" element={<Confirm />} />
        <Route path="/c/:token" element={<CandidateFlow />} />
        <Route path="/p/:token" element={<Pulse />} />
        <Route path="/me/:token" element={<PulseMe />} />
        <Route path="/a/:token" element={<Adapt />} />
        <Route path="/report/health" element={<Private><HealthReport /></Private>} />
        <Route path="/app" element={<Private><Layout /></Private>}>
          <Route index element={<Dashboard />} />
          <Route path="campaigns" element={<Campaigns />} />
          <Route path="campaigns/new" element={<CampaignNew />} />
          <Route path="campaigns/:id" element={<CampaignView />} />
          <Route path="applications/:id" element={<ApplicationView />} />
          <Route path="pool" element={<Pool />} />
          <Route path="team" element={<Team />} />
          <Route path="settings" element={<Settings />} />
          <Route path="billing" element={<BillingPage />} />
          <Route path="requests" element={<Requests />} />
          <Route path="health" element={<Health />} />
          <Route path="audit" element={<Navigate to="/app" replace />} />
        </Route>
        <Route path="*" element={<Navigate to="/app" replace />} />
      </Routes>
    </Suspense>
  );
}
