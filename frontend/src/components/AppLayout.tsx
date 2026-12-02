import {lazy, Suspense, useEffect, useState} from 'react';
import {Link, NavLink, Outlet} from 'react-router';
import {useAuth} from '../auth';
import {usePortfolio} from '../portfolio';
import {cents} from '../lib/format';
import {Button} from './Button';

const MobileNavMenu = lazy(() => import('./MobileNavMenu'));

const navItems = [
  {to: '/', label: 'Overview', end: true},
  {to: '/markets', label: 'Markets'},
  {to: '/activity', label: 'Activity'},
  {to: '/settings', label: 'Settings'},
];

function useMobileNavigation() {
  const [enabled, setEnabled] = useState(() => window.matchMedia('(max-width: 760px)').matches);

  useEffect(() => {
    const query = window.matchMedia('(max-width: 760px)');
    const update = () => setEnabled(query.matches);
    update();
    query.addEventListener('change', update);
    return () => query.removeEventListener('change', update);
  }, []);

  return enabled;
}

export function AppLayout() {
  const {user, logout} = useAuth();
  const portfolio = usePortfolio();
  const mobileNavigation = useMobileNavigation();
  const [logoutError, setLogoutError] = useState('');

  async function signOut() {
    setLogoutError('');
    try {
      await logout();
    } catch (error) {
      setLogoutError(error instanceof Error ? error.message : 'Could not sign out.');
    }
  }

  const links = navItems.map(item => (
    <NavLink key={item.to} to={item.to} end={item.end} className={({isActive}) => `nav-link${isActive ? ' active' : ''}`}>
      {item.label}
    </NavLink>
  ));
  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="topbar-inner">
          <Link to="/" className="wordmark" aria-label="BigBucks overview">
            BIGBUCKS
          </Link>
          <nav className="desktop-nav" aria-label="Primary">
            {links}
          </nav>
          <div className="topbar-right">
            <span className="nav-cash" aria-label="Available cash">
              {portfolio.data ? cents(portfolio.data.cash_cents) : '—'}
            </span>
            <span className="nav-account" title={user?.email}>{user?.display_name || user?.email}</span>
            <Button variant="quiet" className="signout-button" onClick={signOut} pendingAnnouncement="Signing out">
              Sign out
            </Button>
            {mobileNavigation && (
              <Suspense fallback={<button className="menu-button" type="button" disabled>Menu</button>}>
                <MobileNavMenu items={navItems} onSignOut={signOut} />
              </Suspense>
            )}
          </div>
        </div>
      </header>
      {logoutError && <p className="nav-error" role="alert">{logoutError}</p>}
      <main className="page-shell" tabIndex={-1}>
        <Outlet />
      </main>
    </div>
  );
}
