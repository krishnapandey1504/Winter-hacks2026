import { AlertTriangle, RotateCw } from 'lucide-react';

export function ErrorBanner({ message, onRetry }) {
  if (!message) return null;
  return (
    <div className="error-banner" role="alert">
      <div style={{ display: 'flex', gap: 10, alignItems: 'flex-start' }}>
        <AlertTriangle size={16} style={{ marginTop: 2, flexShrink: 0 }} />
        <div>
          <strong style={{ display: 'block', marginBottom: 2 }}>Action could not be completed</strong>
          <span>{message}</span>
        </div>
      </div>
      {onRetry && (
        <button type="button" className="btn btn--ghost btn--sm" onClick={onRetry}>
          <RotateCw size={13} />
          Retry
        </button>
      )}
    </div>
  );
}
