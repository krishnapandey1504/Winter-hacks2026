import { Inbox } from 'lucide-react';

export function EmptyState({ icon: Icon = Inbox, title, description, action }) {
  return (
    <div className="state-box">
      <div style={{ display: 'inline-flex', padding: 10, border: '1px solid var(--stone)', background: 'var(--linen)', marginBottom: 12 }}>
        <Icon size={18} strokeWidth={1.75} color="var(--ink-secondary)" />
      </div>
      <div style={{ fontFamily: 'var(--font-display)', fontWeight: 700, fontSize: 15, marginBottom: 6 }}>
        {title}
      </div>
      {description && (
        <p className="muted" style={{ margin: '0 auto', maxWidth: 420, fontSize: 13 }}>
          {description}
        </p>
      )}
      {action && <div style={{ marginTop: 16 }}>{action}</div>}
    </div>
  );
}
