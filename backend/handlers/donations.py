"""AWS Lambda handler for donation registration and listing.

API Gateway routes:
  GET  /api/donations
  POST /api/donations
  GET  /api/donations/{id}
"""

from __future__ import annotations

import re
from typing import Any

from core.db import get_connection, init_database, next_code, record_audit, row_to_dict, rows_to_list, utc_now_iso, write_transaction
from core.http import error, get_actor, get_path_param, get_query_params, handle_options, ok, parse_json_body
from core.validators import clean_int, clean_str, parse_positive_id, validate_contact

DETAIL_RE = re.compile(r"^/api/donations/([^/]+)$")


def lambda_handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    method = (event.get("httpMethod") or "GET").upper()
    path = (event.get("path") or "").rstrip("/") or "/"

    if method == "OPTIONS":
        return handle_options()

    init_database()

    if method == "GET" and path == "/api/donations":
        qp = get_query_params(event)
        clauses = []
        params: list[Any] = []

        if qp.get("status"):
            clauses.append("d.status = ?")
            params.append(qp["status"].strip())
        if qp.get("item_type_code"):
            clauses.append("d.item_type_code = ?")
            params.append(qp["item_type_code"].strip())
        if qp.get("q"):
            term = f"%{qp['q'].strip()}%"
            clauses.append("(d.donor_name LIKE ? OR d.locality LIKE ? OR d.code LIKE ? OR it.name LIKE ?)")
            params.extend([term, term, term, term])

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        conn = get_connection()
        try:
            rows = conn.execute(
                f"""
                SELECT
                    d.id, d.code, d.donor_name, d.contact, d.locality,
                    d.item_type_code, it.name AS item_name, it.unit,
                    d.quantity, d.pickup_window, d.notes, d.status,
                    d.is_demo, d.created_at, d.updated_at,
                    t.id AS task_id, t.code AS task_code, t.status AS task_status,
                    v.name AS volunteer_name
                FROM donations d
                JOIN item_types it ON it.code = d.item_type_code
                LEFT JOIN pickup_tasks t ON t.donation_id = d.id
                LEFT JOIN volunteers v ON v.id = t.assigned_volunteer_id
                {where}
                ORDER BY d.created_at DESC, d.id DESC
                """,
                params,
            ).fetchall()
            return ok({"donations": rows_to_list(rows), "count": len(rows)})
        finally:
            conn.close()

    if method == "POST" and path == "/api/donations":
        body, parse_err = parse_json_body(event)
        if parse_err:
            return parse_err
        assert body is not None

        donor_name, err = clean_str(body, "donor_name", max_len=120)
        if err:
            return error(400, err, code="VALIDATION_ERROR")
        contact, err = clean_str(body, "contact", max_len=120)
        if err:
            return error(400, err, code="VALIDATION_ERROR")
        assert contact is not None
        contact_err = validate_contact(contact)
        if contact_err:
            return error(400, contact_err, code="VALIDATION_ERROR")

        locality, err = clean_str(body, "locality", max_len=120)
        if err:
            return error(400, err, code="VALIDATION_ERROR")
        item_type_code, err = clean_str(body, "item_type_code", max_len=40)
        if err:
            return error(400, err, code="VALIDATION_ERROR")
        quantity, err = clean_int(body, "quantity", min_value=1, max_value=5000)
        if err:
            return error(400, err, code="VALIDATION_ERROR")
        pickup_window, err = clean_str(body, "pickup_window", max_len=120)
        if err:
            return error(400, err, code="VALIDATION_ERROR")
        notes, err = clean_str(body, "notes", required=False, max_len=500)
        if err:
            return error(400, err, code="VALIDATION_ERROR")

        actor = get_actor(event, str(donor_name))
        now_ts = utc_now_iso()

        conn = get_connection()
        try:
            with write_transaction(conn) as cur:
                item = cur.execute(
                    "SELECT code, name, unit FROM item_types WHERE code = ?",
                    (item_type_code,),
                ).fetchone()
                if not item:
                    return error(400, f"Unknown item_type_code '{item_type_code}'.", code="INVALID_ITEM_TYPE")

                d_code = next_code(cur, "donations", "DON")
                cur.execute(
                    """
                    INSERT INTO donations (
                        code, donor_name, contact, locality, item_type_code,
                        quantity, pickup_window, notes, status, is_demo, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending_pickup', 0, ?, ?)
                    """,
                    (
                        d_code,
                        donor_name,
                        contact,
                        locality,
                        item_type_code,
                        quantity,
                        pickup_window,
                        notes or "",
                        now_ts,
                        now_ts,
                    ),
                )
                don_id = int(cur.lastrowid)

                # Atomically create an open volunteer pickup task linked to this donation
                t_code = next_code(cur, "pickup_tasks", "TSK")
                cur.execute(
                    """
                    INSERT INTO pickup_tasks (
                        code, donation_id, assigned_volunteer_id, status,
                        version, notes, is_demo, created_at, updated_at
                    ) VALUES (?, ?, NULL, 'available', 1, ?, 0, ?, ?)
                    """,
                    (t_code, don_id, notes or "", now_ts, now_ts),
                )
                task_id = int(cur.lastrowid)

                record_audit(
                    cur,
                    "donation",
                    d_code,
                    "donation_registered",
                    actor,
                    {
                        "donor_name": donor_name,
                        "locality": locality,
                        "item_type_code": item_type_code,
                        "quantity": quantity,
                        "task_code": t_code,
                    },
                    created_at=now_ts,
                )

                donation_row = cur.execute(
                    """
                    SELECT
                        d.id, d.code, d.donor_name, d.contact, d.locality,
                        d.item_type_code, it.name AS item_name, it.unit,
                        d.quantity, d.pickup_window, d.notes, d.status,
                        d.is_demo, d.created_at, d.updated_at,
                        t.id AS task_id, t.code AS task_code, t.status AS task_status
                    FROM donations d
                    JOIN item_types it ON it.code = d.item_type_code
                    JOIN pickup_tasks t ON t.donation_id = d.id
                    WHERE d.id = ?
                    """,
                    (don_id,),
                ).fetchone()

            return ok(
                {
                    "donation": row_to_dict(donation_row),
                    "pickup_task": {
                        "id": task_id,
                        "code": t_code,
                        "status": "available",
                    },
                    "message": f"Donation {d_code} registered. Pickup task {t_code} is now open for volunteers.",
                },
                status_code=201,
            )
        finally:
            conn.close()

    m = DETAIL_RE.match(path)
    if method == "GET" and m:
        raw_id = get_path_param(event, "id") or m.group(1)
        don_id = parse_positive_id(raw_id)
        if don_id is None:
            return error(400, "Invalid donation id.", code="INVALID_ID")

        conn = get_connection()
        try:
            row = conn.execute(
                """
                SELECT
                    d.id, d.code, d.donor_name, d.contact, d.locality,
                    d.item_type_code, it.name AS item_name, it.unit,
                    d.quantity, d.pickup_window, d.notes, d.status,
                    d.is_demo, d.created_at, d.updated_at,
                    t.id AS task_id, t.code AS task_code, t.status AS task_status,
                    v.name AS volunteer_name, v.code AS volunteer_code
                FROM donations d
                JOIN item_types it ON it.code = d.item_type_code
                LEFT JOIN pickup_tasks t ON t.donation_id = d.id
                LEFT JOIN volunteers v ON v.id = t.assigned_volunteer_id
                WHERE d.id = ?
                """,
                (don_id,),
            ).fetchone()
            if not row:
                return error(404, "Donation not found.", code="NOT_FOUND")
            return ok({"donation": row_to_dict(row)})
        finally:
            conn.close()

    return error(404, f"Route not found: {method} {path}", code="ROUTE_NOT_FOUND")
