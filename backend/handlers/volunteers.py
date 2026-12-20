"""AWS Lambda handler for volunteers and atomic pickup task lifecycle.

API Gateway routes:
  GET   /api/volunteers
  POST  /api/volunteers
  GET   /api/tasks
  GET   /api/tasks/{id}
  POST  /api/tasks/{id}/claim
  PATCH /api/tasks/{id}/status

Duplicate claim protection:
  Uses SQLite `BEGIN IMMEDIATE` write lock combined with a conditional UPDATE:
    WHERE id = ? AND status = 'available' AND assigned_volunteer_id IS NULL
  Guarantees at most one concurrent caller receives 200 OK; all others get 409 Conflict.
"""

from __future__ import annotations

import json
import re
from typing import Any

from core.db import get_connection, init_database, next_code, record_audit, row_to_dict, rows_to_list, utc_now_iso, write_transaction
from core.http import error, get_actor, get_path_param, get_query_params, handle_options, ok, parse_json_body
from core.validators import (
    VALID_TASK_TRANSITIONS,
    clean_str,
    parse_positive_id,
    validate_email_optional,
    validate_phone,
)

TASK_DETAIL_RE = re.compile(r"^/api/tasks/([^/]+)$")
TASK_CLAIM_RE = re.compile(r"^/api/tasks/([^/]+)/claim$")
TASK_STATUS_RE = re.compile(r"^/api/tasks/([^/]+)/status$")


def _fetch_task_detail(conn_or_cur: Any, task_id: int) -> dict[str, Any] | None:
    row = conn_or_cur.execute(
        """
        SELECT
            t.id, t.code, t.donation_id, t.assigned_volunteer_id, t.status,
            t.claimed_at, t.picked_up_at, t.delivered_at, t.version, t.notes,
            t.is_demo, t.created_at, t.updated_at,
            d.code AS donation_code, d.donor_name, d.contact AS donor_contact,
            d.locality, d.item_type_code, it.name AS item_name, it.unit,
            d.quantity, d.pickup_window, d.status AS donation_status,
            v.code AS volunteer_code, v.name AS volunteer_name, v.phone AS volunteer_phone,
            v.vehicle_type AS volunteer_vehicle
        FROM pickup_tasks t
        JOIN donations d ON d.id = t.donation_id
        JOIN item_types it ON it.code = d.item_type_code
        LEFT JOIN volunteers v ON v.id = t.assigned_volunteer_id
        WHERE t.id = ?
        """,
        (task_id,),
    ).fetchone()
    return row_to_dict(row)


def lambda_handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    method = (event.get("httpMethod") or "GET").upper()
    path = (event.get("path") or "").rstrip("/") or "/"

    if method == "OPTIONS":
        return handle_options()

    init_database()

    if method == "GET" and path == "/api/volunteers":
        conn = get_connection()
        try:
            rows = conn.execute(
                """
                SELECT
                    v.id, v.code, v.name, v.phone, v.email, v.locality,
                    v.vehicle_type, v.availability_status, v.is_demo, v.created_at,
                    COALESCE(SUM(CASE WHEN t.status IN ('claimed', 'picked_up') THEN 1 ELSE 0 END), 0) AS active_tasks,
                    COALESCE(SUM(CASE WHEN t.status = 'delivered_to_depot' THEN 1 ELSE 0 END), 0) AS completed_tasks
                FROM volunteers v
                LEFT JOIN pickup_tasks t ON t.assigned_volunteer_id = v.id
                GROUP BY v.id
                ORDER BY v.is_demo ASC, v.created_at DESC, v.id ASC
                """
            ).fetchall()
            return ok({"volunteers": rows_to_list(rows), "count": len(rows)})
        finally:
            conn.close()

    if method == "POST" and path == "/api/volunteers":
        body, parse_err = parse_json_body(event)
        if parse_err:
            return parse_err
        assert body is not None

        name, err = clean_str(body, "name", max_len=100)
        if err:
            return error(400, err, code="VALIDATION_ERROR")
        phone, err = clean_str(body, "phone", max_len=40)
        if err:
            return error(400, err, code="VALIDATION_ERROR")
        assert phone is not None
        phone_err = validate_phone(phone)
        if phone_err:
            return error(400, phone_err, code="VALIDATION_ERROR")

        email, err = clean_str(body, "email", required=False, max_len=120)
        if err:
            return error(400, err, code="VALIDATION_ERROR")
        email_err = validate_email_optional(email or "")
        if email_err:
            return error(400, email_err, code="VALIDATION_ERROR")

        locality, err = clean_str(body, "locality", max_len=100)
        if err:
            return error(400, err, code="VALIDATION_ERROR")
        vehicle_type, err = clean_str(body, "vehicle_type", required=False, max_len=60)
        if err:
            return error(400, err, code="VALIDATION_ERROR")

        now_ts = utc_now_iso()
        actor = get_actor(event, str(name))
        conn = get_connection()
        try:
            with write_transaction(conn) as cur:
                v_code = next_code(cur, "volunteers", "VOL")
                cur.execute(
                    """
                    INSERT INTO volunteers (
                        code, name, phone, email, locality, vehicle_type,
                        availability_status, is_demo, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, 'active', 0, ?)
                    """,
                    (v_code, name, phone, email or "", locality, vehicle_type or "Hatchback", now_ts),
                )
                vol_id = int(cur.lastrowid)
                record_audit(
                    cur,
                    "volunteer",
                    v_code,
                    "volunteer_registered",
                    actor,
                    {"name": name, "locality": locality, "vehicle_type": vehicle_type or "Hatchback"},
                    created_at=now_ts,
                )
                row = cur.execute("SELECT * FROM volunteers WHERE id = ?", (vol_id,)).fetchone()
            return ok({"volunteer": row_to_dict(row)}, status_code=201)
        finally:
            conn.close()

    if method == "GET" and path == "/api/tasks":
        qp = get_query_params(event)
        clauses = []
        params: list[Any] = []

        if qp.get("status"):
            statuses = [s.strip() for s in qp["status"].split(",") if s.strip()]
            if statuses:
                placeholders = ",".join("?" for _ in statuses)
                clauses.append(f"t.status IN ({placeholders})")
                params.extend(statuses)
        if qp.get("volunteer_id"):
            vid = parse_positive_id(qp["volunteer_id"])
            if vid is None:
                return error(400, "Invalid volunteer_id filter.", code="INVALID_ID")
            clauses.append("t.assigned_volunteer_id = ?")
            params.append(vid)
        if qp.get("locality"):
            clauses.append("d.locality LIKE ?")
            params.append(f"%{qp['locality'].strip()}%")
        if qp.get("item_type_code"):
            clauses.append("d.item_type_code = ?")
            params.append(qp["item_type_code"].strip())
        if qp.get("q"):
            term = f"%{qp['q'].strip()}%"
            clauses.append("(t.code LIKE ? OR d.code LIKE ? OR d.donor_name LIKE ? OR d.locality LIKE ? OR it.name LIKE ?)")
            params.extend([term, term, term, term, term])

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        conn = get_connection()
        try:
            rows = conn.execute(
                f"""
                SELECT
                    t.id, t.code, t.donation_id, t.assigned_volunteer_id, t.status,
                    t.claimed_at, t.picked_up_at, t.delivered_at, t.version, t.notes,
                    t.is_demo, t.created_at, t.updated_at,
                    d.code AS donation_code, d.donor_name, d.contact AS donor_contact,
                    d.locality, d.item_type_code, it.name AS item_name, it.unit,
                    d.quantity, d.pickup_window, d.status AS donation_status,
                    v.code AS volunteer_code, v.name AS volunteer_name, v.phone AS volunteer_phone,
                    v.vehicle_type AS volunteer_vehicle
                FROM pickup_tasks t
                JOIN donations d ON d.id = t.donation_id
                JOIN item_types it ON it.code = d.item_type_code
                LEFT JOIN volunteers v ON v.id = t.assigned_volunteer_id
                {where}
                ORDER BY
                    CASE t.status WHEN 'available' THEN 1 WHEN 'claimed' THEN 2 WHEN 'picked_up' THEN 3 WHEN 'delivered_to_depot' THEN 4 ELSE 5 END ASC,
                    t.created_at DESC,
                    t.id DESC
                """,
                params,
            ).fetchall()
            return ok({"tasks": rows_to_list(rows), "count": len(rows)})
        finally:
            conn.close()

    m_claim = TASK_CLAIM_RE.match(path)
    if method == "POST" and m_claim:
        task_id = parse_positive_id(get_path_param(event, "id") or m_claim.group(1))
        if task_id is None:
            return error(400, "Invalid task id.", code="INVALID_ID")

        body, parse_err = parse_json_body(event)
        if parse_err:
            return parse_err
        assert body is not None

        volunteer_id = parse_positive_id(str(body.get("volunteer_id", "")))
        if volunteer_id is None:
            return error(400, "'volunteer_id' must be a valid positive integer.", code="VALIDATION_ERROR")

        now_ts = utc_now_iso()
        conn = get_connection()
        try:
            with write_transaction(conn) as cur:
                vol = cur.execute("SELECT id, code, name FROM volunteers WHERE id = ?", (volunteer_id,)).fetchone()
                if not vol:
                    return error(404, "Volunteer profile not found.", code="VOLUNTEER_NOT_FOUND")

                # Atomic conditional claim under BEGIN IMMEDIATE write lock
                cur.execute(
                    """
                    UPDATE pickup_tasks
                    SET assigned_volunteer_id = ?,
                        status = 'claimed',
                        claimed_at = ?,
                        version = version + 1,
                        updated_at = ?
                    WHERE id = ?
                      AND status = 'available'
                      AND assigned_volunteer_id IS NULL
                    """,
                    (volunteer_id, now_ts, now_ts, task_id),
                )

                if cur.rowcount == 0:
                    existing = _fetch_task_detail(cur, task_id)
                    if not existing:
                        return error(404, "Pickup task not found.", code="TASK_NOT_FOUND")
                    return error(
                        409,
                        f"Task {existing['code']} is no longer available (status: {existing['status']}). Duplicate assignment blocked.",
                        code="TASK_ALREADY_CLAIMED",
                        details={
                            "task_code": existing["code"],
                            "current_status": existing["status"],
                            "assigned_volunteer_name": existing["volunteer_name"],
                            "claimed_at": existing["claimed_at"],
                        },
                    )

                task = _fetch_task_detail(cur, task_id)
                assert task is not None
                cur.execute(
                    "UPDATE donations SET status = 'assigned', updated_at = ? WHERE id = ?",
                    (now_ts, int(task["donation_id"])),
                )
                cur.execute(
                    "UPDATE volunteers SET availability_status = 'on_route' WHERE id = ?",
                    (volunteer_id,),
                )
                record_audit(
                    cur,
                    "pickup_task",
                    task["code"],
                    "task_claimed",
                    vol["name"],
                    {
                        "volunteer_code": vol["code"],
                        "donation_code": task["donation_code"],
                        "atomic_version": task["version"],
                    },
                    created_at=now_ts,
                )
                task = _fetch_task_detail(cur, task_id)

            return ok({"task": task, "message": f"Task {task['code']} claimed atomically by {vol['name']}."})
        finally:
            conn.close()

    m_status = TASK_STATUS_RE.match(path)
    if method == "PATCH" and m_status:
        task_id = parse_positive_id(get_path_param(event, "id") or m_status.group(1))
        if task_id is None:
            return error(400, "Invalid task id.", code="INVALID_ID")

        body, parse_err = parse_json_body(event)
        if parse_err:
            return parse_err
        assert body is not None

        new_status, err = clean_str(body, "status", max_len=40)
        if err:
            return error(400, err, code="VALIDATION_ERROR")
        note, err = clean_str(body, "note", required=False, max_len=300)
        if err:
            return error(400, err, code="VALIDATION_ERROR")

        assert new_status is not None
        now_ts = utc_now_iso()
        actor = get_actor(event, "Volunteer")

        conn = get_connection()
        try:
            with write_transaction(conn) as cur:
                existing = _fetch_task_detail(cur, task_id)
                if not existing:
                    return error(404, "Pickup task not found.", code="TASK_NOT_FOUND")

                current_status = existing["status"]
                allowed_next = VALID_TASK_TRANSITIONS.get(current_status, set())
                if new_status not in allowed_next:
                    return error(
                        400,
                        f"Cannot transition task {existing['code']} from '{current_status}' to '{new_status}'.",
                        code="INVALID_TRANSITION",
                    )

                # Guard volunteer ownership when volunteer_id is provided
                req_vol_id = body.get("volunteer_id")
                if req_vol_id is not None and str(req_vol_id).strip() != "":
                    vid = parse_positive_id(str(req_vol_id))
                    if vid != existing["assigned_volunteer_id"]:
                        return error(
                            403,
                            "Only the assigned volunteer can update this pickup task.",
                            code="NOT_TASK_OWNER",
                        )

                if new_status == "picked_up":
                    cur.execute(
                        """
                        UPDATE pickup_tasks
                        SET status = 'picked_up', picked_up_at = ?, version = version + 1, updated_at = ?
                        WHERE id = ? AND status = 'claimed'
                        """,
                        (now_ts, now_ts, task_id),
                    )
                    cur.execute(
                        "UPDATE donations SET status = 'picked_up', updated_at = ? WHERE id = ?",
                        (now_ts, int(existing["donation_id"])),
                    )
                    actor_name = existing["volunteer_name"] or actor
                    record_audit(
                        cur,
                        "pickup_task",
                        existing["code"],
                        "status_updated",
                        actor_name,
                        {"from": current_status, "to": "picked_up", "note": note or ""},
                        created_at=now_ts,
                    )
                    message = f"Task {existing['code']} marked picked up from donor."

                elif new_status == "cancelled":
                    # Release task back to available pool cleanly
                    prev_vol_id = existing["assigned_volunteer_id"]
                    cur.execute(
                        """
                        UPDATE pickup_tasks
                        SET status = 'available', assigned_volunteer_id = NULL,
                            claimed_at = NULL, version = version + 1, updated_at = ?
                        WHERE id = ? AND status = 'claimed'
                        """,
                        (now_ts, task_id),
                    )
                    cur.execute(
                        "UPDATE donations SET status = 'pending_pickup', updated_at = ? WHERE id = ?",
                        (now_ts, int(existing["donation_id"])),
                    )
                    if prev_vol_id:
                        remaining = cur.execute(
                            "SELECT COUNT(*) AS c FROM pickup_tasks WHERE assigned_volunteer_id = ? AND status IN ('claimed', 'picked_up')",
                            (prev_vol_id,),
                        ).fetchone()["c"]
                        if remaining == 0:
                            cur.execute(
                                "UPDATE volunteers SET availability_status = 'active' WHERE id = ?",
                                (prev_vol_id,),
                            )
                    record_audit(
                        cur,
                        "pickup_task",
                        existing["code"],
                        "claim_released",
                        existing["volunteer_name"] or actor,
                        {"from": current_status, "to": "available", "note": note or ""},
                        created_at=now_ts,
                    )
                    message = f"Task {existing['code']} released back to available pickup pool."

                elif new_status == "delivered_to_depot":
                    # Atomically intake donated units into depot inventory!
                    qty = int(existing["quantity"])
                    item_code = existing["item_type_code"]

                    cur.execute(
                        """
                        UPDATE pickup_tasks
                        SET status = 'delivered_to_depot', delivered_at = ?, version = version + 1, updated_at = ?
                        WHERE id = ? AND status = 'picked_up'
                        """,
                        (now_ts, now_ts, task_id),
                    )
                    cur.execute(
                        "UPDATE donations SET status = 'received', updated_at = ? WHERE id = ?",
                        (now_ts, int(existing["donation_id"])),
                    )

                    cur.execute(
                        """
                        UPDATE inventory
                        SET quantity_received = quantity_received + ?,
                            quantity_available = quantity_available + ?,
                            updated_at = ?
                        WHERE item_type_code = ?
                        """,
                        (qty, qty, now_ts, item_code),
                    )
                    inv_after = cur.execute(
                        "SELECT quantity_available FROM inventory WHERE item_type_code = ?",
                        (item_code,),
                    ).fetchone()["quantity_available"]

                    actor_name = existing["volunteer_name"] or actor
                    cur.execute(
                        """
                        INSERT INTO inventory_movements (
                            item_type_code, movement_type, quantity_delta, balance_available_after,
                            reference_type, reference_id, actor, note, created_at
                        ) VALUES (?, 'intake', ?, ?, 'pickup_task', ?, ?, ?, ?)
                        """,
                        (
                            item_code,
                            qty,
                            int(inv_after),
                            existing["code"],
                            actor_name,
                            note or f"Depot intake from {existing['donor_name']}",
                            now_ts,
                        ),
                    )

                    # Free volunteer status if no remaining active tasks
                    if existing["assigned_volunteer_id"]:
                        remaining = cur.execute(
                            "SELECT COUNT(*) AS c FROM pickup_tasks WHERE assigned_volunteer_id = ? AND status IN ('claimed', 'picked_up')",
                            (existing["assigned_volunteer_id"],),
                        ).fetchone()["c"]
                        if remaining == 0:
                            cur.execute(
                                "UPDATE volunteers SET availability_status = 'active' WHERE id = ?",
                                (existing["assigned_volunteer_id"],),
                            )

                    record_audit(
                        cur,
                        "pickup_task",
                        existing["code"],
                        "depot_intake_completed",
                        actor_name,
                        {
                            "item_type_code": item_code,
                            "quantity_added": qty,
                            "inventory_available_after": int(inv_after),
                            "donation_code": existing["donation_code"],
                        },
                        created_at=now_ts,
                    )
                    message = f"Task {existing['code']} delivered. +{qty} {existing['unit']} added to depot inventory."

                updated = _fetch_task_detail(cur, task_id)
            return ok({"task": updated, "message": message})
        finally:
            conn.close()

    m_detail = TASK_DETAIL_RE.match(path)
    if method == "GET" and m_detail:
        task_id = parse_positive_id(get_path_param(event, "id") or m_detail.group(1))
        if task_id is None:
            return error(400, "Invalid task id.", code="INVALID_ID")
        conn = get_connection()
        try:
            task = _fetch_task_detail(conn, task_id)
            if not task:
                return error(404, "Pickup task not found.", code="TASK_NOT_FOUND")
            audit_rows = conn.execute(
                """
                SELECT id, action, actor, details_json, created_at
                FROM audit_logs
                WHERE entity_type = 'pickup_task' AND entity_id = ?
                ORDER BY created_at DESC, id DESC
                """,
                (task["code"],),
            ).fetchall()
            history = []
            for r in audit_rows:
                try:
                    d = json.loads(r["details_json"])
                except json.JSONDecodeError:
                    d = {}
                history.append(
                    {
                        "id": int(r["id"]),
                        "action": r["action"],
                        "actor": r["actor"],
                        "details": d,
                        "created_at": r["created_at"],
                    }
                )
            return ok({"task": task, "history": history})
        finally:
            conn.close()

    return error(404, f"Route not found: {method} {path}", code="ROUTE_NOT_FOUND")
