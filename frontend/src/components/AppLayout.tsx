import {useState} from 'react';
import {Link, NavLink, Outlet, useLocation} from 'react-router';
import {Menu, MenuContent, MenuItem, MenuSeparator, MenuTrigger} from '@ui-sdk/react/menu';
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
  const menuLinks = navItems.map(item => {
    const active = item.end ? location.pathname === item.to : location.pathname.startsWith(item.to);
    return (
      <MenuItem
        key={item.to}
        value={item.to}
        render={<Link to={item.to} className={`menu-nav-link${active ? ' active' : ''}`} />}
      >
        {item.label}
      </MenuItem>
    );
  });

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
            <Menu presentation="auto">
              <MenuTrigger className="menu-button" aria-label="Open navigation menu">
                Menu
              </MenuTrigger>
              <MenuContent className="mobile-menu-content" align="end" sideOffset={0}>
                {menuLinks}
                <MenuSeparator />
                <MenuItem value="signout" onSelect={() => signOut()}>
                  Sign out
                </MenuItem>
              </MenuContent>
            </Menu>
          </div>
        </div>
      </header>
      {logoutError && <p className="nav-error" role="alert">{logoutError}</p>}
      <main className="page-shell">
        <Outlet />
      </main>
    </div>
  );
}
