import {useEffect, useState} from 'react';
import {Link, NavLink, Outlet, useLocation} from 'react-router';
import {useAuth} from '../auth';
import {usePortfolio} from '../portfolio';
import {cents} from '../lib/format';
import {Button} from './Button';

const navItems = [
  {to: '/', label: 'Overview', end: true},
  {to: '/markets', label: 'Markets'},
  {to: '/activity', label: 'Activity'},
  {to: '/settings', label: 'Settings'},
];

export function AppLayout() {
  const {user, logout} = useAuth();
  const portfolio = usePortfolio();
  const location = useLocation();
  const [menuOpenPath, setMenuOpenPath] = useState<string | null>(null);
  const menuOpen = menuOpenPath === location.pathname;
  const [logoutError, setLogoutError] = useState('');

  useEffect(() => {
    if (!menuOpen) return;
    function close(event: KeyboardEvent) {
      if (event.key === 'Escape') setMenuOpenPath(null);
    }
    window.addEventListener('keydown', close);
    return () => window.removeEventListener('keydown', close);
  }, [menuOpen]);

  async function signOut() {
    setLogoutError('');
    try {
      await logout();
    } catch (error) {
      setLogoutError(error instanceof Error ? error.message : 'Could not sign out.');
    }
  }

  const links = navItems.map(item => (
    <NavLink key={item.to} to={item.to} end={item.end} onClick={() => setMenuOpenPath(null)} className={({isActive}) => `nav-link${isActive ? ' active' : ''}`}>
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
            <button className="menu-button" type="button" aria-expanded={menuOpen} aria-controls="mobile-navigation" onClick={() => setMenuOpenPath(menuOpen ? null : location.pathname)}>
              {menuOpen ? 'Close' : 'Menu'}
            </button>
          </div>
        </div>
        {menuOpen && (
          <nav id="mobile-navigation" className="mobile-nav" aria-label="Primary mobile">
            {links}
          </nav>
        )}
      </header>
      {logoutError && <p className="nav-error" role="alert">{logoutError}</p>}
      <main className="page-shell">
        <Outlet />
      </main>
    </div>
  );
}
