import { humanize } from '../utils/format';

const VARIANT_MAP = {
  critical: 'critical',
  high: 'high',
  medium: 'warning',
  low: 'low',
  available: 'sage',
  active: 'active',
  at_capacity: 'high',
  paused: 'paused',
  pending: 'warning',
  pending_pickup: 'warning',
  partially_allocated: 'high',
  allocated: 'allocated',
  dispatched: 'dispatched',
  claimed: 'claimed',
  picked_up: 'picked_up',
  on_route: 'on_route',
  delivered: 'delivered',
  delivered_to_depot: 'delivered_to_depot',
  fulfilled: 'fulfilled',
  received: 'received',
  assigned: 'info',
  cancelled: 'cancelled',
  off_duty: 'off_duty',
  intake: 'sage',
  reserve: 'info',
  deliver: 'delivered',
  release: 'warning',
  seed: 'neutral',
};

export function StatusBadge({ value, label }) {
  const key = String(value || '').toLowerCase();
  const variant = VARIANT_MAP[key] || 'neutral';
  return (
    <span className={`status-badge status-badge--${variant}`}>
      {label || humanize(key)}
    </span>
  );
}

export function DemoTag({ isDemo }) {
  if (!isDemo) return null;
  return (
    <span className="demo-tag" title="Demonstration seed record for Winter Hacks 2026">
      Demo
    </span>
  );
}
