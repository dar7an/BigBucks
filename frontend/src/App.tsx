import {lazy, Suspense, useEffect} from 'react';
import {BrowserRouter, Navigate, Route, Routes, useLocation} from 'react-router';
import {AuthProvider, useAuth} from './auth';
import {PortfolioProvider} from './portfolio';
import {AppLayout} from './components/AppLayout';
import {AppSkeleton, AuthSkeleton, ErrorBlock} from './components/States';

const SignInPage = lazy(() => import('./routes/Auth').then(module => ({default: module.SignInPage})));
const SignUpPage = lazy(() => import('./routes/Auth').then(module => ({default: module.SignUpPage})));
const ResetPasswordPage = lazy(() => import('./routes/Auth').then(module => ({default: module.ResetPasswordPage})));
const OverviewPage = lazy(() => import('./routes/Overview').then(module => ({default: module.OverviewPage})));
const MarketsPage = lazy(() => import('./routes/Markets').then(module => ({default: module.MarketsPage})));
const MarketDetailPage = lazy(() => import('./routes/MarketDetail').then(module => ({default: module.MarketDetailPage})));
const ActivityPage = lazy(() => import('./routes/Activity').then(module => ({default: module.ActivityPage})));
const SettingsPage = lazy(() => import('./routes/Settings').then(module => ({default: module.SettingsPage})));

export function titleForPath(pathname: string) {
  if (pathname === '/') return 'Overview';
  if (pathname === '/markets') return 'Markets';
  if (pathname.startsWith('/markets/')) {
    const ticker = decodeURIComponent(pathname.slice('/markets/'.length).split('/')[0] || '').toUpperCase();
    return ticker ? `${ticker} market` : 'Market';
  }
  if (pathname === '/activity') return 'Ledger';
  if (pathname === '/settings') return 'Settings';
  if (pathname === '/signup') return 'Create account';
  if (pathname === '/reset-password') return 'Reset password';
  return 'Sign in';
}

function RouteOrientation() {
  const location = useLocation();
  const title = titleForPath(location.pathname);

  useEffect(() => {
    document.title = `${title} · BigBucks`;
    window.scrollTo(0, 0);
    const focusMain = () => {
      const main = document.querySelector('main[tabindex="-1"]');
      if (!(main instanceof HTMLElement)) return false;
      main.focus({preventScroll: true});
      return true;
    };
    if (!focusMain()) {
      const observer = new MutationObserver(() => {
        if (focusMain()) observer.disconnect();
      });
      observer.observe(document.documentElement, {childList: true, subtree: true});
      const timeout = window.setTimeout(() => observer.disconnect(), 3000);
      return () => {
        observer.disconnect();
        window.clearTimeout(timeout);
      };
    }
  }, [location.pathname, title]);

  return (
    <div className="sr-only" aria-live="polite" aria-atomic="true">
      <span key={location.key}>Navigated to {title}.</span>
    </div>
  );
}

function ProtectedApp() {
  const {user, checked, error, retryBootstrap} = useAuth();
  const location = useLocation();

  if (!checked) {
    return <AppSkeleton />;
  }
  if (!user && error) {
    return (
      <main className="boot-screen">
        <ErrorBlock error={new Error(`Could not check your session. ${error}`)} onRetry={retryBootstrap} />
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

function RouteFallback() {
  const location = useLocation();
  const authRoute = ['/signin', '/signup', '/reset-password'].includes(location.pathname);
  return authRoute ? <AuthSkeleton /> : <AppSkeleton />;
}

function AppRoutes() {
  return (
    <Suspense fallback={<RouteFallback />}>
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
      <RouteOrientation />
      <AuthProvider>
        <AppRoutes />
      </AuthProvider>
    </BrowserRouter>
  );
}
