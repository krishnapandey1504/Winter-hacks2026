import { useCallback, useEffect, useMemo, useState } from 'react';
import { CheckCircle2, Download, RefreshCw, Search } from 'lucide-react';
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
import { downloadCsv, formatDateTime, formatNumber } from '../utils/format';
import { StatusBadge } from '../components/StatusBadge';
import { ErrorBanner } from '../components/ErrorBanner';
import { LoadingState } from '../components/LoadingState';
import { EmptyState } from '../components/EmptyState';

export default function InventoryPage() {
  const [inventory, setInventory] = useState([]);
  const [totals, setTotals] = useState(null);
  const [movements, setMovements] = useState([]);
  const [search, setSearch] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('');
  const [movementFilter, setMovementFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [invRes, movRes] = await Promise.all([
        api.getInventory(),
        api.getInventoryMovements({ limit: 80 }),
      ]);
      setInventory(invRes.items || []);
      setTotals(invRes.totals || null);
      setMovements(movRes.movements || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const categories = useMemo(
    () => Array.from(new Set(inventory.map((i) => i.category))).sort(),
    [inventory]
  );

  const filteredItems = useMemo(
    () =>
      inventory.filter((i) => {
        if (categoryFilter && i.category !== categoryFilter) return false;
        if (search.trim()) {
          const q = search.toLowerCase();
          return (
            i.item_name.toLowerCase().includes(q) ||
            i.item_type_code.toLowerCase().includes(q) ||
            i.category.toLowerCase().includes(q)
          );
        }
        return true;
      }),
    [inventory, categoryFilter, search]
  );

  const filteredMovements = useMemo(
    () =>
      movements.filter((m) => {
        if (movementFilter && m.movement_type !== movementFilter) return false;
        if (search.trim()) {
          const q = search.toLowerCase();
          return (
            m.item_name.toLowerCase().includes(q) ||
            m.reference_id.toLowerCase().includes(q) ||
            m.actor.toLowerCase().includes(q)
          );
        }
        return true;
      }),
    [movements, movementFilter, search]
  );

  const chartData = inventory.map((i) => ({
    name: i.item_name
      .replace('Heavy ', '')
      .replace('Insulated ', '')
      .replace('Merino ', '')
      .replace(' Layer ', ' '),
    Distributed: i.quantity_distributed,
    Reserved: i.quantity_reserved,
    Available: i.quantity_available,
    OpenDemand: i.open_demand_units,
  }));

  return (
    <div>
      <header className="page-header">
        <div>
          <div className="eyebrow eyebrow--accent">Stock Accounting</div>
          <h1 className="page-title">Central Depot Inventory Ledger</h1>
          <p className="page-subtitle">
            Reconciled balances across every item type. Every unit received physically reconciles
            against reserved, distributed, and available stock via SQL CHECK constraints.
          </p>
        </div>
        <div className="row-inline">
          <button type="button" className="btn btn--ghost" onClick={load} disabled={loading}>
            <RefreshCw size={14} />
            Refresh
          </button>
          <button
            type="button"
            className="btn btn--outline"
            disabled={inventory.length === 0}
            onClick={() => downloadCsv('blanketrun-inventory-ledger.csv', inventory)}
          >
            <Download size={14} />
            Export CSV
          </button>
        </div>
      </header>

      <ErrorBanner message={error} onRetry={load} />

      {loading && !totals ? (
        <LoadingState label="Reconciling depot inventory ledger…" />
      ) : totals ? (
        <>
          <section className="kpi-strip" style={{ gridTemplateColumns: 'repeat(5, minmax(0, 1fr))' }}>
            <div className="kpi-cell">
              <div className="kpi-cell__label">Total Received</div>
              <div className="kpi-cell__val">{formatNumber(totals.quantity_received)}</div>
              <div className="kpi-cell__sub">Physical depot intake</div>
            </div>
            <div className="kpi-cell">
              <div className="kpi-cell__label">Reserved</div>
              <div className="kpi-cell__val">{formatNumber(totals.quantity_reserved)}</div>
              <div className="kpi-cell__sub">Allocated / dispatched</div>
            </div>
            <div className="kpi-cell">
              <div className="kpi-cell__label">Distributed</div>
              <div className="kpi-cell__val">{formatNumber(totals.quantity_distributed)}</div>
              <div className="kpi-cell__sub">Closed with POD</div>
            </div>
            <div className="kpi-cell">
              <div className="kpi-cell__label">Available Stock</div>
              <div className="kpi-cell__val" style={{ color: 'var(--sage-deep)' }}>
                {formatNumber(totals.quantity_available)}
              </div>
              <div className="kpi-cell__sub">Uncommitted units</div>
            </div>
            <div className="kpi-cell">
              <div className="kpi-cell__label">Open Demand</div>
              <div className="kpi-cell__val kpi-cell__val--urgent">
                {formatNumber(totals.open_demand_units)}
              </div>
              <div className="kpi-cell__sub">
                {totals.all_balanced ? 'Ledger reconciled ✓' : 'Check balance'}
              </div>
            </div>
          </section>

          {/* Chart */}
          <section className="panel" style={{ marginBottom: 24 }}>
            <div className="panel-header">
              <div>
                <div className="eyebrow">Supply vs. Open Shelter Demand</div>
                <h2 className="panel-title" style={{ marginTop: 4 }}>
                  Stock State Comparison
                </h2>
              </div>
              {totals.all_balanced && (
                <span className="status-badge status-badge--sage">
                  <CheckCircle2 size={12} /> Invariant Balanced
                </span>
              )}
            </div>
            <div className="panel-body" style={{ height: 300 }}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData} margin={{ top: 10, right: 16, left: -10, bottom: 20 }}>
                  <CartesianGrid strokeDasharray="2 3" stroke="#d8d0c2" vertical={false} />
                  <Legend
                    verticalAlign="top"
                    align="right"
                    height={32}
                    wrapperStyle={{ fontSize: 11, fontFamily: 'IBM Plex Mono', paddingBottom: 8 }}
                  />
                  <XAxis
                    dataKey="name"
                    tick={{ fill: '#434b46', fontSize: 11, fontFamily: 'IBM Plex Mono' }}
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
                  <Bar dataKey="Available" fill="#87917b" isAnimationActive={false} />
                  <Bar dataKey="Reserved" fill="#d95b36" isAnimationActive={false} />
                  <Bar dataKey="Distributed" fill="#4c5643" isAnimationActive={false} />
                  <Bar dataKey="OpenDemand" name="Open Demand" fill="#202522" isAnimationActive={false} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </section>

          {/* Search & Filters */}
          <div className="toolbar">
            <div className="search-box">
              <Search size={14} />
              <input
                className="input"
                placeholder="Search item type, reference ID, actor…"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>
            <select
              className="select"
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              aria-label="Filter by category"
            >
              <option value="">All categories</option>
              {categories.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
            <select
              className="select"
              value={movementFilter}
              onChange={(e) => setMovementFilter(e.target.value)}
              aria-label="Filter stock movements"
            >
              <option value="">All movement types</option>
              <option value="intake">Intake</option>
              <option value="reserve">Reserve</option>
              <option value="deliver">Deliver</option>
              <option value="release">Release</option>
            </select>
          </div>

          {/* Primary Inventory Table */}
          <section className="panel" style={{ marginBottom: 24 }}>
            <div className="panel-header">
              <div>
                <div className="eyebrow">Ledger Summary</div>
                <h2 className="panel-title" style={{ marginTop: 4 }}>
                  Inventory Balances by Item Type
                </h2>
              </div>
              <span className="mono muted" style={{ fontSize: 11 }}>
                received = reserved + distributed + available
              </span>
            </div>
            <div className="table-wrap" style={{ borderTop: 'none', borderBottom: 'none' }}>
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Item Type</th>
                    <th>Category</th>
                    <th className="num">Received</th>
                    <th className="num">Reserved</th>
                    <th className="num">Distributed</th>
                    <th className="num">Available</th>
                    <th className="num">Open Demand</th>
                    <th>Check</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredItems.map((i) => {
                    const deficit = i.open_demand_units > i.quantity_available;
                    return (
                      <tr key={i.item_type_code}>
                        <td>
                          <div className="cell-primary">{i.item_name}</div>
                          <div className="cell-sub mono">
                            {i.item_type_code} · {i.unit}
                          </div>
                        </td>
                        <td>{i.category}</td>
                        <td className="num">{formatNumber(i.quantity_received)}</td>
                        <td className="num">{formatNumber(i.quantity_reserved)}</td>
                        <td className="num">{formatNumber(i.quantity_distributed)}</td>
                        <td className="num" style={{ fontWeight: 700, color: 'var(--sage-deep)' }}>
                          {formatNumber(i.quantity_available)}
                        </td>
                        <td
                          className="num"
                          style={{ fontWeight: deficit ? 700 : 400, color: deficit ? 'var(--terracotta-ink)' : 'inherit' }}
                        >
                          {formatNumber(i.open_demand_units)}
                        </td>
                        <td>
                          <span className="mono" style={{ fontSize: 11, color: i.ledger_balanced ? 'var(--sage-deep)' : 'var(--terracotta-ink)' }}>
                            {i.ledger_balanced ? 'BALANCED' : 'DRIFT'}
                          </span>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>

          {/* Movement Ledger */}
          <section className="panel">
            <div className="panel-header">
              <div>
                <div className="eyebrow">Append-Only Ledger</div>
                <h2 className="panel-title" style={{ marginTop: 4 }}>
                  Stock Movements ({filteredMovements.length})
                </h2>
              </div>
              <button
                type="button"
                className="btn btn--ghost btn--sm"
                disabled={filteredMovements.length === 0}
                onClick={() => downloadCsv('blanketrun-stock-movements.csv', filteredMovements)}
              >
                <Download size={12} />
                Export Movements
              </button>
            </div>
            {filteredMovements.length === 0 ? (
              <div className="panel-body">
                <EmptyState title="No movements match your filter" />
              </div>
            ) : (
              <div className="table-wrap" style={{ borderTop: 'none', borderBottom: 'none' }}>
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Timestamp</th>
                      <th>Type</th>
                      <th>Item</th>
                      <th className="num">Delta</th>
                      <th className="num">Avail After</th>
                      <th>Ref</th>
                      <th>Actor / Note</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredMovements.map((m) => (
                      <tr key={m.id}>
                        <td className="mono muted" style={{ fontSize: 11.5 }}>
                          {formatDateTime(m.created_at)}
                        </td>
                        <td>
                          <StatusBadge value={m.movement_type} />
                        </td>
                        <td>{m.item_name}</td>
                        <td
                          className="num"
                          style={{
                            color: m.quantity_delta >= 0 ? 'var(--sage-deep)' : 'var(--charcoal)',
                            fontWeight: 600,
                          }}
                        >
                          {m.quantity_delta >= 0 ? `+${m.quantity_delta}` : m.quantity_delta}
                        </td>
                        <td className="num">{formatNumber(m.balance_available_after)}</td>
                        <td className="mono" style={{ fontSize: 11.5 }}>
                          {m.reference_id}
                        </td>
                        <td>
                          <div style={{ fontSize: 12.5 }}>{m.note}</div>
                          <div className="cell-sub">By {m.actor}</div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      ) : null}
    </div>
  );
}
