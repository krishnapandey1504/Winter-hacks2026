import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, RefreshCw } from 'lucide-react';
import { api } from '../api/client';
import { formatDateTime, formatNumber } from '../utils/format';
import { ErrorBanner } from '../components/ErrorBanner';

const PROBLEMS = [
  {
    code: '01',
    title: 'Fragmented collection',
    body: 'Donations arrive across chat threads, spreadsheets, and phone calls without standardized item types, pickup windows, or a single intake ledger.',
  },
  {
    code: '02',
    title: 'Duplicate volunteer claims',
    body: 'Two drivers often leave for the same residential pickup while another urgent bundle sits untouched. BlanketRun enforces atomic single-claim locks.',
  },
  {
    code: '03',
    title: 'Blind depot inventory',
    body: 'Without separating received, reserved, and delivered counts, coordinators promise blankets that are already committed to another night shelter.',
  },
  {
    code: '04',
    title: 'Delayed distribution',
    body: 'Manual triage wastes critical hours before temperatures drop. Our deterministic allocator ranks urgent shelter demand first and caps against real stock.',
  },
];

const STEPS = [
  {
    num: '01',
    title: 'Register',
    desc: 'Donors log item type, quantity, locality, and pickup availability. Every submission instantly generates a tracked pickup task.',
  },
  {
    num: '02',
    title: 'Claim & Intake',
    desc: 'Volunteers claim available pickups with transactional lock protection. Marking delivered to depot atomically increments available stock.',
  },
  {
    num: '03',
    title: 'Allocate',
    desc: 'Coordinators preview and run the deterministic engine: critical shelter requests rank first, FIFO within tier, never exceeding stock.',
  },
  {
    num: '04',
    title: 'Deliver & Verify',
    desc: 'Dispatched runs require Proof of Delivery (recipient name & reference code), converting reserved stock to distributed with an immutable audit log.',
  },
];

export default function LandingPage() {
  const [stats, setStats] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await api.getStats();
      setStats(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const s = stats?.summary;

  return (
    <div>
      {/* Hero */}
      <section className="hero-section">
        <div className="public-container">
          <div className="hero-meta-strip">
            <span className="eyebrow eyebrow--accent">Winter Hacks 2026 · Official Challenge Entry</span>
            <span className="muted">·</span>
            <span className="eyebrow">Winter Relief Operations Network</span>
            <span className="muted">·</span>
            <span className="eyebrow">Deterministic Allocation Engine v1</span>
          </div>

          <div className="hero-grid">
            <div>
              <h1 className="hero-title">
                Warmth moves at the speed of <em>coordination.</em>
              </h1>
              <p className="hero-copy">
                BlanketRun replaces ad-hoc spreadsheets and duplicate phone trees with a single
                operational ledger linking donors, pickup volunteers, coordinators, and winter
                shelters — from registration through verified Proof of Delivery.
              </p>

              <div className="hero-ctas">
                <Link to="/donate" className="btn btn--primary btn--lg">
                  Donate Winter Items
                  <ArrowRight size={16} />
                </Link>
                <Link to="/volunteer" className="btn btn--dark btn--lg">
                  Claim a Pickup Task
                </Link>
                <Link to="/ops" className="btn btn--outline btn--lg">
                  Coordinator Desk
                </Link>
              </div>

              <div className="hero-facts">
                <div>
                  <div className="hero-fact__num">{s ? formatNumber(s.open_pickup_tasks) : '—'}</div>
                  <div className="hero-fact__label">Open Pickup Tasks</div>
                </div>
                <div>
                  <div className="hero-fact__num" style={{ color: 'var(--terracotta)' }}>
                    {s ? formatNumber(s.critical_requests) : '—'}
                  </div>
                  <div className="hero-fact__label">Critical Requests</div>
                </div>
                <div>
                  <div className="hero-fact__num">{s ? formatNumber(s.shelters_active) : '—'}</div>
                  <div className="hero-fact__label">Active Shelters</div>
                </div>
              </div>
            </div>

            <figure className="editorial-frame editorial-frame--wide" style={{ margin: 0 }}>
              <img
                src="/images/hero-relief-depot.jpg"
                alt="Organized stacks of folded wool blankets inside a winter relief distribution depot in morning light"
              />
              <figcaption className="editorial-caption">
                <span>FIG. 01 — CENTRAL RELIEF DEPOT STAGING</span>
                <span>ILLUSTRATIVE EDITORIAL PHOTO</span>
              </figcaption>
            </figure>
          </div>
        </div>
      </section>

      {/* Live Backend Impact Ledger */}
      <section className="impact-section" aria-label="Live application metrics">
        <div className="public-container">
          <div className="row-between" style={{ marginBottom: 18 }}>
            <div>
              <div className="eyebrow">Live Application Ledger</div>
              <h2 style={{ fontSize: 22, marginTop: 4 }}>Current operational totals from SQLite</h2>
            </div>
            <div className="row-inline">
              {stats?.data_origin?.has_demo_data && (
                <span className="status-badge status-badge--warning">
                  Includes {stats.data_origin.demo_donations} Demo Seed Donations
                </span>
              )}
              <button type="button" className="btn btn--ghost btn--sm" onClick={load} disabled={loading}>
                <RefreshCw size={13} />
                Refresh
              </button>
            </div>
          </div>

          <ErrorBanner message={error} onRetry={load} />

          <div className="ledger-grid">
            <div className="ledger-cell">
              <div className="eyebrow">Items Registered</div>
              <div className="ledger-cell__val">{s ? formatNumber(s.total_donated_items) : '—'}</div>
              <div className="ledger-cell__note">
                Across {s ? formatNumber(s.donation_count) : '—'} logged donations
              </div>
            </div>

            <div className="ledger-cell">
              <div className="eyebrow">Available at Depot</div>
              <div className="ledger-cell__val">{s ? formatNumber(s.inventory_available) : '—'}</div>
              <div className="ledger-cell__note">
                Unreserved, ready for allocation
              </div>
            </div>

            <div className="ledger-cell">
              <div className="eyebrow">Reserved in Transit</div>
              <div className="ledger-cell__val">{s ? formatNumber(s.inventory_reserved) : '—'}</div>
              <div className="ledger-cell__note">
                Locked to {s ? formatNumber(s.active_distributions) : '—'} active dispatches
              </div>
            </div>

            <div className="ledger-cell">
              <div className="eyebrow">Verified Distributed</div>
              <div className="ledger-cell__val">{s ? formatNumber(s.inventory_distributed) : '—'}</div>
              <div className="ledger-cell__note">
                {s ? formatNumber(s.completed_distributions) : '—'} runs closed with POD
              </div>
            </div>

            <div className="ledger-cell">
              <div className="eyebrow">Urgent Open Demand</div>
              <div className="ledger-cell__val ledger-cell__val--accent">
                {s ? formatNumber(s.urgent_requests) : '—'}
              </div>
              <div className="ledger-cell__note">
                {s ? formatNumber(s.unmet_units) : '—'} units still unallocated
              </div>
            </div>
          </div>

          <div className="mono muted" style={{ fontSize: 11, marginTop: 10 }}>
            Every metric above is queried live from GET /api/stats (no hardcoded analytics).
            {stats?.generated_at ? ` Last synced ${formatDateTime(stats.generated_at)}.` : ''}
            {stats?.data_origin?.has_demo_data
              ? ' Demonstration seed records are clearly tagged [DEMO] across all operations tables.'
              : ''}
          </div>
        </div>
      </section>

      {/* Problem Framing */}
      <section className="editorial-section">
        <div className="public-container">
          <div className="split-asymmetric">
            <div>
              <div className="eyebrow eyebrow--accent">The Bottleneck</div>
              <h2 style={{ fontSize: 32, marginTop: 10, marginBottom: 14 }}>
                Why winter relief stalls before reaching shelters.
              </h2>
              <p className="secondary" style={{ fontSize: 14.5, lineHeight: 1.65 }}>
                Most winter drives fail in logistics, not generosity. Without deterministic
                reservation rules and atomic volunteer task locking, warm supplies sit
                uncounted while high-occupancy night shelters run short.
              </p>
              <div style={{ marginTop: 22, paddingTop: 18, borderTop: 'var(--border)' }}>
                <div className="eyebrow">Core Engineering Guarantee</div>
                <div className="algo-formula" style={{ marginTop: 10 }}>
                  received = reserved + distributed + available
                </div>
                <p className="muted" style={{ fontSize: 12.5, marginTop: 8 }}>
                  Enforced directly by SQLite CHECK constraints inside BEGIN IMMEDIATE transactions.
                </p>
              </div>
            </div>

            <div className="problem-list">
              {PROBLEMS.map((p) => (
                <article key={p.code} className="problem-item">
                  <span className="mono" style={{ fontSize: 12, color: 'var(--terracotta)' }}>
                    {p.code}
                  </span>
                  <h3>{p.title}</h3>
                  <p>{p.body}</p>
                </article>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* How It Works */}
      <section className="editorial-section">
        <div className="public-container">
          <div className="row-between">
            <div>
              <div className="eyebrow">System Workflow</div>
              <h2 style={{ fontSize: 32, marginTop: 8 }}>How the relief network operates</h2>
            </div>
            <Link to="/distributions" className="btn btn--ghost">
              Inspect Allocation Engine
              <ArrowRight size={14} />
            </Link>
          </div>

          <div className="process-grid">
            {STEPS.map((step) => (
              <div key={step.num} className="process-step">
                <div className="process-step__num">{step.num}</div>
                <h3>{step.title}</h3>
                <p>{step.desc}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Editorial Photography Pair */}
      <section className="editorial-section">
        <div className="public-container">
          <div className="photo-pair">
            <figure className="editorial-frame" style={{ margin: 0 }}>
              <img
                src="/images/volunteer-handoff.jpg"
                alt="Volunteers loading tied bundles of folded wool blankets into a utility cargo van on a crisp winter morning"
              />
              <figcaption className="editorial-caption">
                <span>FIG. 02 — ATOMIC PICKUP & VOLUNTEER DISPATCH</span>
                <span>LOCALITY-INDEXED ROUTES</span>
              </figcaption>
            </figure>

            <div className="stack-md">
              <figure className="editorial-frame" style={{ margin: 0 }}>
                <img
                  src="/images/shelter-intake.jpg"
                  alt="Organized community winter shelter supply desk with folded blankets and coats beside frosted daylight"
                />
                <figcaption className="editorial-caption">
                  <span>FIG. 03 — SHELTER INTAKE & POD VERIFICATION</span>
                  <span>SIGNED LEDGER</span>
                </figcaption>
              </figure>
              <div style={{ paddingTop: 12, borderTop: 'var(--border)' }}>
                <div className="eyebrow">Architecture Note</div>
                <p className="secondary" style={{ fontSize: 13.5, marginTop: 6 }}>
                  Every backend action executes through Python 3.11 AWS Lambda handlers defined in{' '}
                  <span className="mono">template.yaml</span> with persistent SQLite storage.
                  Local execution requires no AWS cloud account or access keys.
                </p>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Final Action Band */}
      <section>
        <div className="public-container">
          <div className="cta-band">
            <div>
              <div className="eyebrow eyebrow--accent">End-to-End Traceable Relief</div>
              <h2 style={{ fontSize: 34, marginTop: 10 }}>
                Run the full donor-to-delivery workflow live.
              </h2>
              <p className="secondary" style={{ marginTop: 12, maxWidth: '56ch', fontSize: 15 }}>
                Register a blanket donation, claim it from the volunteer queue, verify depot intake,
                execute deterministic priority allocation, and close the loop with Proof of Delivery.
              </p>
            </div>
            <div className="row-inline" style={{ justifyContent: 'flex-start' }}>
              <Link to="/donate" className="btn btn--primary btn--lg">
                Register Donation
              </Link>
              <Link to="/volunteer" className="btn btn--outline btn--lg">
                Volunteer Desk
              </Link>
              <Link to="/ops" className="btn btn--dark btn--lg">
                Coordinator Console
              </Link>
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
