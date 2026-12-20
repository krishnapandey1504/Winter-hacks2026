import { useCallback, useEffect, useMemo, useState } from 'react';
import { CheckCircle2, Play, RefreshCw, Search, ShieldCheck, Truck } from 'lucide-react';
import { api } from '../api/client';
import { formatDateTime, formatNumber, humanize } from '../utils/format';
import { DemoTag, StatusBadge } from '../components/StatusBadge';
import { ErrorBanner } from '../components/ErrorBanner';
import { LoadingState } from '../components/LoadingState';
import { EmptyState } from '../components/EmptyState';
import { ModalDrawer } from '../components/ModalDrawer';
import { useToast } from '../components/Toast';

export default function DistributionsPage() {
  const [distributions, setDistributions] = useState([]);
  const [runs, setRuns] = useState([]);
  const [auditEntries, setAuditEntries] = useState([]);
  const [previewPlan, setPreviewPlan] = useState(null);
  const [loading, setLoading] = useState(true);
  const [runningAlloc, setRunningAlloc] = useState(false);
  const [error, setError] = useState('');

  const [tab, setTab] = useState('distributions');
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [urgencyFilter, setUrgencyFilter] = useState('');

  const [dispatchTarget, setDispatchTarget] = useState(null);
  const [dispatchForm, setDispatchForm] = useState({ assigned_vehicle: '', driver_name: '' });

  const [podTarget, setPodTarget] = useState(null);
  const [podForm, setPodForm] = useState({
    pod_recipient_name: '',
    pod_reference_code: '',
    pod_notes: '',
  });
  const [submittingAction, setSubmittingAction] = useState(false);

  const { notify } = useToast();

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [distRes, runRes, auditRes] = await Promise.all([
        api.listDistributions(),
        api.listAllocationRuns(),
        api.getAudit({ limit: 80 }),
      ]);
      setDistributions(distRes.distributions || []);
      setRuns(runRes.runs || []);
      setAuditEntries(auditRes.entries || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
    if (window.location.hash === '#audit') setTab('audit');
  }, [load]);

  const filteredDistributions = useMemo(
    () =>
      distributions.filter((d) => {
        if (statusFilter && d.status !== statusFilter) return false;
        if (urgencyFilter && d.urgency !== urgencyFilter) return false;
        if (search.trim()) {
          const q = search.toLowerCase();
          return (
            d.code.toLowerCase().includes(q) ||
            d.shelter_name.toLowerCase().includes(q) ||
            d.request_code.toLowerCase().includes(q) ||
            d.item_name.toLowerCase().includes(q) ||
            (d.pod_reference_code || '').toLowerCase().includes(q)
          );
        }
        return true;
      }),
    [distributions, statusFilter, urgencyFilter, search]
  );

  const handlePreview = async () => {
    setError('');
    setRunningAlloc(true);
    try {
      const plan = await api.previewAllocation();
      setPreviewPlan(plan);
      notify(
        `Preview complete: ${plan.total_units_allocated} units can be reserved across ${plan.requests_allocated} request(s).`,
        'info'
      );
    } catch (err) {
      setError(err.message);
      notify(err.message, 'error');
    } finally {
      setRunningAlloc(false);
    }
  };

  const handleRunAllocation = async () => {
    setError('');
    setRunningAlloc(true);
    try {
      const res = await api.runAllocation('Coordinator');
      notify(res.message, res.requests_allocated > 0 ? 'success' : 'info');
      setPreviewPlan(null);
      await load();
    } catch (err) {
      setError(err.message);
      notify(err.message, 'error');
    } finally {
      setRunningAlloc(false);
    }
  };

  const handleDispatchSubmit = async (e) => {
    e.preventDefault();
    if (!dispatchTarget) return;
    setSubmittingAction(true);
    try {
      const res = await api.updateDistributionStatus(dispatchTarget.id, {
        status: 'dispatched',
        assigned_vehicle: dispatchForm.assigned_vehicle.trim(),
        driver_name: dispatchForm.driver_name.trim(),
      });
      notify(res.message, 'success');
      setDispatchTarget(null);
      setDispatchForm({ assigned_vehicle: '', driver_name: '' });
      await load();
    } catch (err) {
      notify(err.message, 'error');
    } finally {
      setSubmittingAction(false);
    }
  };

  const handlePodSubmit = async (e) => {
    e.preventDefault();
    if (!podTarget) return;
    setSubmittingAction(true);
    try {
      const res = await api.updateDistributionStatus(podTarget.id, {
        status: 'delivered',
        pod_recipient_name: podForm.pod_recipient_name.trim(),
        pod_reference_code: podForm.pod_reference_code.trim(),
        pod_notes: podForm.pod_notes.trim(),
      });
      notify(res.message, 'success');
      setPodTarget(null);
      setPodForm({ pod_recipient_name: '', pod_reference_code: '', pod_notes: '' });
      await load();
    } catch (err) {
      notify(err.message, 'error');
    } finally {
      setSubmittingAction(false);
    }
  };

  const handleCancelDistribution = async (dist) => {
    const reason = window.prompt(
      `Cancel distribution ${dist.code} and return ${dist.quantity} ${dist.unit} to available stock? Enter reason:`,
      'Reallocating stock to higher-urgency shelter'
    );
    if (reason === null) return;
    try {
      const res = await api.updateDistributionStatus(dist.id, {
        status: 'cancelled',
        reason: reason.trim() || 'Cancelled by coordinator',
      });
      notify(res.message, 'success');
      await load();
    } catch (err) {
      notify(err.message, 'error');
    }
  };

  return (
    <div>
      <header className="page-header">
        <div>
          <div className="eyebrow eyebrow--accent">Core Differentiator</div>
          <h1 className="page-title">Deterministic Allocation & Distribution</h1>
          <p className="page-subtitle">
            Preview exact urgency-ranked allocations without exceeding stock, reserve inventory
            atomically, dispatch vehicles, and close distributions with signed Proof of Delivery.
          </p>
        </div>
        <button type="button" className="btn btn--ghost" onClick={load} disabled={loading}>
          <RefreshCw size={14} />
          Refresh
        </button>
      </header>

      {/* Deterministic Engine Control Strip */}
      <section className="algo-banner" aria-label="Deterministic allocation controls">
        <div>
          <div className="eyebrow eyebrow--accent">Deterministic Priority Allocator v1</div>
          <div style={{ fontSize: 13.5, color: 'var(--ink-secondary)', marginTop: 4 }}>
            Ranks open shelter requests strictly with zero randomness, reserving available depot stock atomically.
          </div>
          <code className="algo-formula">
            ORDER BY urgency_rank ASC (critical=1, high=2, medium=3, low=4), created_at ASC, id ASC
          </code>
        </div>
        <div className="row-inline">
          <button
            type="button"
            className="btn btn--outline"
            onClick={handlePreview}
            disabled={runningAlloc}
          >
            Preview Allocation
          </button>
          <button
            type="button"
            className="btn btn--primary"
            onClick={handleRunAllocation}
            disabled={runningAlloc}
          >
            <Play size={14} />
            {runningAlloc ? 'Running…' : 'Run Deterministic Allocation'}
          </button>
        </div>
      </section>

      <ErrorBanner message={error} onRetry={load} />

      {/* Dry-run Preview Panel */}
      {previewPlan && (
        <section className="panel" style={{ marginBottom: 24, borderColor: 'var(--charcoal)' }}>
          <div className="panel-header" style={{ background: 'var(--linen)' }}>
            <div>
              <div className="eyebrow eyebrow--accent">Dry-Run Simulation (No Database Changes Yet)</div>
              <h2 className="panel-title" style={{ marginTop: 4 }}>
                {previewPlan.requests_allocated} request(s) eligible ·{' '}
                {formatNumber(previewPlan.total_units_allocated)} units to reserve ·{' '}
                {formatNumber(previewPlan.shortfall_units)} units shortfall
              </h2>
            </div>
            <div className="row-inline">
              <button type="button" className="btn btn--ghost btn--sm" onClick={() => setPreviewPlan(null)}>
                Dismiss
              </button>
              <button
                type="button"
                className="btn btn--primary btn--sm"
                disabled={runningAlloc || previewPlan.total_units_allocated === 0}
                onClick={handleRunAllocation}
              >
                Commit This Allocation
              </button>
            </div>
          </div>

          {previewPlan.decisions.length === 0 ? (
            <div className="panel-body">
              <EmptyState
                title="No open shelter requests to evaluate"
                description="Log a shelter request on the Shelters page to preview deterministic allocation."
              />
            </div>
          ) : (
            <div className="table-wrap" style={{ borderTop: 'none', borderBottom: 'none' }}>
              <table className="data-table">
                <thead>
                  <tr>
                    <th className="num">Rank</th>
                    <th>Request / Shelter</th>
                    <th>Urgency</th>
                    <th>Item</th>
                    <th className="num">Need</th>
                    <th className="num">Avail Before</th>
                    <th className="num">Allocate</th>
                    <th className="num">Shortfall</th>
                    <th>Outcome</th>
                  </tr>
                </thead>
                <tbody>
                  {previewPlan.decisions.map((d) => (
                    <tr key={d.request_id}>
                      <td className="num" style={{ fontWeight: 700 }}>#{d.rank}</td>
                      <td>
                        <div className="cell-primary">{d.shelter_name}</div>
                        <div className="cell-sub mono">{d.request_code}</div>
                      </td>
                      <td>
                        <StatusBadge value={d.urgency} />
                      </td>
                      <td>{d.item_name}</td>
                      <td className="num">{formatNumber(d.remaining_needed)}</td>
                      <td className="num">{formatNumber(d.available_before)}</td>
                      <td className="num" style={{ fontWeight: 700, color: 'var(--sage-deep)' }}>
                        {formatNumber(d.allocated_quantity)}
                      </td>
                      <td
                        className="num"
                        style={{ color: d.shortfall_quantity > 0 ? 'var(--terracotta-ink)' : 'inherit' }}
                      >
                        {formatNumber(d.shortfall_quantity)}
                      </td>
                      <td>
                        <StatusBadge
                          value={
                            d.outcome === 'full_allocation'
                              ? 'delivered'
                              : d.outcome === 'partial_allocation'
                              ? 'high'
                              : 'critical'
                          }
                          label={humanize(d.outcome)}
                        />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {/* Tabs */}
      <div className="tabs" role="tablist">
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'distributions'}
          className={`tab-btn ${tab === 'distributions' ? 'active' : ''}`}
          onClick={() => setTab('distributions')}
        >
          Distributions <span className="tab-count">{distributions.length}</span>
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'runs'}
          className={`tab-btn ${tab === 'runs' ? 'active' : ''}`}
          onClick={() => setTab('runs')}
        >
          Allocation Runs <span className="tab-count">{runs.length}</span>
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'audit'}
          className={`tab-btn ${tab === 'audit' ? 'active' : ''}`}
          onClick={() => setTab('audit')}
        >
          Audit History <span className="tab-count">{auditEntries.length}</span>
        </button>
      </div>

      {loading && distributions.length === 0 ? (
        <LoadingState label="Loading distribution ledger…" />
      ) : tab === 'distributions' ? (
        <>
          <div className="toolbar">
            <div className="search-box">
              <Search size={14} />
              <input
                className="input"
                placeholder="Search distribution code, shelter, POD ref…"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>
            <select
              className="select"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              aria-label="Filter by distribution status"
            >
              <option value="">All statuses</option>
              <option value="allocated">Allocated</option>
              <option value="dispatched">Dispatched</option>
              <option value="delivered">Delivered</option>
              <option value="cancelled">Cancelled</option>
            </select>
            <select
              className="select"
              value={urgencyFilter}
              onChange={(e) => setUrgencyFilter(e.target.value)}
              aria-label="Filter by urgency"
            >
              <option value="">All urgencies</option>
              <option value="critical">Critical</option>
              <option value="high">High</option>
              <option value="medium">Medium</option>
              <option value="low">Low</option>
            </select>
          </div>

          {filteredDistributions.length === 0 ? (
            <EmptyState
              title="No distributions match your filters"
              description="Run the deterministic allocation engine to match depot stock to open requests."
            />
          ) : (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Dist / Req</th>
                    <th>Shelter</th>
                    <th>Item</th>
                    <th className="num">Qty</th>
                    <th>Urgency</th>
                    <th>Status</th>
                    <th>Dispatch / POD</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredDistributions.map((d) => (
                    <tr key={d.id}>
                      <td>
                        <div className="mono cell-primary" style={{ fontSize: 12 }}>
                          {d.code}
                          <DemoTag isDemo={d.is_demo} />
                        </div>
                        <div className="cell-sub mono">
                          {d.request_code} {d.run_code ? `· ${d.run_code}` : ''}
                        </div>
                      </td>
                      <td>
                        <div className="cell-primary">{d.shelter_name}</div>
                        <div className="cell-sub">{d.shelter_locality}</div>
                      </td>
                      <td>{d.item_name}</td>
                      <td className="num" style={{ fontWeight: 600 }}>
                        {formatNumber(d.quantity)} {d.unit}
                      </td>
                      <td>
                        <StatusBadge value={d.urgency} />
                      </td>
                      <td>
                        <StatusBadge value={d.status} />
                      </td>
                      <td style={{ fontSize: 12 }}>
                        {d.status === 'delivered' ? (
                          <div>
                            <div className="mono" style={{ color: 'var(--sage-deep)', fontWeight: 600 }}>
                              {d.pod_reference_code}
                            </div>
                            <div className="cell-sub">Signed: {d.pod_recipient_name}</div>
                          </div>
                        ) : d.assigned_vehicle ? (
                          <div>
                            <div className="mono">{d.assigned_vehicle}</div>
                            <div className="cell-sub">{d.driver_name}</div>
                          </div>
                        ) : (
                          <span className="muted">Staged at depot</span>
                        )}
                      </td>
                      <td>
                        <div className="row-inline">
                          {d.status === 'allocated' && (
                            <>
                              <button
                                type="button"
                                className="btn btn--dark btn--sm"
                                onClick={() => {
                                  setDispatchTarget(d);
                                  setDispatchForm({ assigned_vehicle: 'KA-01-BR-14', driver_name: '' });
                                }}
                              >
                                <Truck size={12} />
                                Dispatch
                              </button>
                              <button
                                type="button"
                                className="btn btn--danger btn--sm"
                                onClick={() => handleCancelDistribution(d)}
                              >
                                Release
                              </button>
                            </>
                          )}
                          {d.status === 'dispatched' && (
                            <>
                              <button
                                type="button"
                                className="btn btn--primary btn--sm"
                                onClick={() => {
                                  setPodTarget(d);
                                  setPodForm({
                                    pod_recipient_name: '',
                                    pod_reference_code: `POD-2026-${d.id}`,
                                    pod_notes: '',
                                  });
                                }}
                              >
                                <ShieldCheck size={12} />
                                Record POD
                              </button>
                              <button
                                type="button"
                                className="btn btn--danger btn--sm"
                                onClick={() => handleCancelDistribution(d)}
                              >
                                Cancel
                              </button>
                            </>
                          )}
                          {d.status === 'delivered' && (
                            <span className="mono" style={{ fontSize: 11, color: 'var(--sage-deep)', display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                              <CheckCircle2 size={13} /> Verified
                            </span>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      ) : tab === 'runs' ? (
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Run Code</th>
                <th>Executed At</th>
                <th>Triggered By</th>
                <th className="num">Evaluated</th>
                <th className="num">Allocated Reqs</th>
                <th className="num">Units Reserved</th>
                <th className="num">Shortfall</th>
              </tr>
            </thead>
            <tbody>
              {runs.map((r) => (
                <tr key={r.id}>
                  <td className="mono cell-primary">{r.code}</td>
                  <td className="mono muted" style={{ fontSize: 12 }}>
                    {formatDateTime(r.created_at)}
                  </td>
                  <td>{r.triggered_by}</td>
                  <td className="num">{formatNumber(r.requests_evaluated)}</td>
                  <td className="num">{formatNumber(r.requests_allocated)}</td>
                  <td className="num" style={{ fontWeight: 700, color: 'var(--sage-deep)' }}>
                    {formatNumber(r.total_units_allocated)}
                  </td>
                  <td className="num" style={{ color: r.shortfall_units > 0 ? 'var(--terracotta-ink)' : 'inherit' }}>
                    {formatNumber(r.shortfall_units)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div id="audit" className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Timestamp</th>
                <th>Entity</th>
                <th>Ref</th>
                <th>Action</th>
                <th>Actor</th>
                <th>Details</th>
              </tr>
            </thead>
            <tbody>
              {auditEntries.map((ev) => (
                <tr key={ev.id}>
                  <td className="mono muted" style={{ fontSize: 11.5 }}>
                    {formatDateTime(ev.created_at)}
                  </td>
                  <td>{humanize(ev.entity_type)}</td>
                  <td className="mono" style={{ fontSize: 11.5 }}>
                    {ev.entity_id}
                  </td>
                  <td style={{ fontWeight: 600 }}>{humanize(ev.action)}</td>
                  <td>{ev.actor}</td>
                  <td className="mono muted" style={{ fontSize: 11, maxWidth: 340, wordBreak: 'break-word' }}>
                    {JSON.stringify(ev.details)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Dispatch Drawer */}
      <ModalDrawer
        open={Boolean(dispatchTarget)}
        title={dispatchTarget ? `Dispatch ${dispatchTarget.code}` : ''}
        subtitle={
          dispatchTarget
            ? `${dispatchTarget.quantity} ${dispatchTarget.unit} ${dispatchTarget.item_name} → ${dispatchTarget.shelter_name}`
            : ''
        }
        onClose={() => setDispatchTarget(null)}
        footer={
          <>
            <button type="button" className="btn btn--ghost" onClick={() => setDispatchTarget(null)}>
              Cancel
            </button>
            <button type="submit" form="dispatch-form" className="btn btn--dark" disabled={submittingAction}>
              {submittingAction ? 'Dispatching…' : 'Confirm Dispatch'}
            </button>
          </>
        }
      >
        <form id="dispatch-form" className="stack-md" onSubmit={handleDispatchSubmit}>
          <div className="field">
            <label htmlFor="disp_vehicle">Vehicle Identifier *</label>
            <input
              id="disp_vehicle"
              className="input mono"
              required
              value={dispatchForm.assigned_vehicle}
              onChange={(e) => setDispatchForm((p) => ({ ...p, assigned_vehicle: e.target.value }))}
              placeholder="KA-01-BR-14"
            />
          </div>
          <div className="field">
            <label htmlFor="disp_driver">Driver / Volunteer Name *</label>
            <input
              id="disp_driver"
              className="input"
              required
              value={dispatchForm.driver_name}
              onChange={(e) => setDispatchForm((p) => ({ ...p, driver_name: e.target.value }))}
              placeholder="e.g., Rohan Kulkarni"
            />
          </div>
          <p className="muted" style={{ fontSize: 12.5 }}>
            Inventory remains <span className="mono">reserved</span> during transit and only moves to{' '}
            <span className="mono">distributed</span> once Proof of Delivery is signed.
          </p>
        </form>
      </ModalDrawer>

      {/* Proof of Delivery Drawer */}
      <ModalDrawer
        open={Boolean(podTarget)}
        title={podTarget ? `Proof of Delivery — ${podTarget.code}` : ''}
        subtitle={
          podTarget
            ? `Transfers ${podTarget.quantity} ${podTarget.unit} from reserved → distributed atomically`
            : ''
        }
        onClose={() => setPodTarget(null)}
        footer={
          <>
            <button type="button" className="btn btn--ghost" onClick={() => setPodTarget(null)}>
              Cancel
            </button>
            <button type="submit" form="pod-form" className="btn btn--primary" disabled={submittingAction}>
              {submittingAction ? 'Recording…' : 'Verify & Close Delivery'}
            </button>
          </>
        }
      >
        <form id="pod-form" className="stack-md" onSubmit={handlePodSubmit}>
          <div className="info-banner" style={{ marginBottom: 4 }}>
            Destination: <strong>{podTarget?.shelter_name}</strong> ({podTarget?.shelter_locality}) ·{' '}
            {podTarget?.quantity} {podTarget?.unit} {podTarget?.item_name}
          </div>
          <div className="field">
            <label htmlFor="pod_name">Shelter Recipient Name *</label>
            <input
              id="pod_name"
              className="input"
              required
              value={podForm.pod_recipient_name}
              onChange={(e) => setPodForm((p) => ({ ...p, pod_recipient_name: e.target.value }))}
              placeholder="e.g., Suresh Rao (Warden)"
            />
          </div>
          <div className="field">
            <label htmlFor="pod_ref">Signed Intake Sheet / Reference Code *</label>
            <input
              id="pod_ref"
              className="input mono"
              required
              value={podForm.pod_reference_code}
              onChange={(e) => setPodForm((p) => ({ ...p, pod_reference_code: e.target.value }))}
              placeholder="POD-2026-042"
            />
          </div>
          <div className="field">
            <label htmlFor="pod_notes">Handover Notes (Optional)</label>
            <textarea
              id="pod_notes"
              className="textarea"
              value={podForm.pod_notes}
              onChange={(e) => setPodForm((p) => ({ ...p, pod_notes: e.target.value }))}
              placeholder="Count verified at intake desk; dry storage confirmed."
            />
          </div>
        </form>
      </ModalDrawer>
    </div>
  );
}
