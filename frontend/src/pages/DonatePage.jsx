import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { CheckCircle2, Printer, RotateCw } from 'lucide-react';
import { api } from '../api/client';
import { formatDateTime, formatNumber } from '../utils/format';
import { DemoTag, StatusBadge } from '../components/StatusBadge';
import { ErrorBanner } from '../components/ErrorBanner';
import { useToast } from '../components/Toast';

const INITIAL_FORM = {
  donor_name: '',
  contact: '',
  locality: '',
  item_type_code: 'wool_blanket',
  quantity: '',
  pickup_window: '',
  notes: '',
};

const QUICK_WINDOWS = [
  'Today 18:00–21:00',
  'Tomorrow 09:00–12:00',
  'Tomorrow 14:00–18:00',
  'Weekend 10:00–16:00',
];

export default function DonatePage() {
  const [itemTypes, setItemTypes] = useState([]);
  const [recentDonations, setRecentDonations] = useState([]);
  const [form, setForm] = useState(INITIAL_FORM);
  const [fieldErrors, setFieldErrors] = useState({});
  const [submitting, setSubmitting] = useState(false);
  const [apiError, setApiError] = useState('');
  const [confirmation, setConfirmation] = useState(null);
  const { notify } = useToast();

  const loadData = useCallback(async () => {
    try {
      const [itemsRes, donRes] = await Promise.all([api.getItemTypes(), api.listDonations()]);
      setItemTypes(itemsRes.items || []);
      setRecentDonations(donRes.donations || []);
    } catch (err) {
      setApiError(err.message);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const validate = () => {
    const errs = {};
    if (!form.donor_name.trim()) errs.donor_name = 'Enter donor or organization name.';
    if (!form.contact.trim()) {
      errs.contact = 'Enter a phone number or email address.';
    } else {
      const isEmail = /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(form.contact.trim());
      const isPhone = /^[+\d][\d\s\-()]{6,20}$/.test(form.contact.trim());
      if (!isEmail && !isPhone) errs.contact = 'Provide a valid phone number or email address.';
    }
    if (!form.locality.trim()) errs.locality = 'Enter pickup neighbourhood or locality.';
    const qtyNum = Number(form.quantity);
    if (!form.quantity || !Number.isInteger(qtyNum) || qtyNum < 1 || qtyNum > 5000) {
      errs.quantity = 'Enter a whole number between 1 and 5,000.';
    }
    if (!form.pickup_window.trim()) errs.pickup_window = 'Specify when volunteers can collect items.';
    return errs;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setApiError('');
    const errs = validate();
    setFieldErrors(errs);
    if (Object.keys(errs).length > 0) return;

    setSubmitting(true);
    try {
      const res = await api.createDonation({
        donor_name: form.donor_name.trim(),
        contact: form.contact.trim(),
        locality: form.locality.trim(),
        item_type_code: form.item_type_code,
        quantity: Number(form.quantity),
        pickup_window: form.pickup_window.trim(),
        notes: form.notes.trim(),
      });
      setConfirmation(res);
      setForm(INITIAL_FORM);
      setFieldErrors({});
      notify(res.message, 'success');
      loadData();
    } catch (err) {
      setApiError(err.message);
      notify(err.message, 'error');
    } finally {
      setSubmitting(false);
    }
  };

  const updateField = (key, value) => {
    setForm((prev) => ({ ...prev, [key]: value }));
    if (fieldErrors[key]) setFieldErrors((prev) => ({ ...prev, [key]: undefined }));
  };

  return (
    <div>
      <header className="page-header">
        <div>
          <div className="eyebrow eyebrow--accent">Intake Registration</div>
          <h1 className="page-title">Register a Winter Relief Donation</h1>
          <p className="page-subtitle">
            Submitting this form saves a persistent donation record and atomically opens an
            unclaimed pickup task in the Volunteer Workspace.
          </p>
        </div>
        <Link to="/volunteer" className="btn btn--outline">
          View Open Pickup Queue
        </Link>
      </header>

      <ErrorBanner message={apiError} onRetry={loadData} />

      <div className="ops-grid-2">
        {/* Form or Confirmation Receipt */}
        <div>
          {confirmation ? (
            <section className="receipt-box" aria-live="polite">
              <div className="row-inline" style={{ marginBottom: 12 }}>
                <CheckCircle2 size={22} color="var(--sage-deep)" />
                <span className="eyebrow" style={{ color: 'var(--sage-deep)' }}>
                  Donation Logged & Task Published
                </span>
              </div>
              <h2 style={{ fontSize: 24 }}>Reference {confirmation.donation.code}</h2>
              <p className="secondary" style={{ marginTop: 6 }}>
                {confirmation.message}
              </p>

              <div className="receipt-rows">
                <div className="receipt-row">
                  <span className="eyebrow">Donor</span>
                  <strong>{confirmation.donation.donor_name}</strong>
                </div>
                <div className="receipt-row">
                  <span className="eyebrow">Contact</span>
                  <span className="mono">{confirmation.donation.contact}</span>
                </div>
                <div className="receipt-row">
                  <span className="eyebrow">Locality</span>
                  <span>{confirmation.donation.locality}</span>
                </div>
                <div className="receipt-row">
                  <span className="eyebrow">Items</span>
                  <span>
                    {formatNumber(confirmation.donation.quantity)} {confirmation.donation.unit} ·{' '}
                    {confirmation.donation.item_name}
                  </span>
                </div>
                <div className="receipt-row">
                  <span className="eyebrow">Pickup Window</span>
                  <span>{confirmation.donation.pickup_window}</span>
                </div>
                <div className="receipt-row">
                  <span className="eyebrow">Volunteer Task ID</span>
                  <span className="mono" style={{ fontWeight: 600, color: 'var(--terracotta-ink)' }}>
                    {confirmation.pickup_task.code} (Available)
                  </span>
                </div>
                <div className="receipt-row">
                  <span className="eyebrow">Recorded At</span>
                  <span className="mono">{formatDateTime(confirmation.donation.created_at)}</span>
                </div>
              </div>

              <div className="row-inline">
                <Link to="/volunteer" className="btn btn--primary">
                  Open Volunteer Workspace
                </Link>
                <button type="button" className="btn btn--outline" onClick={() => setConfirmation(null)}>
                  Register Another Donation
                </button>
                <button type="button" className="btn btn--ghost" onClick={() => window.print()}>
                  <Printer size={14} />
                  Print Receipt
                </button>
              </div>
            </section>
          ) : (
            <section className="panel">
              <div className="panel-header">
                <div>
                  <div className="eyebrow">Donor Intake Form</div>
                  <h2 className="panel-title" style={{ marginTop: 4 }}>
                    Collection & Pickup Details
                  </h2>
                </div>
                <span className="mono muted" style={{ fontSize: 11 }}>
                  POST /api/donations
                </span>
              </div>

              <form className="panel-body" onSubmit={handleSubmit} noValidate>
                <div className="form-grid">
                  <div className="field">
                    <label htmlFor="donor_name">Donor / Organization Name *</label>
                    <input
                      id="donor_name"
                      className={`input ${fieldErrors.donor_name ? 'input--error' : ''}`}
                      placeholder="e.g., Maya Patel or Lakeside Guild"
                      value={form.donor_name}
                      onChange={(e) => updateField('donor_name', e.target.value)}
                    />
                    {fieldErrors.donor_name && <span className="field-error">{fieldErrors.donor_name}</span>}
                  </div>

                  <div className="field">
                    <label htmlFor="contact">Phone or Email Contact *</label>
                    <input
                      id="contact"
                      className={`input ${fieldErrors.contact ? 'input--error' : ''}`}
                      placeholder="+91 98450 12345 or name@domain.org"
                      value={form.contact}
                      onChange={(e) => updateField('contact', e.target.value)}
                    />
                    {fieldErrors.contact && <span className="field-error">{fieldErrors.contact}</span>}
                  </div>

                  <div className="field">
                    <label htmlFor="locality">Pickup Locality / Area *</label>
                    <input
                      id="locality"
                      className={`input ${fieldErrors.locality ? 'input--error' : ''}`}
                      placeholder="e.g., Indiranagar, Jayanagar, Koramangala"
                      value={form.locality}
                      onChange={(e) => updateField('locality', e.target.value)}
                    />
                    {fieldErrors.locality && <span className="field-error">{fieldErrors.locality}</span>}
                  </div>

                  <div className="field">
                    <label htmlFor="item_type_code">Item Type *</label>
                    <select
                      id="item_type_code"
                      className="select"
                      value={form.item_type_code}
                      onChange={(e) => updateField('item_type_code', e.target.value)}
                    >
                      {itemTypes.length === 0 ? (
                        <option value="wool_blanket">Heavy Wool Blanket (pcs)</option>
                      ) : (
                        itemTypes.map((it) => (
                          <option key={it.code} value={it.code}>
                            {it.name} ({it.unit})
                          </option>
                        ))
                      )}
                    </select>
                  </div>

                  <div className="field">
                    <label htmlFor="quantity">Quantity *</label>
                    <input
                      id="quantity"
                      type="number"
                      min="1"
                      max="5000"
                      step="1"
                      className={`input mono ${fieldErrors.quantity ? 'input--error' : ''}`}
                      placeholder="25"
                      value={form.quantity}
                      onChange={(e) => updateField('quantity', e.target.value)}
                    />
                    {fieldErrors.quantity && <span className="field-error">{fieldErrors.quantity}</span>}
                  </div>

                  <div className="field">
                    <label htmlFor="pickup_window">Pickup Availability *</label>
                    <input
                      id="pickup_window"
                      className={`input ${fieldErrors.pickup_window ? 'input--error' : ''}`}
                      placeholder="Today 18:00–21:00"
                      value={form.pickup_window}
                      onChange={(e) => updateField('pickup_window', e.target.value)}
                    />
                    {fieldErrors.pickup_window && <span className="field-error">{fieldErrors.pickup_window}</span>}
                    <div className="row-inline" style={{ marginTop: 4 }}>
                      {QUICK_WINDOWS.map((w) => (
                        <button
                          key={w}
                          type="button"
                          className="btn btn--ghost btn--sm"
                          style={{ height: 24, padding: '0 8px', fontSize: 11 }}
                          onClick={() => updateField('pickup_window', w)}
                        >
                          {w}
                        </button>
                      ))}
                    </div>
                  </div>

                  <div className="field field--full">
                    <label htmlFor="notes">Packaging / Access Notes (Optional)</label>
                    <textarea
                      id="notes"
                      className="textarea"
                      placeholder="e.g., Clean folded blankets in 2 tied cartons, available with security desk."
                      value={form.notes}
                      onChange={(e) => updateField('notes', e.target.value)}
                    />
                  </div>
                </div>

                <div className="row-between" style={{ marginTop: 24, paddingTop: 18, borderTop: 'var(--border)' }}>
                  <span className="muted" style={{ fontSize: 12 }}>
                    Persists immediately to SQLite and publishes a pickup task.
                  </span>
                  <button type="submit" className="btn btn--primary btn--lg" disabled={submitting}>
                    {submitting ? 'Submitting Donation…' : 'Submit Donation'}
                  </button>
                </div>
              </form>
            </section>
          )}
        </div>

        {/* Right rail: Acceptance Standards & Recent Logged Donations */}
        <div className="stack-lg">
          <div className="panel">
            <div className="panel-header">
              <div>
                <div className="eyebrow">Intake Standards</div>
                <h2 className="panel-title" style={{ marginTop: 4 }}>
                  What happens next
                </h2>
              </div>
            </div>
            <div className="panel-body stack-md" style={{ fontSize: 13.5, color: 'var(--ink-secondary)' }}>
              <div>
                <strong style={{ color: 'var(--charcoal)' }}>1. Automatic Pickup Ticket</strong>
                <p style={{ margin: '4px 0 0' }}>
                  No manual re-entry. Your submission generates an open task tagged with locality and
                  pickup window.
                </p>
              </div>
              <div>
                <strong style={{ color: 'var(--charcoal)' }}>2. Single Volunteer Lock</strong>
                <p style={{ margin: '4px 0 0' }}>
                  Only one volunteer can claim a pickup task at a time, eliminating duplicate trips
                  to your address.
                </p>
              </div>
              <div>
                <strong style={{ color: 'var(--charcoal)' }}>3. Verified Depot Entry</strong>
                <p style={{ margin: '4px 0 0' }}>
                  Inventory only increases after physical drop-off at the depot is confirmed — never
                  before items arrive.
                </p>
              </div>
            </div>
          </div>

          <div className="panel">
            <div className="panel-header">
              <div>
                <div className="eyebrow">Recent Registry</div>
                <h2 className="panel-title" style={{ marginTop: 4 }}>
                  Latest Donations
                </h2>
              </div>
              <button type="button" className="btn btn--ghost btn--sm" onClick={loadData}>
                <RotateCw size={12} />
              </button>
            </div>
            <div className="table-wrap" style={{ borderTop: 'none', borderBottom: 'none' }}>
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Ref / Donor</th>
                    <th className="num">Qty</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {recentDonations.slice(0, 7).map((d) => (
                    <tr key={d.id}>
                      <td>
                        <div className="cell-primary">
                          {d.donor_name}
                          <DemoTag isDemo={d.is_demo} />
                        </div>
                        <div className="cell-sub">
                          <span className="mono">{d.code}</span> · {d.locality} · {d.item_name}
                        </div>
                      </td>
                      <td className="num">{formatNumber(d.quantity)}</td>
                      <td>
                        <StatusBadge value={d.status} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
