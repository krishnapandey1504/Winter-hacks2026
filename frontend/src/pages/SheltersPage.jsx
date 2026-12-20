import { useCallback, useEffect, useMemo, useState } from 'react';
import { Plus, RefreshCw, Search } from 'lucide-react';
import { api } from '../api/client';
import { formatDateTime, formatNumber } from '../utils/format';
import { DemoTag, StatusBadge } from '../components/StatusBadge';
import { ErrorBanner } from '../components/ErrorBanner';
import { LoadingState } from '../components/LoadingState';
import { EmptyState } from '../components/EmptyState';
import { ModalDrawer } from '../components/ModalDrawer';
import { useToast } from '../components/Toast';

export default function SheltersPage() {
  const [shelters, setShelters] = useState([]);
  const [requests, setRequests] = useState([]);
  const [itemTypes, setItemTypes] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [search, setSearch] = useState('');
  const [urgencyFilter, setUrgencyFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [shelterFilter, setShelterFilter] = useState('');

  const [showNewShelter, setShowNewShelter] = useState(false);
  const [showNewReq, setShowNewReq] = useState(false);
  const [saving, setSaving] = useState(false);

  const [shelterForm, setShelterForm] = useState({
    name: '',
    locality: '',
    address: '',
    contact_name: '',
    contact_phone: '',
    capacity: '100',
    current_occupancy: '70',
    status: 'active',
  });

  const [reqForm, setReqForm] = useState({
    shelter_id: '',
    item_type_code: 'wool_blanket',
    quantity_required: '',
    urgency: 'high',
    notes: '',
  });

  const { notify } = useToast();

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [sRes, rRes, itRes] = await Promise.all([
        api.listShelters(),
        api.listRequests(),
        api.getItemTypes(),
      ]);
      const slist = sRes.shelters || [];
      setShelters(slist);
      setRequests(rRes.requests || []);
      setItemTypes(itRes.items || []);
      setReqForm((prev) => ({
        ...prev,
        shelter_id: prev.shelter_id || (slist[0] ? String(slist[0].id) : ''),
      }));
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const filteredRequests = useMemo(
    () =>
      requests.filter((r) => {
        if (urgencyFilter && r.urgency !== urgencyFilter) return false;
        if (statusFilter && r.status !== statusFilter) return false;
        if (shelterFilter && String(r.shelter_id) !== String(shelterFilter)) return false;
        if (search.trim()) {
          const q = search.toLowerCase();
          return (
            r.code.toLowerCase().includes(q) ||
            r.shelter_name.toLowerCase().includes(q) ||
            r.locality.toLowerCase().includes(q) ||
            r.item_name.toLowerCase().includes(q)
          );
        }
        return true;
      }),
    [requests, urgencyFilter, statusFilter, shelterFilter, search]
  );

  const handleCreateShelter = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      const res = await api.createShelter({
        ...shelterForm,
        capacity: Number(shelterForm.capacity),
        current_occupancy: Number(shelterForm.current_occupancy || 0),
      });
      notify(res.message, 'success');
      setShowNewShelter(false);
      setShelterForm({
        name: '',
        locality: '',
        address: '',
        contact_name: '',
        contact_phone: '',
        capacity: '100',
        current_occupancy: '70',
        status: 'active',
      });
      await load();
    } catch (err) {
      notify(err.message, 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleCreateRequest = async (e) => {
    e.preventDefault();
    if (!reqForm.shelter_id || !reqForm.quantity_required) {
      notify('Select a shelter and enter required quantity.', 'error');
      return;
    }
    setSaving(true);
    try {
      const res = await api.createShelterRequest(reqForm.shelter_id, {
        item_type_code: reqForm.item_type_code,
        quantity_required: Number(reqForm.quantity_required),
        urgency: reqForm.urgency,
        notes: reqForm.notes,
      });
      notify(res.message, 'success');
      setShowNewReq(false);
      setReqForm((p) => ({ ...p, quantity_required: '', notes: '' }));
      await load();
    } catch (err) {
      notify(err.message, 'error');
    } finally {
      setSaving(false);
    }
  };

  const handleUrgencyChange = async (reqRow, newUrgency) => {
    try {
      const res = await api.updateRequest(reqRow.id, { urgency: newUrgency });
      notify(res.message, 'success');
      await load();
    } catch (err) {
      notify(err.message, 'error');
    }
  };

  const handleCancelRequest = async (reqRow) => {
    if (!window.confirm(`Cancel open request ${reqRow.code}?`)) return;
    try {
      const res = await api.updateRequest(reqRow.id, { status: 'cancelled' });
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
          <div className="eyebrow eyebrow--accent">Demand Registry</div>
          <h1 className="page-title">Shelters & Relief Requests</h1>
          <p className="page-subtitle">
            Track shelter capacity, contact details, item requirements, urgency tiers, and
            real-time fulfilment progress fed directly into the deterministic allocator.
          </p>
        </div>
        <div className="row-inline">
          <button type="button" className="btn btn--ghost" onClick={load} disabled={loading}>
            <RefreshCw size={14} />
            Refresh
          </button>
          <button type="button" className="btn btn--outline" onClick={() => setShowNewShelter(true)}>
            <Plus size={14} />
            Add Shelter
          </button>
          <button type="button" className="btn btn--primary" onClick={() => setShowNewReq(true)}>
            <Plus size={14} />
            Log Item Request
          </button>
        </div>
      </header>

      <ErrorBanner message={error} onRetry={load} />

      {loading && shelters.length === 0 ? (
        <LoadingState label="Loading shelter directory and demand queue…" />
      ) : (
        <>
          {/* Shelter Directory Grid */}
          <section className="shelter-grid" aria-label="Registered shelters">
            {shelters.map((s) => {
              const totalReq = Number(s.total_requested || 0);
              const delivPct = totalReq > 0 ? Math.round((Number(s.total_fulfilled) / totalReq) * 100) : 0;
              const allocPct = totalReq > 0 ? Math.round((Number(s.total_allocated) / totalReq) * 100) : 0;
              const occPct = s.capacity > 0 ? Math.round((s.current_occupancy / s.capacity) * 100) : 0;
              return (
                <article
                  key={s.id}
                  className={`shelter-card ${s.critical_open_count > 0 ? 'shelter-card--critical' : ''}`}
                >
                  <div className="row-between" style={{ alignItems: 'flex-start' }}>
                    <div>
                      <span className="mono muted" style={{ fontSize: 11 }}>
                        {s.code}
                        <DemoTag isDemo={s.is_demo} />
                      </span>
                      <h2 style={{ fontSize: 16.5, marginTop: 3 }}>{s.name}</h2>
                      <div className="muted" style={{ fontSize: 12.5 }}>
                        {s.locality} · {s.address}
                      </div>
                    </div>
                    <StatusBadge value={s.status} />
                  </div>

                  <div className="row-between" style={{ fontSize: 12, color: 'var(--ink-secondary)' }}>
                    <span>Contact: {s.contact_name}</span>
                    <span className="mono">{s.contact_phone}</span>
                  </div>

                  <div>
                    <div className="row-between" style={{ fontSize: 11.5, marginBottom: 4 }}>
                      <span className="eyebrow">Fulfilment</span>
                      <span className="mono">
                        {formatNumber(s.total_fulfilled)} delivered · {formatNumber(s.total_allocated)} reserved /{' '}
                        {formatNumber(totalReq)} req
                      </span>
                    </div>
                    <div className="meter" title={`${delivPct}% delivered, ${allocPct}% reserved`}>
                      <div className="meter__fill--delivered" style={{ width: `${delivPct}%` }} />
                      <div className="meter__fill--allocated" style={{ width: `${allocPct}%` }} />
                    </div>
                  </div>

                  <div className="row-between" style={{ paddingTop: 8, borderTop: 'var(--border)', fontSize: 12 }}>
                    <span className="mono muted">
                      Occupancy {s.current_occupancy}/{s.capacity} ({occPct}%)
                    </span>
                    <button
                      type="button"
                      className="btn btn--ghost btn--sm"
                      style={{ height: 26, fontSize: 11 }}
                      onClick={() => setShelterFilter((p) => (String(p) === String(s.id) ? '' : String(s.id)))}
                    >
                      {String(shelterFilter) === String(s.id) ? 'Clear Filter' : `${s.open_request_count} Open Req`}
                    </button>
                  </div>
                </article>
              );
            })}
          </section>

          {/* Full Demand Requests Table */}
          <section className="panel">
            <div className="panel-header">
              <div>
                <div className="eyebrow">Ranked Demand Queue</div>
                <h2 className="panel-title" style={{ marginTop: 4 }}>
                  Shelter Item Requests ({filteredRequests.length})
                </h2>
              </div>
              <span className="mono muted" style={{ fontSize: 11 }}>
                Sorted by status · urgency tier · FIFO
              </span>
            </div>

            <div className="panel-body" style={{ paddingBottom: 0 }}>
              <div className="toolbar">
                <div className="search-box">
                  <Search size={14} />
                  <input
                    className="input"
                    placeholder="Search request code, shelter, locality, item…"
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                  />
                </div>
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
                <select
                  className="select"
                  value={statusFilter}
                  onChange={(e) => setStatusFilter(e.target.value)}
                  aria-label="Filter by status"
                >
                  <option value="">All statuses</option>
                  <option value="pending">Pending</option>
                  <option value="partially_allocated">Partially Allocated</option>
                  <option value="allocated">Allocated</option>
                  <option value="fulfilled">Fulfilled</option>
                  <option value="cancelled">Cancelled</option>
                </select>
                <select
                  className="select"
                  value={shelterFilter}
                  onChange={(e) => setShelterFilter(e.target.value)}
                  aria-label="Filter by shelter"
                >
                  <option value="">All shelters</option>
                  {shelters.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {filteredRequests.length === 0 ? (
              <div className="panel-body">
                <EmptyState
                  title="No shelter requests match your filters"
                  description="Clear your filters or log a new item request for a shelter."
                />
              </div>
            ) : (
              <div className="table-wrap" style={{ borderTop: 'var(--border)', borderBottom: 'none' }}>
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Req Code</th>
                      <th>Shelter</th>
                      <th>Item</th>
                      <th className="num">Required</th>
                      <th className="num">Allocated</th>
                      <th className="num">Fulfilled</th>
                      <th className="num">Remaining</th>
                      <th>Urgency</th>
                      <th>Status</th>
                      <th>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredRequests.map((r) => (
                      <tr key={r.id}>
                        <td>
                          <div className="mono cell-primary" style={{ fontSize: 12 }}>
                            {r.code}
                            <DemoTag isDemo={r.is_demo} />
                          </div>
                          <div className="cell-sub mono">{formatDateTime(r.created_at)}</div>
                        </td>
                        <td>
                          <div className="cell-primary">{r.shelter_name}</div>
                          <div className="cell-sub">{r.locality}</div>
                        </td>
                        <td>
                          <div>{r.item_name}</div>
                          {r.notes && <div className="cell-sub">{r.notes}</div>}
                        </td>
                        <td className="num">{formatNumber(r.quantity_required)}</td>
                        <td className="num">{formatNumber(r.quantity_allocated)}</td>
                        <td className="num">{formatNumber(r.quantity_fulfilled)}</td>
                        <td className="num" style={{ fontWeight: r.remaining_needed > 0 ? 700 : 400 }}>
                          {formatNumber(Math.max(0, r.remaining_needed))}
                        </td>
                        <td>
                          {r.status === 'pending' || r.status === 'partially_allocated' ? (
                            <select
                              className="select"
                              style={{ height: 28, padding: '0 6px', fontSize: 11.5, minWidth: 96 }}
                              value={r.urgency}
                              onChange={(e) => handleUrgencyChange(r, e.target.value)}
                              aria-label={`Urgency for ${r.code}`}
                            >
                              <option value="critical">Critical</option>
                              <option value="high">High</option>
                              <option value="medium">Medium</option>
                              <option value="low">Low</option>
                            </select>
                          ) : (
                            <StatusBadge value={r.urgency} />
                          )}
                        </td>
                        <td>
                          <StatusBadge value={r.status} />
                        </td>
                        <td>
                          {r.status === 'pending' && r.quantity_allocated === 0 && r.quantity_fulfilled === 0 ? (
                            <button
                              type="button"
                              className="btn btn--danger btn--sm"
                              style={{ height: 28 }}
                              onClick={() => handleCancelRequest(r)}
                            >
                              Cancel
                            </button>
                          ) : (
                            <span className="mono muted" style={{ fontSize: 11 }}>
                              —
                            </span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}

      {/* Add Shelter Drawer */}
      <ModalDrawer
        open={showNewShelter}
        title="Register Shelter"
        subtitle="Adds a verified distribution destination to the network"
        onClose={() => setShowNewShelter(false)}
        footer={
          <>
            <button type="button" className="btn btn--ghost" onClick={() => setShowNewShelter(false)}>
              Cancel
            </button>
            <button type="submit" form="new-shelter-form" className="btn btn--primary" disabled={saving}>
              {saving ? 'Saving…' : 'Save Shelter'}
            </button>
          </>
        }
      >
        <form id="new-shelter-form" className="stack-md" onSubmit={handleCreateShelter}>
          <div className="field">
            <label htmlFor="shl_name">Shelter Name *</label>
            <input
              id="shl_name"
              className="input"
              required
              value={shelterForm.name}
              onChange={(e) => setShelterForm((p) => ({ ...p, name: e.target.value }))}
              placeholder="e.g., Hebbal Night Refuge"
            />
          </div>
          <div className="field">
            <label htmlFor="shl_locality">Locality *</label>
            <input
              id="shl_locality"
              className="input"
              required
              value={shelterForm.locality}
              onChange={(e) => setShelterForm((p) => ({ ...p, locality: e.target.value }))}
              placeholder="e.g., Hebbal"
            />
          </div>
          <div className="field">
            <label htmlFor="shl_address">Street Address *</label>
            <input
              id="shl_address"
              className="input"
              required
              value={shelterForm.address}
              onChange={(e) => setShelterForm((p) => ({ ...p, address: e.target.value }))}
              placeholder="12 Outer Ring Service Road"
            />
          </div>
          <div className="form-grid">
            <div className="field">
              <label htmlFor="shl_cname">Contact Person *</label>
              <input
                id="shl_cname"
                className="input"
                required
                value={shelterForm.contact_name}
                onChange={(e) => setShelterForm((p) => ({ ...p, contact_name: e.target.value }))}
              />
            </div>
            <div className="field">
              <label htmlFor="shl_cphone">Phone *</label>
              <input
                id="shl_cphone"
                className="input"
                required
                value={shelterForm.contact_phone}
                onChange={(e) => setShelterForm((p) => ({ ...p, contact_phone: e.target.value }))}
                placeholder="+91 80 4100 2200"
              />
            </div>
            <div className="field">
              <label htmlFor="shl_cap">Capacity *</label>
              <input
                id="shl_cap"
                type="number"
                min="5"
                className="input mono"
                required
                value={shelterForm.capacity}
                onChange={(e) => setShelterForm((p) => ({ ...p, capacity: e.target.value }))}
              />
            </div>
            <div className="field">
              <label htmlFor="shl_occ">Occupancy</label>
              <input
                id="shl_occ"
                type="number"
                min="0"
                className="input mono"
                value={shelterForm.current_occupancy}
                onChange={(e) => setShelterForm((p) => ({ ...p, current_occupancy: e.target.value }))}
              />
            </div>
          </div>
        </form>
      </ModalDrawer>

      {/* Log Request Drawer */}
      <ModalDrawer
        open={showNewReq}
        title="Log Shelter Item Request"
        subtitle="Queued immediately for deterministic priority allocation"
        onClose={() => setShowNewReq(false)}
        footer={
          <>
            <button type="button" className="btn btn--ghost" onClick={() => setShowNewReq(false)}>
              Cancel
            </button>
            <button type="submit" form="new-request-form" className="btn btn--primary" disabled={saving}>
              {saving ? 'Logging…' : 'Submit Request'}
            </button>
          </>
        }
      >
        <form id="new-request-form" className="stack-md" onSubmit={handleCreateRequest}>
          <div className="field">
            <label htmlFor="req_shelter">Shelter *</label>
            <select
              id="req_shelter"
              className="select"
              value={reqForm.shelter_id}
              onChange={(e) => setReqForm((p) => ({ ...p, shelter_id: e.target.value }))}
            >
              {shelters.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name} ({s.locality})
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="req_item">Item Type *</label>
            <select
              id="req_item"
              className="select"
              value={reqForm.item_type_code}
              onChange={(e) => setReqForm((p) => ({ ...p, item_type_code: e.target.value }))}
            >
              {itemTypes.map((it) => (
                <option key={it.code} value={it.code}>
                  {it.name} ({it.unit})
                </option>
              ))}
            </select>
          </div>
          <div className="form-grid">
            <div className="field">
              <label htmlFor="req_qty">Quantity Required *</label>
              <input
                id="req_qty"
                type="number"
                min="1"
                max="5000"
                className="input mono"
                required
                value={reqForm.quantity_required}
                onChange={(e) => setReqForm((p) => ({ ...p, quantity_required: e.target.value }))}
                placeholder="25"
              />
            </div>
            <div className="field">
              <label htmlFor="req_urgency">Urgency Tier *</label>
              <select
                id="req_urgency"
                className="select"
                value={reqForm.urgency}
                onChange={(e) => setReqForm((p) => ({ ...p, urgency: e.target.value }))}
              >
                <option value="critical">Critical (Rank 1)</option>
                <option value="high">High (Rank 2)</option>
                <option value="medium">Medium (Rank 3)</option>
                <option value="low">Low (Rank 4)</option>
              </select>
            </div>
          </div>
          <div className="field">
            <label htmlFor="req_notes">Operational Notes</label>
            <textarea
              id="req_notes"
              className="textarea"
              value={reqForm.notes}
              onChange={(e) => setReqForm((p) => ({ ...p, notes: e.target.value }))}
              placeholder="e.g., Needed before 22:00 cold wave advisory."
            />
          </div>
        </form>
      </ModalDrawer>
    </div>
  );
}
