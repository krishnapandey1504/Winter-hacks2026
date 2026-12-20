"""SQLite persistence layer for BlanketRun.

Designed for persistent local execution (both via the local Lambda proxy adapter
and AWS SAM CLI local bind-mounted storage). Uses WAL mode, busy_timeout,
foreign keys, strict CHECK constraints, and explicit BEGIN IMMEDIATE write
transactions for atomic inventory reservation and duplicate-claim prevention.
"""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = REPO_ROOT / "data" / "blanketrun.sqlite3"

URGENCY_RANK = {
    "critical": 1,
    "high": 2,
    "medium": 3,
    "low": 4,
}

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS item_types (
    code TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    unit TEXT NOT NULL,
    category TEXT NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS volunteers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    phone TEXT NOT NULL,
    email TEXT NOT NULL DEFAULT '',
    locality TEXT NOT NULL,
    vehicle_type TEXT NOT NULL DEFAULT 'On Foot',
    availability_status TEXT NOT NULL DEFAULT 'active'
        CHECK (availability_status IN ('active', 'on_route', 'off_duty')),
    is_demo INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS donations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    donor_name TEXT NOT NULL,
    contact TEXT NOT NULL,
    locality TEXT NOT NULL,
    item_type_code TEXT NOT NULL REFERENCES item_types(code),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    pickup_window TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending_pickup'
        CHECK (status IN ('pending_pickup', 'assigned', 'picked_up', 'received', 'cancelled')),
    is_demo INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS pickup_tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    donation_id INTEGER NOT NULL UNIQUE REFERENCES donations(id) ON DELETE CASCADE,
    assigned_volunteer_id INTEGER REFERENCES volunteers(id),
    status TEXT NOT NULL DEFAULT 'available'
        CHECK (status IN ('available', 'claimed', 'picked_up', 'delivered_to_depot', 'cancelled')),
    claimed_at TEXT,
    picked_up_at TEXT,
    delivered_at TEXT,
    version INTEGER NOT NULL DEFAULT 1,
    notes TEXT NOT NULL DEFAULT '',
    is_demo INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS inventory (
    item_type_code TEXT PRIMARY KEY REFERENCES item_types(code),
    quantity_received INTEGER NOT NULL DEFAULT 0 CHECK (quantity_received >= 0),
    quantity_reserved INTEGER NOT NULL DEFAULT 0 CHECK (quantity_reserved >= 0),
    quantity_distributed INTEGER NOT NULL DEFAULT 0 CHECK (quantity_distributed >= 0),
    quantity_available INTEGER NOT NULL DEFAULT 0 CHECK (quantity_available >= 0),
    updated_at TEXT NOT NULL,
    CHECK (quantity_received = quantity_reserved + quantity_distributed + quantity_available)
);

CREATE TABLE IF NOT EXISTS inventory_movements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_type_code TEXT NOT NULL REFERENCES item_types(code),
    movement_type TEXT NOT NULL
        CHECK (movement_type IN ('seed', 'intake', 'reserve', 'deliver', 'release')),
    quantity_delta INTEGER NOT NULL,
    balance_available_after INTEGER NOT NULL CHECK (balance_available_after >= 0),
    reference_type TEXT NOT NULL,
    reference_id TEXT NOT NULL,
    actor TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS shelters (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    locality TEXT NOT NULL,
    address TEXT NOT NULL,
    contact_name TEXT NOT NULL,
    contact_phone TEXT NOT NULL,
    capacity INTEGER NOT NULL CHECK (capacity > 0),
    current_occupancy INTEGER NOT NULL DEFAULT 0 CHECK (current_occupancy >= 0),
    status TEXT NOT NULL DEFAULT 'active'
        CHECK (status IN ('active', 'at_capacity', 'paused')),
    is_demo INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS shelter_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    shelter_id INTEGER NOT NULL REFERENCES shelters(id) ON DELETE CASCADE,
    item_type_code TEXT NOT NULL REFERENCES item_types(code),
    quantity_required INTEGER NOT NULL CHECK (quantity_required > 0),
    quantity_allocated INTEGER NOT NULL DEFAULT 0 CHECK (quantity_allocated >= 0),
    quantity_fulfilled INTEGER NOT NULL DEFAULT 0 CHECK (quantity_fulfilled >= 0),
    urgency TEXT NOT NULL CHECK (urgency IN ('critical', 'high', 'medium', 'low')),
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'partially_allocated', 'allocated', 'fulfilled', 'cancelled')),
    notes TEXT NOT NULL DEFAULT '',
    is_demo INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    CHECK (quantity_allocated + quantity_fulfilled <= quantity_required)
);

CREATE TABLE IF NOT EXISTS allocation_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    triggered_by TEXT NOT NULL,
    requests_evaluated INTEGER NOT NULL DEFAULT 0,
    requests_allocated INTEGER NOT NULL DEFAULT 0,
    total_units_allocated INTEGER NOT NULL DEFAULT 0,
    shortfall_units INTEGER NOT NULL DEFAULT 0,
    summary_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS distributions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    allocation_run_id INTEGER REFERENCES allocation_runs(id),
    shelter_id INTEGER NOT NULL REFERENCES shelters(id),
    shelter_request_id INTEGER NOT NULL REFERENCES shelter_requests(id),
    item_type_code TEXT NOT NULL REFERENCES item_types(code),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    urgency TEXT NOT NULL CHECK (urgency IN ('critical', 'high', 'medium', 'low')),
    status TEXT NOT NULL DEFAULT 'allocated'
        CHECK (status IN ('allocated', 'dispatched', 'delivered', 'cancelled')),
    assigned_vehicle TEXT NOT NULL DEFAULT '',
    driver_name TEXT NOT NULL DEFAULT '',
    dispatched_at TEXT,
    delivered_at TEXT,
    pod_recipient_name TEXT,
    pod_reference_code TEXT,
    pod_notes TEXT,
    is_demo INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entity_type TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    action TEXT NOT NULL,
    actor TEXT NOT NULL,
    details_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_donations_status ON donations(status);
CREATE INDEX IF NOT EXISTS idx_pickup_tasks_status ON pickup_tasks(status);
CREATE INDEX IF NOT EXISTS idx_pickup_tasks_volunteer ON pickup_tasks(assigned_volunteer_id);
CREATE INDEX IF NOT EXISTS idx_shelter_requests_rank ON shelter_requests(status, urgency, created_at);
CREATE INDEX IF NOT EXISTS idx_distributions_status ON distributions(status);
CREATE INDEX IF NOT EXISTS idx_audit_logs_created ON audit_logs(created_at DESC, id DESC);
CREATE INDEX IF NOT EXISTS idx_movements_item ON inventory_movements(item_type_code, id DESC);
"""


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format with second precision."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def get_db_path() -> Path:
    raw = os.environ.get("DB_PATH", "").strip()
    if raw:
        p = Path(raw)
        return p if p.is_absolute() else (REPO_ROOT / p).resolve()
    return DEFAULT_DB_PATH


def get_connection(db_path: Path | str | None = None) -> sqlite3.Connection:
    target = Path(db_path) if db_path else get_db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    # isolation_level=None lets us manage explicit BEGIN IMMEDIATE / COMMIT / ROLLBACK
    conn = sqlite3.connect(str(target), timeout=10.0, isolation_level=None, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    journal_mode = os.environ.get("SQLITE_JOURNAL_MODE", "WAL").upper()
    if journal_mode not in {"WAL", "DELETE", "TRUNCATE", "MEMORY"}:
        journal_mode = "WAL"
    conn.execute(f"PRAGMA journal_mode = {journal_mode};")
    return conn


@contextmanager
def write_transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Cursor]:
    """Acquire an immediate SQLite write lock so concurrent writers serialize safely."""
    cur = conn.cursor()
    cur.execute("BEGIN IMMEDIATE;")
    try:
        yield cur
        cur.execute("COMMIT;")
    except Exception:
        if conn.in_transaction:
            cur.execute("ROLLBACK;")
        raise


def next_code(cur: sqlite3.Cursor, table: str, prefix: str, start: int = 1001) -> str:
    allowed = {
        "volunteers",
        "donations",
        "pickup_tasks",
        "shelters",
        "shelter_requests",
        "allocation_runs",
        "distributions",
    }
    if table not in allowed:
        raise ValueError(f"Unsupported sequence table: {table}")
    row = cur.execute(f"SELECT COALESCE(MAX(id), 0) AS max_id FROM {table}").fetchone()
    seq = start + int(row["max_id"])
    return f"{prefix}-{seq}"


def record_audit(
    cur: sqlite3.Cursor,
    entity_type: str,
    entity_id: str,
    action: str,
    actor: str,
    details: dict[str, Any],
    created_at: str | None = None,
) -> None:
    cur.execute(
        """
        INSERT INTO audit_logs (entity_type, entity_id, action, actor, details_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            entity_type,
            str(entity_id),
            action,
            actor,
            json.dumps(details, sort_keys=True),
            created_at or utc_now_iso(),
        ),
    )


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_SQL)


def init_database(db_path: Path | str | None = None, seed_if_empty: bool | None = None) -> Path:
    """Create schema and optionally populate realistic demonstration records."""
    target = Path(db_path) if db_path else get_db_path()
    conn = get_connection(target)
    try:
        ensure_schema(conn)
        if seed_if_empty is None:
            seed_if_empty = os.environ.get("AUTO_SEED_DEMO", "true").lower() in {"1", "true", "yes"}
        if seed_if_empty:
            from core.seed import seed_demo_data

            seed_demo_data(conn, force=False)
    finally:
        conn.close()
    return target


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {k: row[k] for k in row.keys()}


def rows_to_list(rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    return [{k: row[k] for k in row.keys()} for row in rows]
