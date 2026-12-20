"""AWS Lambda handler for shelter registry and relief demand requests.

API Gateway routes:
  GET   /api/shelters
  POST  /api/shelters
  GET   /api/shelters/{id}/requests
  POST  /api/shelters/{id}/requests
  GET   /api/requests
  PATCH /api/requests/{id}
"""

from __future__ import annotations

import re
from typing import Any

from core.db import get_connection, init_database, next_code, record_audit, row_to_dict, rows_to_list, utc_now_iso, write_transaction
from core.http import error, get_actor, get_path_param, get_query_params, handle_options, ok, parse_json_body
from core.validators import (
    VALID_SHELTER_STATUSES,
    VALID_URGENCIES,
    clean_int,
    clean_str,
    parse_positive_id,
    validate_phone,
)

SHELTER_REQS_RE = re.compile(r"^/api/shelters/([^/]+)/requests$")
REQ_DETAIL_RE = re.compile(r"^/api/requests/([^/]+)$")


def lambda_handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    method = (event.get("httpMethod") or "GET").upper()
    path = (event.get("path") or "").rstrip("/") or "/"

    if method == "OPTIONS":
        return handle_options()

    init_database()

    if method == "GET" and path == "/api/shelters":
        qp = get_query_params(event)
        clauses = []
        params: list[Any] = []
        if qp.get("status"):
            clauses.append("s.status = ?")
            params.append(qp["status"].strip())
        if qp.get("q"):
            term = f"%{qp['q'].strip()}%"
            clauses.append("(s.name LIKE ? OR s.locality LIKE ? OR s.code LIKE ?)")
            params.extend([term, term, term])
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""

        conn = get_connection()
        try:
            rows = conn.execute(
                f"""
                SELECT
                    s.id, s.code, s.name, s.locality, s.address,
                    s.contact_name, s.contact_phone, s.capacity, s.current_occupancy,
                    s.status, s.is_demo, s.created_at,
                    COALESCE(SUM(CASE WHEN sr.status != 'cancelled' THEN sr.quantity_required ELSE 0 END), 0) AS total_requested,
                    COALESCE(SUM(CASE WHEN sr.status != 'cancelled' THEN sr.quantity_allocated ELSE 0 END), 0) AS total_allocated,
                    COALESCE(SUM(CASE WHEN sr.status != 'cancelled' THEN sr.quantity_fulfilled ELSE 0 END), 0) AS total_fulfilled,
                    COALESCE(SUM(CASE WHEN sr.status IN ('pending', 'partially_allocated') THEN 1 ELSE 0 END), 0) AS open_request_count,
                    COALESCE(SUM(CASE WHEN sr.status IN ('pending', 'partially_allocated') AND sr.urgency = 'critical' THEN 1 ELSE 0 END), 0) AS critical_open_count
                FROM shelters s
                LEFT JOIN shelter_requests sr ON sr.shelter_id = s.id
                {where}
                GROUP BY s.id
                ORDER BY critical_open_count DESC, open_request_count DESC, s.code ASC
                """,
                params,
            ).fetchall()
            return ok({"shelters": rows_to_list(rows), "count": len(rows)})
        finally:
            conn.close()

    if method == "POST" and path == "/api/shelters":
        body, parse_err = parse_json_body(event)
        if parse_err:
            return parse_err
        assert body is not None

        name, err = clean_str(body, "name", max_len=120)
        if err:
            return error(400, err, code="VALIDATION_ERROR")
        locality, err = clean_str(body, "locality", max_len=100)
        if err:
            return error(400, err, code="VALIDATION_ERROR")
        address, err = clean_str(body, "address", max_len=200)
        if err:
            return error(400, err, code="VALIDATION_ERROR")
        contact_name, err = clean_str(body, "contact_name", max_len=100)
        if err:
            return error(400, err, code="VALIDATION_ERROR")
        contact_phone, err = clean_str(body, "contact_phone", max_len=40)
        if err:
            return error(400, err, code="VALIDATION_ERROR")
        assert contact_phone is not None
        p_err = validate_phone(contact_phone)
        if p_err:
            return error(400, p_err, code="VALIDATION_ERROR")

        capacity, err = clean_int(body, "capacity", min_value=5, max_value=5000)
        if err:
            return error(400, err, code="VALIDATION_ERROR")
        occupancy, err = clean_int(body, "current_occupancy", min_value=0, max_value=5000, required=False)
        if err:
            return error(400, err, code="VALIDATION_ERROR")
        status_val, err = clean_str(body, "status", required=False, max_len=30)
        if err:
            return error(400, err, code="VALIDATION_ERROR")
        st = status_val or "active"
        if st not in VALID_SHELTER_STATUSES:
            return error(400, "Invalid shelter status.", code="VALIDATION_ERROR")

        occ = occupancy if occupancy is not None else 0
        now_ts = utc_now_iso()
        actor = get_actor(event, "Coordinator")
        conn = get_connection()
        try:
            with write_transaction(conn) as cur:
                scode = next_code(cur, "shelters", "SHL")
                cur.execute(
                    """
                    INSERT INTO shelters (
                        code, name, locality, address, contact_name, contact_phone,
                        capacity, current_occupancy, status, is_demo, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
                    """,
                    (scode, name, locality, address, contact_name, contact_phone, capacity, occ, st, now_ts),
                )
                sid = int(cur.lastrowid)
                record_audit(
                    cur,
                    "shelter",
                    scode,
                    "shelter_registered",
                    actor,
                    {"name": name, "locality": locality, "capacity": capacity},
                    created_at=now_ts,
                )
                row = cur.execute("SELECT * FROM shelters WHERE id = ?", (sid,)).fetchone()
            return ok({"shelter": row_to_dict(row), "message": f"Shelter {scode} added."}, status_code=201)
        finally:
            conn.close()

    m_sreq = SHELTER_REQS_RE.match(path)
    if m_sreq:
        shelter_id = parse_positive_id(get_path_param(event, "id") or m_sreq.group(1))
        if shelter_id is None:
            return error(400, "Invalid shelter id.", code="INVALID_ID")

        if method == "GET":
            conn = get_connection()
            try:
                rows = conn.execute(
                    """
                    SELECT
                        sr.id, sr.code, sr.shelter_id, s.code AS shelter_code, s.name AS shelter_name,
                        s.locality, sr.item_type_code, it.name AS item_name, it.unit,
                        sr.quantity_required, sr.quantity_allocated, sr.quantity_fulfilled,
                        (sr.quantity_required - sr.quantity_allocated - sr.quantity_fulfilled) AS remaining_needed,
                        sr.urgency, sr.status, sr.notes, sr.is_demo, sr.created_at, sr.updated_at
                    FROM shelter_requests sr
                    JOIN shelters s ON s.id = sr.shelter_id
                    JOIN item_types it ON it.code = sr.item_type_code
                    WHERE sr.shelter_id = ?
                    ORDER BY
                        CASE sr.urgency WHEN 'critical' THEN 1 WHEN 'high' THEN 2 WHEN 'medium' THEN 3 ELSE 4 END ASC,
                        sr.created_at ASC, sr.id ASC
                    """,
                    (shelter_id,),
                ).fetchall()
                return ok({"requests": rows_to_list(rows), "count": len(rows)})
            finally:
                conn.close()

        if method == "POST":
            body, parse_err = parse_json_body(event)
            if parse_err:
                return parse_err
            assert body is not None

            item_type_code, err = clean_str(body, "item_type_code", max_len=40)
            if err:
                return error(400, err, code="VALIDATION_ERROR")
            qty, err = clean_int(body, "quantity_required", min_value=1, max_value=5000)
            if err:
                return error(400, err, code="VALIDATION_ERROR")
            urgency, err = clean_str(body, "urgency", max_len=20)
            if err:
                return error(400, err, code="VALIDATION_ERROR")
            assert urgency is not None
            urgency = urgency.lower()
            if urgency not in VALID_URGENCIES:
                return error(400, "Urgency must be one of: critical, high, medium, low.", code="VALIDATION_ERROR")
            notes, err = clean_str(body, "notes", required=False, max_len=400)
            if err:
                return error(400, err, code="VALIDATION_ERROR")

            actor = get_actor(event, "Coordinator")
            now_ts = utc_now_iso()
            conn = get_connection()
            try:
                with write_transaction(conn) as cur:
                    shelter = cur.execute("SELECT id, code, name FROM shelters WHERE id = ?", (shelter_id,)).fetchone()
                    if not shelter:
                        return error(404, "Shelter not found.", code="SHELTER_NOT_FOUND")
                    item = cur.execute("SELECT code, name FROM item_types WHERE code = ?", (item_type_code,)).fetchone()
                    if not item:
                        return error(400, f"Unknown item_type_code '{item_type_code}'.", code="INVALID_ITEM_TYPE")

                    rcode = next_code(cur, "shelter_requests", "REQ")
                    cur.execute(
                        """
                        INSERT INTO shelter_requests (
                            code, shelter_id, item_type_code, quantity_required,
                            quantity_allocated, quantity_fulfilled, urgency, status,
                            notes, is_demo, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, 0, 0, ?, 'pending', ?, 0, ?, ?)
                        """,
                        (rcode, shelter_id, item_type_code, qty, urgency, notes or "", now_ts, now_ts),
                    )
                    rid = int(cur.lastrowid)
                    record_audit(
                        cur,
                        "shelter_request",
                        rcode,
                        "request_created",
                        actor,
                        {
                            "shelter_code": shelter["code"],
                            "item_type_code": item_type_code,
                            "quantity_required": qty,
                            "urgency": urgency,
                        },
                        created_at=now_ts,
                    )
                    row = cur.execute(
                        """
                        SELECT
                            sr.id, sr.code, sr.shelter_id, s.code AS shelter_code, s.name AS shelter_name,
                            s.locality, sr.item_type_code, it.name AS item_name, it.unit,
                            sr.quantity_required, sr.quantity_allocated, sr.quantity_fulfilled,
                            (sr.quantity_required - sr.quantity_allocated - sr.quantity_fulfilled) AS remaining_needed,
                            sr.urgency, sr.status, sr.notes, sr.is_demo, sr.created_at, sr.updated_at
                        FROM shelter_requests sr
                        JOIN shelters s ON s.id = sr.shelter_id
                        JOIN item_types it ON it.code = sr.item_type_code
                        WHERE sr.id = ?
                        """,
                        (rid,),
                    ).fetchone()
                return ok({"request": row_to_dict(row), "message": f"Request {rcode} logged for {shelter['name']}."}, status_code=201)
            finally:
                conn.close()

    if method == "GET" and path == "/api/requests":
        qp = get_query_params(event)
        clauses = []
        params: list[Any] = []
        if qp.get("urgency"):
            clauses.append("sr.urgency = ?")
            params.append(qp["urgency"].strip().lower())
        if qp.get("status"):
            clauses.append("sr.status = ?")
            params.append(qp["status"].strip().lower())
        if qp.get("shelter_id"):
            sid = parse_positive_id(qp["shelter_id"])
            if sid is not None:
                clauses.append("sr.shelter_id = ?")
                params.append(sid)
        if qp.get("item_type_code"):
            clauses.append("sr.item_type_code = ?")
            params.append(qp["item_type_code"].strip())
        if qp.get("q"):
            term = f"%{qp['q'].strip()}%"
            clauses.append("(sr.code LIKE ? OR s.name LIKE ? OR s.locality LIKE ? OR it.name LIKE ?)")
            params.extend([term, term, term, term])
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""

        conn = get_connection()
        try:
            rows = conn.execute(
                f"""
                SELECT
                    sr.id, sr.code, sr.shelter_id, s.code AS shelter_code, s.name AS shelter_name,
                    s.locality, sr.item_type_code, it.name AS item_name, it.unit,
                    sr.quantity_required, sr.quantity_allocated, sr.quantity_fulfilled,
                    (sr.quantity_required - sr.quantity_allocated - sr.quantity_fulfilled) AS remaining_needed,
                    sr.urgency, sr.status, sr.notes, sr.is_demo, sr.created_at, sr.updated_at
                FROM shelter_requests sr
                JOIN shelters s ON s.id = sr.shelter_id
                JOIN item_types it ON it.code = sr.item_type_code
                {where}
                ORDER BY
                    CASE sr.status WHEN 'pending' THEN 1 WHEN 'partially_allocated' THEN 2 WHEN 'allocated' THEN 3 WHEN 'fulfilled' THEN 4 ELSE 5 END ASC,
                    CASE sr.urgency WHEN 'critical' THEN 1 WHEN 'high' THEN 2 WHEN 'medium' THEN 3 ELSE 4 END ASC,
                    sr.created_at ASC, sr.id ASC
                """,
                params,
            ).fetchall()
            return ok({"requests": rows_to_list(rows), "count": len(rows)})
        finally:
            conn.close()

    m_req = REQ_DETAIL_RE.match(path)
    if method == "PATCH" and m_req:
        req_id = parse_positive_id(get_path_param(event, "id") or m_req.group(1))
        if req_id is None:
            return error(400, "Invalid request id.", code="INVALID_ID")
        body, parse_err = parse_json_body(event)
        if parse_err:
            return parse_err
        assert body is not None

        actor = get_actor(event, "Coordinator")
        now_ts = utc_now_iso()
        conn = get_connection()
        try:
            with write_transaction(conn) as cur:
                existing = cur.execute("SELECT * FROM shelter_requests WHERE id = ?", (req_id,)).fetchone()
                if not existing:
                    return error(404, "Shelter request not found.", code="NOT_FOUND")

                changes: dict[str, Any] = {}
                new_urgency = existing["urgency"]
                new_status = existing["status"]

                if "urgency" in body:
                    u = str(body["urgency"]).strip().lower()
                    if u not in VALID_URGENCIES:
                        return error(400, "Invalid urgency value.", code="VALIDATION_ERROR")
                    if u != existing["urgency"]:
                        changes["urgency"] = {"from": existing["urgency"], "to": u}
                        new_urgency = u

                if body.get("status") == "cancelled":
                    if existing["quantity_allocated"] > 0 or existing["quantity_fulfilled"] > 0:
                        return error(
                            409,
                            "Cannot cancel a request that already has allocated or fulfilled stock. Cancel pending distributions first.",
                            code="REQUEST_HAS_ALLOCATIONS",
                        )
                    new_status = "cancelled"
                    changes["status"] = {"from": existing["status"], "to": "cancelled"}

                if not changes:
                    return error(400, "No valid updates supplied.", code="NO_CHANGES")

                cur.execute(
                    "UPDATE shelter_requests SET urgency = ?, status = ?, updated_at = ? WHERE id = ?",
                    (new_urgency, new_status, now_ts, req_id),
                )
                record_audit(
                    cur,
                    "shelter_request",
                    existing["code"],
                    "request_updated",
                    actor,
                    changes,
                    created_at=now_ts,
                )
                updated = cur.execute(
                    """
                    SELECT
                        sr.id, sr.code, sr.shelter_id, s.code AS shelter_code, s.name AS shelter_name,
                        s.locality, sr.item_type_code, it.name AS item_name, it.unit,
                        sr.quantity_required, sr.quantity_allocated, sr.quantity_fulfilled,
                        (sr.quantity_required - sr.quantity_allocated - sr.quantity_fulfilled) AS remaining_needed,
                        sr.urgency, sr.status, sr.notes, sr.is_demo, sr.created_at, sr.updated_at
                    FROM shelter_requests sr
                    JOIN shelters s ON s.id = sr.shelter_id
                    JOIN item_types it ON it.code = sr.item_type_code
                    WHERE sr.id = ?
                    """,
                    (req_id,),
                ).fetchone()
            return ok({"request": row_to_dict(updated), "message": f"Request {existing['code']} updated."})
        finally:
            conn.close()

    return error(404, f"Route not found: {method} {path}", code="ROUTE_NOT_FOUND")
