import {lazy, Suspense} from 'react';
import {BrowserRouter, Navigate, Route, Routes, useLocation} from 'react-router';
import {AuthProvider, useAuth} from './auth';
import {PortfolioProvider} from './portfolio';
import {AppLayout} from './components/AppLayout';
import {LoadingBlock} from './components/States';

const SignInPage = lazy(() => import('./routes/Auth').then(module => ({default: module.SignInPage})));
const SignUpPage = lazy(() => import('./routes/Auth').then(module => ({default: module.SignUpPage})));
const ResetPasswordPage = lazy(() => import('./routes/Auth').then(module => ({default: module.ResetPasswordPage})));
const OverviewPage = lazy(() => import('./routes/Overview').then(module => ({default: module.OverviewPage})));
const MarketsPage = lazy(() => import('./routes/Markets').then(module => ({default: module.MarketsPage})));
const MarketDetailPage = lazy(() => import('./routes/MarketDetail').then(module => ({default: module.MarketDetailPage})));
const ActivityPage = lazy(() => import('./routes/Activity').then(module => ({default: module.ActivityPage})));
const SettingsPage = lazy(() => import('./routes/Settings').then(module => ({default: module.SettingsPage})));

function ProtectedApp() {
  const {user, checked} = useAuth();
  const location = useLocation();

  if (!checked) {
    return (
      <main className="boot-screen">
        <LoadingBlock lines={3} />
      </main>
    );
  }
  if (!user) return <Navigate to="/signin" replace state={{from: location.pathname + location.search}} />;
  return (
    <PortfolioProvider>
      <AppLayout />
    </PortfolioProvider>
  );
}

function AppRoutes() {
  return (
    <Suspense fallback={<main className="boot-screen"><LoadingBlock lines={3} /></main>}>
      <Routes>
        <Route path="/signin" element={<SignInPage />} />
        <Route path="/signup" element={<SignUpPage />} />
        <Route path="/reset-password" element={<ResetPasswordPage />} />
        <Route element={<ProtectedApp />}>
          <Route index element={<OverviewPage />} />
          <Route path="markets" element={<MarketsPage />} />
          <Route path="markets/:ticker" element={<MarketDetailPage />} />
          <Route path="activity" element={<ActivityPage />} />
          <Route path="settings" element={<SettingsPage />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Suspense>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <AppRoutes />
      </AuthProvider>
    </BrowserRouter>
  );
}
