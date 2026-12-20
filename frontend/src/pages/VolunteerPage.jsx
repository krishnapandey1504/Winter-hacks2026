import { useCallback, useEffect, useMemo, useState } from 'react';
import { Lock, RefreshCw, Search, UserPlus } from 'lucide-react';
import { api } from '../api/client';
import { formatDateTime, formatNumber, humanize } from '../utils/format';
import { DemoTag, StatusBadge } from '../components/StatusBadge';
import { ErrorBanner } from '../components/ErrorBanner';
import { LoadingState } from '../components/LoadingState';
import { EmptyState } from '../components/EmptyState';
import { ModalDrawer } from '../components/ModalDrawer';
import { useToast } from '../components/Toast';

export default function VolunteerPage() {
  const [volunteers, setVolunteers] = useState([]);
  const [tasks, setTasks] = useState([]);
  const [activeVolId, setActiveVolId] = useState('');
  const [tab, setTab] = useState('available');
  const [search, setSearch] = useState('');
  const [localityFilter, setLocalityFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [busyTaskId, setBusyTaskId] = useState(null);
  const [error, setError] = useState('');
  const [selectedTask, setSelectedTask] = useState(null);
  const [taskHistory, setTaskHistory] = useState([]);
  const [showNewVol, setShowNewVol] = useState(false);
  const [volForm, setVolForm] = useState({ name: '', phone: '', email: '', locality: '', vehicle_type: 'Hatchback' });
  const [volSubmitting, setVolSubmitting] = useState(false);
  const { notify } = useToast();

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [volRes, taskRes] = await Promise.all([api.listVolunteers(), api.listTasks()]);
      const vlist = volRes.volunteers || [];
      setVolunteers(vlist);
      setTasks(taskRes.tasks || []);
      setActiveVolId((prev) => {
        if (prev && vlist.some((v) => String(v.id) === String(prev))) return prev;
        return vlist[0] ? String(vlist[0].id) : '';
      });
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const activeVolunteer = useMemo(
    () => volunteers.find((v) => String(v.id) === String(activeVolId)) || null,
    [volunteers, activeVolId]
  );

  const localities = useMemo(
    () => Array.from(new Set(tasks.map((t) => t.locality))).sort(),
    [tasks]
  );

  const availableTasks = useMemo(
    () =>
      tasks.filter((t) => {
        if (t.status !== 'available') return false;
        if (localityFilter && t.locality !== localityFilter) return false;
        if (search.trim()) {
          const q = search.toLowerCase();
          return (
            t.code.toLowerCase().includes(q) ||
            t.donor_name.toLowerCase().includes(q) ||
            t.locality.toLowerCase().includes(q) ||
            t.item_name.toLowerCase().includes(q)
          );
        }
        return true;
      }),
    [tasks, localityFilter, search]
  );

  const assignedTasks = useMemo(
    () =>
      tasks.filter((t) => {
        if (t.status === 'available') return false;
        if (activeVolId && String(t.assigned_volunteer_id) !== String(activeVolId)) return false;
        if (search.trim()) {
          const q = search.toLowerCase();
          return (
            t.code.toLowerCase().includes(q) ||
            t.donor_name.toLowerCase().includes(q) ||
            t.locality.toLowerCase().includes(q) ||
            t.item_name.toLowerCase().includes(q)
          );
        }
        return true;
      }),
    [tasks, activeVolId, search]
  );

  const allCompletedTasks = useMemo(
    () => tasks.filter((t) => t.status === 'delivered_to_depot'),
    [tasks]
  );

  const handleOpenDetail = async (task) => {
    setSelectedTask(task);
    setTaskHistory([]);
    try {
      const res = await api.getTask(task.id);
      setSelectedTask(res.task);
      setTaskHistory(res.history || []);
    } catch (err) {
      notify(err.message, 'error');
    }
  };

  const handleClaim = async (task) => {
    if (!activeVolunteer) {
      notify('Select or register a volunteer profile first.', 'error');
      return;
    }
    setBusyTaskId(task.id);
    setError('');
    try {
      const res = await api.claimTask(task.id, activeVolunteer.id, activeVolunteer.name);
      notify(res.message, 'success');
      await load();
      setTab('assigned');
      if (selectedTask?.id === task.id) setSelectedTask(res.task);
    } catch (err) {
      setError(err.message);
      notify(err.message, 'error');
      await load();
    } finally {
      setBusyTaskId(null);
    }
  };

  const handleStatusUpdate = async (task, nextStatus) => {
    setBusyTaskId(task.id);
    setError('');
    try {
      const res = await api.updateTaskStatus(
        task.id,
        { status: nextStatus, volunteer_id: task.assigned_volunteer_id },
        activeVolunteer?.name || task.volunteer_name || 'Volunteer'
      );
      notify(res.message, 'success');
      await load();
      if (selectedTask?.id === task.id) {
        const detail = await api.getTask(task.id);
        setSelectedTask(detail.task);
        setTaskHistory(detail.history || []);
      }
    } catch (err) {
      setError(err.message);
      notify(err.message, 'error');
    } finally {
      setBusyTaskId(null);
    }
  };

  const handleCreateVolunteer = async (e) => {
    e.preventDefault();
    if (!volForm.name.trim() || !volForm.phone.trim() || !volForm.locality.trim()) {
      notify('Name, phone number, and locality are required.', 'error');
      return;
    }
    setVolSubmitting(true);
    try {
      const res = await api.createVolunteer(volForm);
      notify(`Volunteer ${res.volunteer.name} (${res.volunteer.code}) registered.`, 'success');
      setShowNewVol(false);
      setVolForm({ name: '', phone: '', email: '', locality: '', vehicle_type: 'Hatchback' });
      await load();
      setActiveVolId(String(res.volunteer.id));
    } catch (err) {
      notify(err.message, 'error');
    } finally {
      setVolSubmitting(false);
    }
  };

  const listToRender =
    tab === 'available' ? availableTasks : tab === 'assigned' ? assignedTasks : allCompletedTasks;

  return (
    <div>
      <header className="page-header">
        <div>
          <div className="eyebrow eyebrow--accent">Field Operations</div>
          <h1 className="page-title">Volunteer Pickup Workspace</h1>
          <p className="page-subtitle">
            Claim open donation pickups with atomic duplicate-assignment protection. Confirming
            delivery to the depot automatically adds items into available inventory.
          </p>
        </div>
        <div className="row-inline">
          <button type="button" className="btn btn--ghost" onClick={load} disabled={loading}>
            <RefreshCw size={14} />
            Refresh
          </button>
          <button type="button" className="btn btn--outline" onClick={() => setShowNewVol(true)}>
            <UserPlus size={14} />
            Register Volunteer
          </button>
        </div>
      </header>

      {/* Active Volunteer Selector */}
      <div className="algo-banner">
        <div>
          <div className="eyebrow">Active Volunteer Profile</div>
          <div style={{ fontSize: 13.5, color: 'var(--ink-secondary)', marginTop: 4 }}>
            Claims execute with <span className="mono">BEGIN IMMEDIATE</span> + conditional{' '}
            <span className="mono">UPDATE ... WHERE status = &apos;available&apos;</span> to block duplicate pickups.
          </div>
        </div>
        <div className="row-inline">
          <label htmlFor="active_volunteer" className="eyebrow">
            Acting As
          </label>
          <select
            id="active_volunteer"
            className="select"
            style={{ width: 'auto', minWidth: 280, maxWidth: '100%' }}
            value={activeVolId}
            onChange={(e) => setActiveVolId(e.target.value)}
          >
            {volunteers.map((v) => (
              <option key={v.id} value={v.id}>
                {v.name} · {v.locality} ({v.vehicle_type})
              </option>
            ))}
          </select>
        </div>
      </div>

      <ErrorBanner message={error} onRetry={load} />

      {/* Tabs */}
      <div className="tabs" role="tablist">
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'available'}
          className={`tab-btn ${tab === 'available' ? 'active' : ''}`}
          onClick={() => setTab('available')}
        >
          Available Pickups <span className="tab-count">{availableTasks.length}</span>
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'assigned'}
          className={`tab-btn ${tab === 'assigned' ? 'active' : ''}`}
          onClick={() => setTab('assigned')}
        >
          Assigned to {activeVolunteer ? activeVolunteer.name.split(' ')[0] : 'Me'}{' '}
          <span className="tab-count">{assignedTasks.length}</span>
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'completed'}
          className={`tab-btn ${tab === 'completed' ? 'active' : ''}`}
          onClick={() => setTab('completed')}
        >
          Depot Intakes <span className="tab-count">{allCompletedTasks.length}</span>
        </button>
      </div>

      {/* Filters */}
      <div className="toolbar">
        <div className="search-box">
          <Search size={14} />
          <input
            className="input"
            placeholder="Search task ref, donor, locality, item…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        {tab === 'available' && (
          <select
            className="select"
            value={localityFilter}
            onChange={(e) => setLocalityFilter(e.target.value)}
            aria-label="Filter by locality"
          >
            <option value="">All localities</option>
            {localities.map((loc) => (
              <option key={loc} value={loc}>
                {loc}
              </option>
            ))}
          </select>
        )}
      </div>

      {loading && tasks.length === 0 ? (
        <LoadingState label="Loading pickup tasks…" />
      ) : listToRender.length === 0 ? (
        <EmptyState
          title={
            tab === 'available'
              ? 'No available pickup tasks match your filters'
              : tab === 'assigned'
              ? 'No tasks assigned to this volunteer yet'
              : 'No completed depot intakes'
          }
          description={
            tab === 'available'
              ? 'Register a new donation to generate a live pickup task immediately.'
              : 'Claim a task from the Available Pickups tab to begin your route.'
          }
        />
      ) : (
        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>
                <th>Task / Donation</th>
                <th>Donor & Locality</th>
                <th>Item & Qty</th>
                <th>Pickup Window</th>
                <th>Status</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {listToRender.map((t) => (
                <tr key={t.id} className="row-clickable" onClick={() => handleOpenDetail(t)}>
                  <td>
                    <div className="mono cell-primary" style={{ fontSize: 12.5 }}>
                      {t.code}
                      <DemoTag isDemo={t.is_demo} />
                    </div>
                    <div className="cell-sub mono">{t.donation_code}</div>
                  </td>
                  <td>
                    <div className="cell-primary">{t.donor_name}</div>
                    <div className="cell-sub">{t.locality}</div>
                  </td>
                  <td>
                    <div className="cell-primary">{t.item_name}</div>
                    <div className="cell-sub mono">
                      {formatNumber(t.quantity)} {t.unit}
                    </div>
                  </td>
                  <td style={{ fontSize: 12.5 }}>
                    <div>{t.pickup_window}</div>
                    {t.volunteer_name && (
                      <div className="cell-sub">Driver: {t.volunteer_name}</div>
                    )}
                  </td>
                  <td>
                    <StatusBadge value={t.status} />
                  </td>
                  <td onClick={(e) => e.stopPropagation()}>
                    <div className="row-inline">
                      {t.status === 'available' && (
                        <button
                          type="button"
                          className="btn btn--primary btn--sm"
                          disabled={busyTaskId === t.id}
                          onClick={() => handleClaim(t)}
                        >
                          <Lock size={12} />
                          {busyTaskId === t.id ? 'Claiming…' : 'Claim Task'}
                        </button>
                      )}
                      {t.status === 'claimed' && (
                        <>
                          <button
                            type="button"
                            className="btn btn--dark btn--sm"
                            disabled={busyTaskId === t.id}
                            onClick={() => handleStatusUpdate(t, 'picked_up')}
                          >
                            Mark Picked Up
                          </button>
                          <button
                            type="button"
                            className="btn btn--ghost btn--sm"
                            disabled={busyTaskId === t.id}
                            onClick={() => handleStatusUpdate(t, 'cancelled')}
                          >
                            Release
                          </button>
                        </>
                      )}
                      {t.status === 'picked_up' && (
                        <button
                          type="button"
                          className="btn btn--primary btn--sm"
                          disabled={busyTaskId === t.id}
                          onClick={() => handleStatusUpdate(t, 'delivered_to_depot')}
                        >
                          Deliver to Depot
                        </button>
                      )}
                      <button
                        type="button"
                        className="btn btn--ghost btn--sm"
                        onClick={() => handleOpenDetail(t)}
                      >
                        Details
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {/* Task Detail Drawer */}
      <ModalDrawer
        open={Boolean(selectedTask)}
        title={selectedTask ? `Pickup Task ${selectedTask.code}` : ''}
        subtitle={selectedTask ? `Linked donation ${selectedTask.donation_code} · Lock v${selectedTask.version}` : ''}
        onClose={() => setSelectedTask(null)}
        footer={
          selectedTask && (
            <>
              {selectedTask.status === 'available' && (
                <button
                  type="button"
                  className="btn btn--primary"
                  disabled={busyTaskId === selectedTask.id}
                  onClick={() => handleClaim(selectedTask)}
                >
                  <Lock size={14} />
                  Claim Atomically
                </button>
              )}
              {selectedTask.status === 'claimed' && (
                <button
                  type="button"
                  className="btn btn--dark"
                  disabled={busyTaskId === selectedTask.id}
                  onClick={() => handleStatusUpdate(selectedTask, 'picked_up')}
                >
                  Confirm Picked Up
                </button>
              )}
              {selectedTask.status === 'picked_up' && (
                <button
                  type="button"
                  className="btn btn--primary"
                  disabled={busyTaskId === selectedTask.id}
                  onClick={() => handleStatusUpdate(selectedTask, 'delivered_to_depot')}
                >
                  Confirm Depot Intake
                </button>
              )}
              <button type="button" className="btn btn--ghost" onClick={() => setSelectedTask(null)}>
                Close
              </button>
            </>
          )
        }
      >
        {selectedTask && (
          <div>
            <div style={{ marginBottom: 14 }}>
              <StatusBadge value={selectedTask.status} />
              <DemoTag isDemo={selectedTask.is_demo} />
            </div>

            <dl className="kv-grid">
              <dt>Donor</dt>
              <dd>
                <strong>{selectedTask.donor_name}</strong>
              </dd>
              <dt>Contact</dt>
              <dd className="mono">{selectedTask.donor_contact}</dd>
              <dt>Locality</dt>
              <dd>{selectedTask.locality}</dd>
              <dt>Pickup Window</dt>
              <dd>{selectedTask.pickup_window}</dd>
              <dt>Items</dt>
              <dd>
                {formatNumber(selectedTask.quantity)} {selectedTask.unit} — {selectedTask.item_name}
              </dd>
              <dt>Assigned To</dt>
              <dd>{selectedTask.volunteer_name || 'Unassigned (open pool)'}</dd>
              <dt>Claimed At</dt>
              <dd className="mono">{formatDateTime(selectedTask.claimed_at)}</dd>
              <dt>Picked Up At</dt>
              <dd className="mono">{formatDateTime(selectedTask.picked_up_at)}</dd>
              <dt>Depot Intake</dt>
              <dd className="mono">{formatDateTime(selectedTask.delivered_at)}</dd>
              <dt>Notes</dt>
              <dd>{selectedTask.notes || '—'}</dd>
            </dl>

            <div style={{ marginTop: 20 }}>
              <div className="eyebrow" style={{ marginBottom: 10 }}>
                Task Audit History
              </div>
              {taskHistory.length === 0 ? (
                <div className="muted" style={{ fontSize: 12.5 }}>
                  Task created in open pool; awaiting first claim or transition.
                </div>
              ) : (
                <div className="activity-list">
                  {taskHistory.map((h) => (
                    <div key={h.id} className="activity-item" style={{ gridTemplateColumns: '100px minmax(0,1fr)' }}>
                      <span className="mono muted" style={{ fontSize: 11 }}>
                        {formatDateTime(h.created_at)}
                      </span>
                      <div style={{ fontSize: 12.5 }}>
                        <strong>{humanize(h.action)}</strong>
                        <div className="muted">Actor: {h.actor}</div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}
      </ModalDrawer>

      {/* Register New Volunteer Drawer */}
      <ModalDrawer
        open={showNewVol}
        title="Register Volunteer"
        subtitle="Creates a persistent volunteer profile in SQLite"
        onClose={() => setShowNewVol(false)}
        footer={
          <>
            <button type="button" className="btn btn--ghost" onClick={() => setShowNewVol(false)}>
              Cancel
            </button>
            <button type="submit" form="new-volunteer-form" className="btn btn--primary" disabled={volSubmitting}>
              {volSubmitting ? 'Saving…' : 'Save Volunteer'}
            </button>
          </>
        }
      >
        <form id="new-volunteer-form" className="stack-md" onSubmit={handleCreateVolunteer}>
          <div className="field">
            <label htmlFor="vol_name">Full Name *</label>
            <input
              id="vol_name"
              className="input"
              required
              value={volForm.name}
              onChange={(e) => setVolForm((p) => ({ ...p, name: e.target.value }))}
              placeholder="e.g., Arjun Mehta"
            />
          </div>
          <div className="field">
            <label htmlFor="vol_phone">Phone Number *</label>
            <input
              id="vol_phone"
              className="input"
              required
              value={volForm.phone}
              onChange={(e) => setVolForm((p) => ({ ...p, phone: e.target.value }))}
              placeholder="+91 98450 77889"
            />
          </div>
          <div className="field">
            <label htmlFor="vol_email">Email (Optional)</label>
            <input
              id="vol_email"
              type="email"
              className="input"
              value={volForm.email}
              onChange={(e) => setVolForm((p) => ({ ...p, email: e.target.value }))}
              placeholder="arjun@example.org"
            />
          </div>
          <div className="field">
            <label htmlFor="vol_locality">Base Locality *</label>
            <input
              id="vol_locality"
              className="input"
              required
              value={volForm.locality}
              onChange={(e) => setVolForm((p) => ({ ...p, locality: e.target.value }))}
              placeholder="e.g., Koramangala"
            />
          </div>
          <div className="field">
            <label htmlFor="vol_vehicle">Transport Mode</label>
            <select
              id="vol_vehicle"
              className="select"
              value={volForm.vehicle_type}
              onChange={(e) => setVolForm((p) => ({ ...p, vehicle_type: e.target.value }))}
            >
              <option>Hatchback</option>
              <option>Cargo Van</option>
              <option>SUV</option>
              <option>Scooter</option>
              <option>Bicycle Cargo</option>
              <option>On Foot</option>
            </select>
          </div>
        </form>
      </ModalDrawer>
    </div>
  );
}
