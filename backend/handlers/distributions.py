"""AWS Lambda handler for deterministic allocation, dispatch, and Proof of Delivery.

API Gateway routes:
  GET   /api/distributions
  GET   /api/allocations/runs
  POST  /api/allocations/preview
  POST  /api/allocations/run
  PATCH /api/distributions/{id}/status
"""

from __future__ import annotations

import json
import re
from typing import Any

from core.allocation import execute_allocation, preview_allocation
from core.db import get_connection, init_database, record_audit, row_to_dict, rows_to_list, utc_now_iso, write_transaction
from core.http import error, get_actor, get_path_param, get_query_params, handle_options, ok, parse_json_body
from core.validators import VALID_DISTRIBUTION_TRANSITIONS, clean_str, parse_positive_id

DIST_STATUS_RE = re.compile(r"^/api/distributions/([^/]+)/status$")


def _fetch_distribution(conn_or_cur: Any, dist_id: int) -> dict[str, Any] | None:
    row = conn_or_cur.execute(
        """
        SELECT
            d.id, d.code, d.allocation_run_id, ar.code AS run_code,
            d.shelter_id, s.code AS shelter_code, s.name AS shelter_name, s.locality AS shelter_locality,
            d.shelter_request_id, sr.code AS request_code,
            d.item_type_code, it.name AS item_name, it.unit,
            d.quantity, d.urgency, d.status,
            d.assigned_vehicle, d.driver_name,
            d.dispatched_at, d.delivered_at,
            d.pod_recipient_name, d.pod_reference_code, d.pod_notes,
            d.is_demo, d.created_at, d.updated_at
        FROM distributions d
        LEFT JOIN allocation_runs ar ON ar.id = d.allocation_run_id
        JOIN shelters s ON s.id = d.shelter_id
        JOIN shelter_requests sr ON sr.id = d.shelter_request_id
        JOIN item_types it ON it.code = d.item_type_code
        WHERE d.id = ?
        """,
        (dist_id,),
    ).fetchone()
    return row_to_dict(row)


def _recompute_request_status(required: int, allocated: int, fulfilled: int) -> str:
    if fulfilled >= required:
        return "fulfilled"
    if allocated + fulfilled >= required:
        return "allocated"
    if allocated + fulfilled > 0:
        return "partially_allocated"
    return "pending"


def lambda_handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    method = (event.get("httpMethod") or "GET").upper()
    path = (event.get("path") or "").rstrip("/") or "/"

    if method == "OPTIONS":
        return handle_options()

    init_database()

    if method == "GET" and path == "/api/distributions":
        qp = get_query_params(event)
        clauses = []
        params: list[Any] = []
        if qp.get("status"):
            clauses.append("d.status = ?")
            params.append(qp["status"].strip())
        if qp.get("urgency"):
            clauses.append("d.urgency = ?")
            params.append(qp["urgency"].strip())
        if qp.get("q"):
            term = f"%{qp['q'].strip()}%"
            clauses.append("(d.code LIKE ? OR s.name LIKE ? OR sr.code LIKE ? OR it.name LIKE ? OR COALESCE(d.pod_reference_code,'') LIKE ?)")
            params.extend([term, term, term, term, term])
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""

        conn = get_connection()
        try:
            rows = conn.execute(
                f"""
                SELECT
                    d.id, d.code, d.allocation_run_id, ar.code AS run_code,
                    d.shelter_id, s.code AS shelter_code, s.name AS shelter_name, s.locality AS shelter_locality,
                    d.shelter_request_id, sr.code AS request_code,
                    d.item_type_code, it.name AS item_name, it.unit,
                    d.quantity, d.urgency, d.status,
                    d.assigned_vehicle, d.driver_name,
                    d.dispatched_at, d.delivered_at,
                    d.pod_recipient_name, d.pod_reference_code, d.pod_notes,
                    d.is_demo, d.created_at, d.updated_at
                FROM distributions d
                LEFT JOIN allocation_runs ar ON ar.id = d.allocation_run_id
                JOIN shelters s ON s.id = d.shelter_id
                JOIN shelter_requests sr ON sr.id = d.shelter_request_id
                JOIN item_types it ON it.code = d.item_type_code
                {where}
                ORDER BY
                    CASE d.status WHEN 'allocated' THEN 1 WHEN 'dispatched' THEN 2 WHEN 'delivered' THEN 3 ELSE 4 END ASC,
                    CASE d.urgency WHEN 'critical' THEN 1 WHEN 'high' THEN 2 WHEN 'medium' THEN 3 ELSE 4 END ASC,
                    d.created_at DESC, d.id DESC
                """,
                params,
            ).fetchall()
            return ok({"distributions": rows_to_list(rows), "count": len(rows)})
        finally:
            conn.close()

    if method == "GET" and path == "/api/allocations/runs":
        conn = get_connection()
        try:
            rows = conn.execute(
                """
                SELECT id, code, triggered_by, requests_evaluated, requests_allocated,
                       total_units_allocated, shortfall_units, summary_json, created_at
                FROM allocation_runs
                ORDER BY created_at DESC, id DESC
                LIMIT 25
                """
            ).fetchall()
            runs = []
            for r in rows:
                try:
                    summary = json.loads(r["summary_json"])
                except json.JSONDecodeError:
                    summary = {}
                runs.append(
                    {
                        "id": int(r["id"]),
                        "code": r["code"],
                        "triggered_by": r["triggered_by"],
                        "requests_evaluated": int(r["requests_evaluated"]),
                        "requests_allocated": int(r["requests_allocated"]),
                        "total_units_allocated": int(r["total_units_allocated"]),
                        "shortfall_units": int(r["shortfall_units"]),
                        "summary": summary,
                        "created_at": r["created_at"],
                    }
                )
            return ok({"runs": runs, "count": len(runs)})
        finally:
            conn.close()

    if method == "POST" and path == "/api/allocations/preview":
        conn = get_connection()
        try:
            plan = preview_allocation(conn)
            return ok(plan)
        finally:
            conn.close()

    if method == "POST" and path == "/api/allocations/run":
        actor = get_actor(event, "Coordinator")
        conn = get_connection()
        try:
            result = execute_allocation(conn, triggered_by=actor)
            if result["requests_allocated"] == 0:
                result["message"] = "No new allocations possible (either no open requests or insufficient available stock)."
            else:
                result["message"] = (
                    f"Run {result['run_code']} reserved {result['total_units_allocated']} units "
                    f"across {result['requests_allocated']} shelter request(s)."
                )
            return ok(result, status_code=201 if result["run_id"] else 200)
        finally:
            conn.close()

    m_status = DIST_STATUS_RE.match(path)
    if method == "PATCH" and m_status:
        dist_id = parse_positive_id(get_path_param(event, "id") or m_status.group(1))
        if dist_id is None:
            return error(400, "Invalid distribution id.", code="INVALID_ID")

        body, parse_err = parse_json_body(event)
        if parse_err:
            return parse_err
        assert body is not None

        new_status, err = clean_str(body, "status", max_len=30)
        if err:
            return error(400, err, code="VALIDATION_ERROR")
        assert new_status is not None
        actor = get_actor(event, "Coordinator")
        now_ts = utc_now_iso()

        conn = get_connection()
        try:
            with write_transaction(conn) as cur:
                existing = _fetch_distribution(cur, dist_id)
                if not existing:
                    return error(404, "Distribution record not found.", code="NOT_FOUND")

                current_status = existing["status"]
                if new_status not in VALID_DISTRIBUTION_TRANSITIONS.get(current_status, set()):
                    return error(
                        400,
                        f"Cannot transition distribution {existing['code']} from '{current_status}' to '{new_status}'.",
                        code="INVALID_TRANSITION",
                    )

                qty = int(existing["quantity"])
                item_code = existing["item_type_code"]
                req_id = int(existing["shelter_request_id"])

                if new_status == "dispatched":
                    vehicle, err = clean_str(body, "assigned_vehicle", max_len=60)
                    if err:
                        return error(400, err, code="VALIDATION_ERROR")
                    driver, err = clean_str(body, "driver_name", max_len=80)
                    if err:
                        return error(400, err, code="VALIDATION_ERROR")

                    cur.execute(
                        """
                        UPDATE distributions
                        SET status = 'dispatched', assigned_vehicle = ?, driver_name = ?,
                            dispatched_at = ?, updated_at = ?
                        WHERE id = ? AND status = 'allocated'
                        """,
                        (vehicle, driver, now_ts, now_ts, dist_id),
                    )
                    record_audit(
                        cur,
                        "distribution",
                        existing["code"],
                        "distribution_dispatched",
                        actor,
                        {"vehicle": vehicle, "driver": driver, "shelter_code": existing["shelter_code"], "quantity": qty},
                        created_at=now_ts,
                    )
                    message = f"Distribution {existing['code']} dispatched via {vehicle}."

                elif new_status == "delivered":
                    recipient, err = clean_str(body, "pod_recipient_name", max_len=120)
                    if err:
                        return error(400, "Proof of Delivery requires 'pod_recipient_name'.", code="VALIDATION_ERROR")
                    pod_ref, err = clean_str(body, "pod_reference_code", max_len=80)
                    if err:
                        return error(400, "Proof of Delivery requires 'pod_reference_code' (e.g., intake sheet number).", code="VALIDATION_ERROR")
                    pod_notes, err = clean_str(body, "pod_notes", required=False, max_len=400)
                    if err:
                        return error(400, err, code="VALIDATION_ERROR")

                    # Step 7: Convert reserved -> distributed atomically
                    cur.execute(
                        """
                        UPDATE distributions
                        SET status = 'delivered', delivered_at = ?,
                            pod_recipient_name = ?, pod_reference_code = ?, pod_notes = ?,
                            updated_at = ?
                        WHERE id = ? AND status = 'dispatched'
                        """,
                        (now_ts, recipient, pod_ref, pod_notes or "", now_ts, dist_id),
                    )
                    cur.execute(
                        """
                        UPDATE inventory
                        SET quantity_reserved = quantity_reserved - ?,
                            quantity_distributed = quantity_distributed + ?,
                            updated_at = ?
                        WHERE item_type_code = ? AND quantity_reserved >= ?
                        """,
                        (qty, qty, now_ts, item_code, qty),
                    )
                    if cur.rowcount != 1:
                        raise RuntimeError("Inventory reservation underflow detected during delivery commit.")

                    inv_after = cur.execute(
                        "SELECT quantity_available FROM inventory WHERE item_type_code = ?",
                        (item_code,),
                    ).fetchone()["quantity_available"]

                    cur.execute(
                        """
                        INSERT INTO inventory_movements (
                            item_type_code, movement_type, quantity_delta, balance_available_after,
                            reference_type, reference_id, actor, note, created_at
                        ) VALUES (?, 'deliver', ?, ?, 'distribution', ?, ?, ?, ?)
                        """,
                        (
                            item_code,
                            -qty,
                            int(inv_after),
                            existing["code"],
                            actor,
                            f"Delivered to {existing['shelter_code']} (POD: {pod_ref}, signed by {recipient})",
                            now_ts,
                        ),
                    )

                    req_row = cur.execute(
                        "SELECT quantity_required, quantity_allocated, quantity_fulfilled FROM shelter_requests WHERE id = ?",
                        (req_id,),
                    ).fetchone()
                    new_alloc = max(0, int(req_row["quantity_allocated"]) - qty)
                    new_fulf = int(req_row["quantity_fulfilled"]) + qty
                    new_req_status = _recompute_request_status(int(req_row["quantity_required"]), new_alloc, new_fulf)
                    cur.execute(
                        """
                        UPDATE shelter_requests
                        SET quantity_allocated = ?, quantity_fulfilled = ?, status = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (new_alloc, new_fulf, new_req_status, now_ts, req_id),
                    )

                    record_audit(
                        cur,
                        "distribution",
                        existing["code"],
                        "proof_of_delivery_recorded",
                        actor,
                        {
                            "shelter_code": existing["shelter_code"],
                            "request_code": existing["request_code"],
                            "quantity": qty,
                            "pod_recipient_name": recipient,
                            "pod_reference_code": pod_ref,
                            "request_status_after": new_req_status,
                        },
                        created_at=now_ts,
                    )
                    message = f"Delivery confirmed for {existing['code']}. {qty} {existing['unit']} marked distributed."

                elif new_status == "cancelled":
                    reason, err = clean_str(body, "reason", required=False, max_len=250)
                    if err:
                        return error(400, err, code="VALIDATION_ERROR")
                    # Release reserved stock back to available pool atomically
                    cur.execute(
                        """
                        UPDATE distributions
                        SET status = 'cancelled', pod_notes = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (reason or "Cancelled by coordinator", now_ts, dist_id),
                    )
                    cur.execute(
                        """
                        UPDATE inventory
                        SET quantity_reserved = quantity_reserved - ?,
                            quantity_available = quantity_available + ?,
                            updated_at = ?
                        WHERE item_type_code = ? AND quantity_reserved >= ?
                        """,
                        (qty, qty, now_ts, item_code, qty),
                    )
                    inv_after = cur.execute(
                        "SELECT quantity_available FROM inventory WHERE item_type_code = ?",
                        (item_code,),
                    ).fetchone()["quantity_available"]
                    cur.execute(
                        """
                        INSERT INTO inventory_movements (
                            item_type_code, movement_type, quantity_delta, balance_available_after,
                            reference_type, reference_id, actor, note, created_at
                        ) VALUES (?, 'release', ?, ?, 'distribution', ?, ?, ?, ?)
                        """,
                        (
                            item_code,
                            qty,
                            int(inv_after),
                            existing["code"],
                            actor,
                            f"Released reservation ({reason or 'cancelled'})",
                            now_ts,
                        ),
                    )

                    req_row = cur.execute(
                        "SELECT quantity_required, quantity_allocated, quantity_fulfilled FROM shelter_requests WHERE id = ?",
                        (req_id,),
                    ).fetchone()
                    new_alloc = max(0, int(req_row["quantity_allocated"]) - qty)
                    new_req_status = _recompute_request_status(
                        int(req_row["quantity_required"]), new_alloc, int(req_row["quantity_fulfilled"])
                    )
                    cur.execute(
                        """
                        UPDATE shelter_requests
                        SET quantity_allocated = ?, status = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (new_alloc, new_req_status, now_ts, req_id),
                    )
                    record_audit(
                        cur,
                        "distribution",
                        existing["code"],
                        "distribution_cancelled_stock_released",
                        actor,
                        {"quantity_released": qty, "reason": reason or "Cancelled", "request_status_after": new_req_status},
                        created_at=now_ts,
                    )
                    message = f"Distribution {existing['code']} cancelled. +{qty} {existing['unit']} returned to available stock."

                updated = _fetch_distribution(cur, dist_id)
            return ok({"distribution": updated, "message": message})
        finally:
            conn.close()

    return error(404, f"Route not found: {method} {path}", code="ROUTE_NOT_FOUND")
