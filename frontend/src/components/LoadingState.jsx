export function LoadingState({ label = 'Loading live ledger records…' }) {
  return (
    <div className="state-box" aria-live="polite">
      <div className="eyebrow" style={{ marginBottom: 8 }}>
        Synchronizing
      </div>
      <div style={{ color: 'var(--ink-secondary)', fontSize: 13 }}>{label}</div>
    </div>
  );
}
