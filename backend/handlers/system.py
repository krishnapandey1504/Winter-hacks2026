"""AWS Lambda handler for system health, live dashboard statistics, audit history, and demo reset.

API Gateway routes:
  GET  /api/health
  GET  /api/stats
  GET  /api/audit
  GET  /api/item-types
  POST /api/admin/reset-demo
"""

from __future__ import annotations

import json
import os
from typing import Any

from core.db import get_connection, get_db_path, init_database, record_audit, rows_to_list, utc_now_iso, write_transaction
from core.http import error, get_actor, get_query_params, handle_options, ok
from core.seed import seed_demo_data


def lambda_handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    method = (event.get("httpMethod") or "GET").upper()
    path = (event.get("path") or "").rstrip("/") or "/"

    if method == "OPTIONS":
        return handle_options()

    init_database()

    if method == "GET" and path == "/api/health":
        db_path = get_db_path()
        runtime = os.environ.get("BLANKETRUN_RUNTIME", "local-lambda-adapter")
        conn = get_connection()
        try:
            tables = conn.execute(
                "SELECT COUNT(*) AS c FROM sqlite_master WHERE type = 'table'"
            ).fetchone()["c"]
            demo_count = conn.execute(
                "SELECT COUNT(*) AS c FROM donations WHERE is_demo = 1"
            ).fetchone()["c"]
            live_count = conn.execute(
                "SELECT COUNT(*) AS c FROM donations WHERE is_demo = 0"
            ).fetchone()["c"]
        finally:
            conn.close()

        return ok(
            {
                "status": "ok",
                "service": "BlanketRun Winter Relief API",
                "runtime": runtime,
                "is_aws_deployed": False,
                "execution_note": (
                    "Running AWS Lambda handlers locally via SAM CLI."
                    if runtime == "sam-local"
                    else "Running the exact AWS Lambda handlers locally via the API Gateway proxy adapter (no AWS account required)."
                ),
                "database": {
                    "engine": "SQLite 3 (WAL mode, BEGIN IMMEDIATE atomic transactions)",
                    "path": str(db_path.name),
                    "tables": int(tables),
                    "persistent": True,
                },
                "data_disclosure": {
                    "contains_demo_records": demo_count > 0,
                    "demo_donations": int(demo_count),
                    "live_donations": int(live_count),
                },
                "timestamp": utc_now_iso(),
            }
        )

    if method == "GET" and path == "/api/item-types":
        conn = get_connection()
        try:
            rows = conn.execute(
                "SELECT code, name, unit, category, sort_order FROM item_types ORDER BY sort_order ASC"
            ).fetchall()
            return ok({"items": rows_to_list(rows)})
        finally:
            conn.close()

    if method == "GET" and path == "/api/stats":
        conn = get_connection()
        try:
            total_donated_items = int(
                conn.execute(
                    "SELECT COALESCE(SUM(quantity), 0) AS total FROM donations WHERE status != 'cancelled'"
                ).fetchone()["total"]
            )
            donation_count = int(
                conn.execute(
                    "SELECT COUNT(*) AS c FROM donations WHERE status != 'cancelled'"
                ).fetchone()["c"]
            )
            pending_pickup_units = int(
                conn.execute(
                    "SELECT COALESCE(SUM(quantity), 0) AS total FROM donations WHERE status IN ('pending_pickup', 'assigned', 'picked_up')"
                ).fetchone()["total"]
            )

            inv_agg = conn.execute(
                """
                SELECT
                    COALESCE(SUM(quantity_received), 0) AS received,
                    COALESCE(SUM(quantity_reserved), 0) AS reserved,
                    COALESCE(SUM(quantity_distributed), 0) AS distributed,
                    COALESCE(SUM(quantity_available), 0) AS available
                FROM inventory
                """
            ).fetchone()

            pending_requests = int(
                conn.execute(
                    "SELECT COUNT(*) AS c FROM shelter_requests WHERE status IN ('pending', 'partially_allocated')"
                ).fetchone()["c"]
            )
            urgent_requests = int(
                conn.execute(
                    """
                    SELECT COUNT(*) AS c
                    FROM shelter_requests
                    WHERE status IN ('pending', 'partially_allocated')
                      AND urgency IN ('critical', 'high')
                    """
                ).fetchone()["c"]
            )
            critical_requests = int(
                conn.execute(
                    """
                    SELECT COUNT(*) AS c
                    FROM shelter_requests
                    WHERE status IN ('pending', 'partially_allocated')
                      AND urgency = 'critical'
                    """
                ).fetchone()["c"]
            )
            total_unmet_units = int(
                conn.execute(
                    """
                    SELECT COALESCE(SUM(quantity_required - quantity_allocated - quantity_fulfilled), 0) AS total
                    FROM shelter_requests
                    WHERE status IN ('pending', 'partially_allocated')
                    """
                ).fetchone()["total"]
            )

            active_volunteers = int(
                conn.execute(
                    "SELECT COUNT(*) AS c FROM volunteers WHERE availability_status IN ('active', 'on_route')"
                ).fetchone()["c"]
            )
            total_volunteers = int(conn.execute("SELECT COUNT(*) AS c FROM volunteers").fetchone()["c"])

            open_tasks = int(
                conn.execute("SELECT COUNT(*) AS c FROM pickup_tasks WHERE status = 'available'").fetchone()["c"]
            )
            in_transit_tasks = int(
                conn.execute(
                    "SELECT COUNT(*) AS c FROM pickup_tasks WHERE status IN ('claimed', 'picked_up')"
                ).fetchone()["c"]
            )

            completed_distributions = int(
                conn.execute("SELECT COUNT(*) AS c FROM distributions WHERE status = 'delivered'").fetchone()["c"]
            )
            active_distributions = int(
                conn.execute(
                    "SELECT COUNT(*) AS c FROM distributions WHERE status IN ('allocated', 'dispatched')"
                ).fetchone()["c"]
            )
            shelters_active = int(
                conn.execute("SELECT COUNT(*) AS c FROM shelters WHERE status != 'paused'").fetchone()["c"]
            )

            demo_donations = int(conn.execute("SELECT COUNT(*) AS c FROM donations WHERE is_demo = 1").fetchone()["c"])
            live_donations = int(conn.execute("SELECT COUNT(*) AS c FROM donations WHERE is_demo = 0").fetchone()["c"])

            inventory_by_item = rows_to_list(
                conn.execute(
                    """
                    SELECT
                        it.code,
                        it.name,
                        it.unit,
                        it.category,
                        i.quantity_received,
                        i.quantity_reserved,
                        i.quantity_distributed,
                        i.quantity_available
                    FROM inventory i
                    JOIN item_types it ON it.code = i.item_type_code
                    ORDER BY it.sort_order ASC
                    """
                ).fetchall()
            )

            urgent_queue = rows_to_list(
                conn.execute(
                    """
                    SELECT
                        sr.id, sr.code, s.code AS shelter_code, s.name AS shelter_name,
                        s.locality, it.name AS item_name, it.unit,
                        sr.quantity_required, sr.quantity_allocated, sr.quantity_fulfilled,
                        (sr.quantity_required - sr.quantity_allocated - sr.quantity_fulfilled) AS remaining_needed,
                        sr.urgency, sr.status, sr.created_at, sr.is_demo
                    FROM shelter_requests sr
                    JOIN shelters s ON s.id = sr.shelter_id
                    JOIN item_types it ON it.code = sr.item_type_code
                    WHERE sr.status IN ('pending', 'partially_allocated')
                      AND sr.urgency IN ('critical', 'high')
                    ORDER BY
                        CASE sr.urgency WHEN 'critical' THEN 1 WHEN 'high' THEN 2 WHEN 'medium' THEN 3 ELSE 4 END ASC,
                        sr.created_at ASC,
                        sr.id ASC
                    LIMIT 8
                    """
                ).fetchall()
            )

            recent_audit_raw = conn.execute(
                """
                SELECT id, entity_type, entity_id, action, actor, details_json, created_at
                FROM audit_logs
                ORDER BY created_at DESC, id DESC
                LIMIT 10
                """
            ).fetchall()
            recent_activity = []
            for row in recent_audit_raw:
                try:
                    details = json.loads(row["details_json"])
                except json.JSONDecodeError:
                    details = {}
                recent_activity.append(
                    {
                        "id": int(row["id"]),
                        "entity_type": row["entity_type"],
                        "entity_id": row["entity_id"],
                        "action": row["action"],
                        "actor": row["actor"],
                        "details": details,
                        "created_at": row["created_at"],
                    }
                )

            return ok(
                {
                    "summary": {
                        "total_donated_items": total_donated_items,
                        "donation_count": donation_count,
                        "pending_pickup_units": pending_pickup_units,
                        "inventory_received": int(inv_agg["received"]),
                        "inventory_reserved": int(inv_agg["reserved"]),
                        "inventory_distributed": int(inv_agg["distributed"]),
                        "inventory_available": int(inv_agg["available"]),
                        "pending_shelter_requests": pending_requests,
                        "urgent_requests": urgent_requests,
                        "critical_requests": critical_requests,
                        "unmet_units": total_unmet_units,
                        "active_volunteers": active_volunteers,
                        "total_volunteers": total_volunteers,
                        "open_pickup_tasks": open_tasks,
                        "in_transit_tasks": in_transit_tasks,
                        "completed_distributions": completed_distributions,
                        "active_distributions": active_distributions,
                        "shelters_active": shelters_active,
                    },
                    "inventory_breakdown": inventory_by_item,
                    "urgent_requests": urgent_queue,
                    "recent_activity": recent_activity,
                    "data_origin": {
                        "has_demo_data": demo_donations > 0,
                        "demo_donations": demo_donations,
                        "live_donations": live_donations,
                        "disclosure": "Includes clearly marked demonstration records loaded for Winter Hacks 2026 evaluation.",
                    },
                    "generated_at": utc_now_iso(),
                }
            )
        finally:
            conn.close()

    if method == "GET" and path == "/api/audit":
        qp = get_query_params(event)
        entity_type = qp.get("entity_type", "").strip()
        try:
            limit = min(max(int(qp.get("limit", "50")), 1), 200)
        except ValueError:
            limit = 50

        conn = get_connection()
        try:
            if entity_type:
                rows = conn.execute(
                    """
                    SELECT id, entity_type, entity_id, action, actor, details_json, created_at
                    FROM audit_logs
                    WHERE entity_type = ?
                    ORDER BY created_at DESC, id DESC
                    LIMIT ?
                    """,
                    (entity_type, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT id, entity_type, entity_id, action, actor, details_json, created_at
                    FROM audit_logs
                    ORDER BY created_at DESC, id DESC
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()

            entries = []
            for row in rows:
                try:
                    details = json.loads(row["details_json"])
                except json.JSONDecodeError:
                    details = {}
                entries.append(
                    {
                        "id": int(row["id"]),
                        "entity_type": row["entity_type"],
                        "entity_id": row["entity_id"],
                        "action": row["action"],
                        "actor": row["actor"],
                        "details": details,
                        "created_at": row["created_at"],
                    }
                )
            return ok({"entries": entries, "count": len(entries)})
        finally:
            conn.close()

    if method == "POST" and path == "/api/admin/reset-demo":
        actor = get_actor(event, "Coordinator")
        conn = get_connection()
        try:
            seed_demo_data(conn, force=True)
            with write_transaction(conn) as cur:
                record_audit(
                    cur,
                    "system",
                    "SEED-2026",
                    "demo_dataset_reset",
                    actor,
                    {"note": "Database reset to clean demonstration baseline"},
                )
            return ok({"status": "reset", "message": "Demonstration dataset restored."})
        finally:
            conn.close()

    return error(404, f"Route not found: {method} {path}", code="ROUTE_NOT_FOUND")
