import { useEffect, useState } from 'react';
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom';
import {
  ArrowLeftRight,
  Building2,
  HeartHandshake,
  LayoutGrid,
  Menu,
  PackageCheck,
  RotateCcw,
  Truck,
  X,
} from 'lucide-react';
import { api } from '../api/client';
import { useToast } from './Toast';

function BrandMark({ compact = false }) {
  return (
    <Link to="/" className="brand-mark">
      <span className="brand-mark__word">
        BLANKETRUN<span className="brand-mark__dot" aria-hidden="true" />
      </span>
      {!compact && <span className="brand-mark__tag">WRO Network</span>}
    </Link>
  );
}

export function PublicLayout() {
  const [health, setHealth] = useState(null);

  useEffect(() => {
    let active = true;
    api
      .getHealth()
      .then((res) => {
        if (active) setHealth(res);
      })
      .catch(() => {
        if (active) setHealth(null);
      });
    return () => {
      active = false;
    };
  }, []);

  const runtimeLabel = health
    ? health.runtime === 'sam-local'
      ? 'SAM CLI Local Emulation'
      : 'Local Lambda Proxy Adapter'
    : 'Local API Disconnected';

  return (
    <div>
      <header className="public-header">
        <div className="public-header__inner">
          <BrandMark />
          <nav className="public-nav" aria-label="Primary">
            <NavLink to="/" end className="public-nav__link">
              Overview
            </NavLink>
            <NavLink to="/donate" className="public-nav__link">
              Donate Items
            </NavLink>
            <NavLink to="/volunteer" className="public-nav__link">
              Volunteer
            </NavLink>
            <NavLink to="/ops" className="public-nav__link">
              Coordinator Desk
            </NavLink>
          </nav>
          <div className="public-header__actions">
            <Link to="/donate" className="btn btn--primary btn--sm">
              Register Donation
            </Link>
            <Link to="/ops" className="btn btn--outline btn--sm">
              Open Ops Console
            </Link>
          </div>
        </div>
      </header>

      <main>
        <Outlet />
      </main>

      <footer className="site-footer">
        <div className="public-container">
          <div className="footer-grid">
            <div className="stack-sm">
              <BrandMark />
              <p className="secondary" style={{ fontSize: 13.5, maxWidth: '46ch', margin: '8px 0 0' }}>
                Deterministic winter relief coordination connecting donors, pickup volunteers,
                coordinators, and shelters. Built for Winter Hacks 2026 Blanket Run challenge.
              </p>
              <div style={{ marginTop: 10 }}>
                <span className="runtime-pill">
                  <span
                    className="runtime-pill__dot"
                    style={{ background: health ? 'var(--sage-deep)' : 'var(--terracotta)' }}
                  />
                  {runtimeLabel} · Not AWS-deployed
                </span>
              </div>
            </div>

            <div>
              <div className="eyebrow" style={{ marginBottom: 12 }}>
                Public Actions
              </div>
              <div className="footer-links">
                <Link to="/">Network Overview</Link>
                <Link to="/donate">Register a Donation</Link>
                <Link to="/volunteer">Volunteer Pickup Workspace</Link>
              </div>
            </div>

            <div>
              <div className="eyebrow" style={{ marginBottom: 12 }}>
                Operations Console
              </div>
              <div className="footer-links">
                <Link to="/ops">Coordinator Dashboard</Link>
                <Link to="/shelters">Shelters & Demand Queue</Link>
                <Link to="/inventory">Inventory Ledger</Link>
                <Link to="/distributions">Deterministic Allocation & POD</Link>
              </div>
            </div>
          </div>

          <div className="footer-bottom">
            <span>DATA DISCLOSURE: Baseline figures include clearly marked demonstration seed records.</span>
            <span>RUNTIME: Python 3.11 Lambda Handlers + SQLite Local Persistence · Winter Hacks 2026</span>
          </div>
        </div>
      </footer>
    </div>
  );
}

const OPS_NAV = [
  { to: '/ops', label: 'Coordinator Desk', icon: LayoutGrid, end: true },
  { to: '/donate', label: 'Register Donation', icon: HeartHandshake },
  { to: '/volunteer', label: 'Volunteer Workspace', icon: Truck },
  { to: '/shelters', label: 'Shelters & Requests', icon: Building2 },
  { to: '/inventory', label: 'Inventory Ledger', icon: PackageCheck },
  { to: '/distributions', label: 'Distributions & POD', icon: ArrowLeftRight },
];

export function OpsLayout() {
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [health, setHealth] = useState(null);
  const [resetting, setResetting] = useState(false);
  const location = useLocation();
  const { notify } = useToast();

  useEffect(() => {
    setDrawerOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    let active = true;
    api
      .getHealth()
      .then((res) => {
        if (active) setHealth(res);
      })
      .catch(() => {
        if (active) setHealth(null);
      });
    return () => {
      active = false;
    };
  }, [location.pathname]);

  const handleResetDemo = async () => {
    if (!window.confirm('Reset the local SQLite database back to the baseline demonstration dataset? This removes custom entries added during testing.')) {
      return;
    }
    setResetting(true);
    try {
      await api.resetDemo();
      notify('Demonstration dataset restored cleanly.', 'success');
      window.location.reload();
    } catch (err) {
      notify(err.message, 'error');
    } finally {
      setResetting(false);
    }
  };

  const currentNav = OPS_NAV.find((n) => (n.end ? location.pathname === n.to : location.pathname.startsWith(n.to)));

  return (
    <div className="ops-shell">
      {drawerOpen && <div className="sidebar-scrim" onClick={() => setDrawerOpen(false)} aria-hidden="true" />}

      <aside className={`ops-sidebar ${drawerOpen ? 'open' : ''}`} aria-label="Operations navigation">
        <div className="ops-sidebar__brand row-between">
          <BrandMark compact />
          <button
            type="button"
            className="mobile-menu-btn"
            onClick={() => setDrawerOpen(false)}
            aria-label="Close navigation"
          >
            <X size={16} />
          </button>
        </div>

        <nav className="ops-nav">
          <div className="ops-nav__section">Operations</div>
          {OPS_NAV.map(({ to, label, icon: Icon, end }) => (
            <NavLink key={to} to={to} end={end} className="ops-nav__link">
              <Icon size={16} strokeWidth={1.75} />
              <span>{label}</span>
            </NavLink>
          ))}

          <div className="ops-nav__section" style={{ marginTop: 18 }}>
            Public Site
          </div>
          <NavLink to="/" end className="ops-nav__link">
            <span className="mono" style={{ fontSize: 12 }}>↗</span>
            <span>Landing Overview</span>
          </NavLink>
        </nav>

        <div className="ops-sidebar__footer">
          <div>
            <div style={{ color: 'var(--charcoal)', fontWeight: 600 }}>Local Execution</div>
            <div>
              {health?.runtime === 'sam-local'
                ? 'SAM CLI local containers'
                : 'Lambda proxy adapter (no AWS cloud)'}
            </div>
          </div>
          <button
            type="button"
            className="btn btn--ghost btn--sm btn--block"
            onClick={handleResetDemo}
            disabled={resetting}
          >
            <RotateCcw size={13} />
            {resetting ? 'Resetting…' : 'Reset Demo Dataset'}
          </button>
        </div>
      </aside>

      <div className="ops-main">
        <header className="ops-topbar">
          <div className="ops-topbar__left">
            <button
              type="button"
              className="mobile-menu-btn"
              onClick={() => setDrawerOpen(true)}
              aria-label="Open navigation"
            >
              <Menu size={18} />
            </button>
            <span className="eyebrow">Operations Network</span>
            <span className="muted">/</span>
            <span style={{ fontWeight: 600, fontSize: 13.5 }}>{currentNav?.label || 'Console'}</span>
          </div>

          <div className="row-inline">
            <span className="runtime-pill" title="Backend executes locally against SQLite. Not deployed to AWS cloud.">
              <span
                className="runtime-pill__dot"
                style={{ background: health ? 'var(--sage-deep)' : 'var(--terracotta)' }}
              />
              {health
                ? `${health.runtime === 'sam-local' ? 'SAM Local' : 'Local Lambda'} · SQLite Persistent`
                : 'API Offline'}
            </span>
          </div>
        </header>

        <main className="ops-content">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
