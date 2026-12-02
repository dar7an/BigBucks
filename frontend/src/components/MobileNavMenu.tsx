import {Link, useLocation} from 'react-router';
import {Menu, MenuContent, MenuItem, MenuSeparator, MenuTrigger} from '@ui-sdk/react/menu';

type NavigationItem = {
  to: string;
  label: string;
  end?: boolean;
};

type MobileNavMenuProps = {
  items: NavigationItem[];
  onSignOut: () => Promise<void>;
};

export default function MobileNavMenu({items, onSignOut}: MobileNavMenuProps) {
  const location = useLocation();
  const menuLinks = items.map(item => {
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
    <Menu presentation="auto">
      <MenuTrigger className="menu-button" aria-label="Open navigation menu">
        Menu
      </MenuTrigger>
      <MenuContent className="mobile-menu-content" align="end" sideOffset={0}>
        {menuLinks}
        <MenuSeparator />
        <MenuItem value="signout" onSelect={() => onSignOut()}>
          Sign out
        </MenuItem>
        <MenuSeparator />
        <MenuItem value="close-menu" className="menu-close-item">
          Close menu
        </MenuItem>
      </MenuContent>
    </Menu>
  );
}
