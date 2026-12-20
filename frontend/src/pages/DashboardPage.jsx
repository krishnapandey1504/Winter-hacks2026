import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowRight, RefreshCw } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../api/client';
import { formatDateTime, formatNumber, formatRelativeTime, humanize } from '../utils/format';
import { DemoTag, StatusBadge } from '../components/StatusBadge';
import { ErrorBanner } from '../components/ErrorBanner';
import { LoadingState } from '../components/LoadingState';
import { EmptyState } from '../components/EmptyState';

export default function DashboardPage() {
  const [stats, setStats] = useState(null);
  const [distributions, setDistributions] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [statsRes, distRes] = await Promise.all([api.getStats(), api.listDistributions()]);
      setStats(statsRes);
      setDistributions(distRes.distributions || []);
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

  const shortLabel = (name) =>
    name
      .replace('Heavy ', '')
      .replace('Insulated ', '')
      .replace('Merino ', '')
      .replace(' Layer ', ' ');

  const chartData = (stats?.inventory_breakdown || []).map((row) => ({
    name: shortLabel(row.name),
    Available: row.quantity_available,
    Reserved: row.quantity_reserved,
    Distributed: row.quantity_distributed,
  }));

  return (
    <div>
      <header className="page-header">
        <div>
          <div className="eyebrow eyebrow--accent">Coordinator Command</div>
          <h1 className="page-title">Winter Relief Operations Dashboard</h1>
          <p className="page-subtitle">
            Real-time inventory visibility, urgent shelter demand, volunteer pickup status, and
            distribution ledger sourced directly from persistent SQLite records.
          </p>
        </div>
        <div className="row-inline">
          <button type="button" className="btn btn--ghost" onClick={load} disabled={loading}>
            <RefreshCw size={14} />
            Refresh
          </button>
          <Link to="/distributions" className="btn btn--primary">
            Run Allocation Engine
            <ArrowRight size={14} />
          </Link>
        </div>
      </header>

      {stats?.data_origin?.has_demo_data && (
        <div className="info-banner">
          <strong>Demonstration dataset active:</strong>{' '}
          {stats.data_origin.demo_donations} seed donation(s) are marked <span className="mono">[DEMO]</span> alongside{' '}
          {stats.data_origin.live_donations} live submission(s). All figures reconcile directly against SQLite.
        </div>
      )}

      <ErrorBanner message={error} onRetry={load} />

      {loading && !stats ? (
        <LoadingState label="Querying live operations dashboard…" />
      ) : s ? (
        <>
          {/* 6 KPI Hairline Strip */}
          <section className="kpi-strip" aria-label="Operational summary metrics">
            <div className="kpi-cell">
              <div className="kpi-cell__label">Total Donated Items</div>
              <div className="kpi-cell__val">{formatNumber(s.total_donated_items)}</div>
              <div className="kpi-cell__sub">{s.donation_count} donations logged</div>
            </div>
            <div className="kpi-cell">
              <div className="kpi-cell__label">Available Inventory</div>
              <div className="kpi-cell__val">{formatNumber(s.inventory_available)}</div>
              <div className="kpi-cell__sub">{formatNumber(s.inventory_reserved)} reserved</div>
            </div>
            <div className="kpi-cell">
              <div className="kpi-cell__label">Pending Requests</div>
              <div className="kpi-cell__val">{formatNumber(s.pending_shelter_requests)}</div>
              <div className="kpi-cell__sub">{formatNumber(s.unmet_units)} units unmet</div>
            </div>
            <div className="kpi-cell">
              <div className="kpi-cell__label">Urgent Open</div>
              <div className="kpi-cell__val kpi-cell__val--urgent">{formatNumber(s.urgent_requests)}</div>
              <div className="kpi-cell__sub">{s.critical_requests} critical tier</div>
            </div>
            <div className="kpi-cell">
              <div className="kpi-cell__label">Active Volunteers</div>
              <div className="kpi-cell__val">{formatNumber(s.active_volunteers)}</div>
              <div className="kpi-cell__sub">{s.open_pickup_tasks} open pickups</div>
            </div>
            <div className="kpi-cell">
              <div className="kpi-cell__label">Completed Deliveries</div>
              <div className="kpi-cell__val">{formatNumber(s.completed_distributions)}</div>
              <div className="kpi-cell__sub">{formatNumber(s.inventory_distributed)} units POD</div>
            </div>
          </section>

          {/* Chart + Urgent Requests Queue */}
          <section className="ops-grid-2">
            <div className="panel">
              <div className="panel-header">
                <div>
                  <div className="eyebrow">Depot Stock Composition</div>
                  <h2 className="panel-title" style={{ marginTop: 4 }}>
                    Inventory by Item Type
                  </h2>
                </div>
                <Link to="/inventory" className="btn btn--ghost btn--sm">
                  Full Ledger
                </Link>
              </div>
              <div className="panel-body" style={{ height: 320 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData} margin={{ top: 10, right: 12, left: -12, bottom: 28 }}>
                    <CartesianGrid strokeDasharray="2 3" stroke="#d8d0c2" vertical={false} />
                    <Legend
                      verticalAlign="top"
                      align="right"
                      height={32}
                      wrapperStyle={{ fontSize: 11, fontFamily: 'IBM Plex Mono', paddingBottom: 8 }}
                    />
                    <XAxis
                      dataKey="name"
                      tick={{ fill: '#434b46', fontSize: 10.5, fontFamily: 'IBM Plex Mono' }}
                      angle={-14}
                      textAnchor="end"
                      height={46}
                      interval={0}
                      axisLine={{ stroke: '#202522' }}
                      tickLine={false}
                    />
                    <YAxis
                      tick={{ fill: '#626964', fontSize: 11, fontFamily: 'IBM Plex Mono' }}
                      axisLine={false}
                      tickLine={false}
                    />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: '#faf7f1',
                        border: '1px solid #202522',
                        borderRadius: 0,
                        fontFamily: 'IBM Plex Mono',
                        fontSize: 12,
                      }}
                    />
                    <Bar dataKey="Distributed" stackId="stock" fill="#4c5643" isAnimationActive={false} />
                    <Bar dataKey="Reserved" stackId="stock" fill="#d95b36" isAnimationActive={false} />
                    <Bar dataKey="Available" stackId="stock" fill="#87917b" isAnimationActive={false} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="panel">
              <div className="panel-header">
                <div>
                  <div className="eyebrow eyebrow--accent">Priority Triage</div>
                  <h2 className="panel-title" style={{ marginTop: 4 }}>
                    Urgent Shelter Requests
                  </h2>
                </div>
                <Link to="/shelters" className="btn btn--ghost btn--sm">
                  View All
                </Link>
              </div>
              {stats.urgent_requests.length === 0 ? (
                <div className="panel-body">
                  <EmptyState
                    title="No urgent open requests"
                    description="All critical and high-priority shelter requests are currently allocated or fulfilled."
                  />
                </div>
              ) : (
                <div className="table-wrap" style={{ borderTop: 'none', borderBottom: 'none' }}>
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Shelter / Item</th>
                        <th>Tier</th>
                        <th className="num">Unmet</th>
                      </tr>
                    </thead>
                    <tbody>
                      {stats.urgent_requests.map((req) => (
                        <tr key={req.id}>
                          <td>
                            <div className="cell-primary">
                              {req.shelter_name}
                              <DemoTag isDemo={req.is_demo} />
                            </div>
                            <div className="cell-sub">
                              <span className="mono">{req.code}</span> · {req.item_name}
                            </div>
                          </td>
                          <td>
                            <StatusBadge value={req.urgency} />
                          </td>
                          <td className="num" style={{ fontWeight: 600 }}>
                            {formatNumber(req.remaining_needed)} {req.unit}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </section>

          {/* Distribution Table + Recent Activity */}
          <section className="ops-grid-2">
            <div className="panel">
              <div className="panel-header">
                <div>
                  <div className="eyebrow">Dispatch Ledger</div>
                  <h2 className="panel-title" style={{ marginTop: 4 }}>
                    Distribution Status Table
                  </h2>
                </div>
                <Link to="/distributions" className="btn btn--ghost btn--sm">
                  Manage Dispatch
                </Link>
              </div>
              {distributions.length === 0 ? (
                <div className="panel-body">
                  <EmptyState title="No distributions yet" description="Run the deterministic allocator to match depot stock to shelter demand." />
                </div>
              ) : (
                <div className="table-wrap" style={{ borderTop: 'none', borderBottom: 'none' }}>
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Ref</th>
                        <th>Shelter</th>
                        <th>Item</th>
                        <th className="num">Qty</th>
                        <th>Urgency</th>
                        <th>Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {distributions.slice(0, 10).map((d) => (
                        <tr key={d.id}>
                          <td className="mono" style={{ fontSize: 12 }}>
                            {d.code}
                            <DemoTag isDemo={d.is_demo} />
                          </td>
                          <td>
                            <div className="cell-primary">{d.shelter_name}</div>
                            <div className="cell-sub">{d.shelter_locality}</div>
                          </td>
                          <td>{d.item_name}</td>
                          <td className="num">{formatNumber(d.quantity)}</td>
                          <td>
                            <StatusBadge value={d.urgency} />
                          </td>
                          <td>
                            <StatusBadge value={d.status} />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            <div className="panel">
              <div className="panel-header">
                <div>
                  <div className="eyebrow">Immutable Audit Log</div>
                  <h2 className="panel-title" style={{ marginTop: 4 }}>
                    Recent Activity
                  </h2>
                </div>
                <Link to="/distributions#audit" className="btn btn--ghost btn--sm">
                  Full Log
                </Link>
              </div>
              <div className="panel-body">
                {stats.recent_activity.length === 0 ? (
                  <EmptyState title="No recent events" />
                ) : (
                  <div className="activity-list">
                    {stats.recent_activity.map((ev) => (
                      <div key={ev.id} className="activity-item">
                        <span className="mono muted" style={{ fontSize: 11 }} title={formatDateTime(ev.created_at)}>
                          {formatRelativeTime(ev.created_at)}
                        </span>
                        <div>
                          <div style={{ fontSize: 13 }}>
                            <strong className="mono" style={{ fontSize: 11.5 }}>{ev.entity_id}</strong>{' '}
                            <span>{humanize(ev.action)}</span>
                          </div>
                          <div className="cell-sub">
                            By {ev.actor} · {humanize(ev.entity_type)}
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          </section>
        </>
      ) : null}
    </div>
  );
}
