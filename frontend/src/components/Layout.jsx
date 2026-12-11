import { useState } from 'react';
import { Link, NavLink, Outlet } from 'react-router-dom';

const LINKS = [
  { to: '/', label: 'Models', end: true }, // `end`: only active on exactly "/"
  { to: '/runs', label: 'Runs' },
  { to: '/dashboard', label: 'Dashboard' },
  { to: '/arena', label: 'Arena' },
  { to: '/findings', label: 'Findings' },
];

// App shell: header with the site name and navigation, then the current page.
export default function Layout() {
  // On narrow screens the nav is collapsed behind a button. CSS hides the button on
  // wide screens, so this state only matters on phones.
  const [menuOpen, setMenuOpen] = useState(false);

  return (
    <>
      <header className="app-header">
        <div className="app-header__inner">
          <Link to="/" className="app-brand">
            LLM Benchmark Lab
          </Link>

          <button
            type="button"
            className="nav-toggle"
            aria-expanded={menuOpen}
            aria-controls="main-nav"
            onClick={() => setMenuOpen((open) => !open)}
          >
            <span className="nav-toggle__icon" aria-hidden="true" />
            Menu
          </button>

          <nav
            id="main-nav"
            aria-label="Main"
            className={menuOpen ? 'app-nav is-open' : 'app-nav'}
          >
            <ul className="app-nav__list">
              {LINKS.map((link) => (
                <li key={link.to}>
                  <NavLink
                    to={link.to}
                    end={link.end}
                    className="app-nav__link"
                    onClick={() => setMenuOpen(false)}
                  >
                    {link.label}
                  </NavLink>
                </li>
              ))}
            </ul>
          </nav>
        </div>
      </header>

      <main className="app-main">
        <Outlet />
      </main>
    </>
  );
}
