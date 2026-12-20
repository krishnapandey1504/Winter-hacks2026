"""AWS Lambda handler for inventory ledger and stock movements.

API Gateway routes:
  GET /api/inventory
  GET /api/inventory/movements
"""

from __future__ import annotations

from typing import Any

from core.db import get_connection, init_database, rows_to_list
from core.http import error, get_query_params, handle_options, ok


def lambda_handler(event: dict[str, Any], context: Any = None) -> dict[str, Any]:
    method = (event.get("httpMethod") or "GET").upper()
    path = (event.get("path") or "").rstrip("/") or "/"

    if method == "OPTIONS":
        return handle_options()

    init_database()

    if method == "GET" and path == "/api/inventory":
        qp = get_query_params(event)
        clauses = []
        params: list[Any] = []
        if qp.get("category"):
            clauses.append("it.category = ?")
            params.append(qp["category"].strip())
        if qp.get("q"):
            term = f"%{qp['q'].strip()}%"
            clauses.append("(it.name LIKE ? OR it.code LIKE ? OR it.category LIKE ?)")
            params.extend([term, term, term])
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""

        conn = get_connection()
        try:
            rows = conn.execute(
                f"""
                SELECT
                    it.code AS item_type_code,
                    it.name AS item_name,
                    it.unit,
                    it.category,
                    i.quantity_received,
                    i.quantity_reserved,
                    i.quantity_distributed,
                    i.quantity_available,
                    i.updated_at,
                    CASE WHEN i.quantity_received = (i.quantity_reserved + i.quantity_distributed + i.quantity_available)
                         THEN 1 ELSE 0 END AS ledger_balanced,
                    COALESCE((
                        SELECT SUM(sr.quantity_required - sr.quantity_allocated - sr.quantity_fulfilled)
                        FROM shelter_requests sr
                        WHERE sr.item_type_code = it.code
                          AND sr.status IN ('pending', 'partially_allocated')
                    ), 0) AS open_demand_units
                FROM inventory i
                JOIN item_types it ON it.code = i.item_type_code
                {where}
                ORDER BY it.sort_order ASC
                """,
                params,
            ).fetchall()
            items = rows_to_list(rows)
            totals = {
                "quantity_received": sum(int(r["quantity_received"]) for r in items),
                "quantity_reserved": sum(int(r["quantity_reserved"]) for r in items),
                "quantity_distributed": sum(int(r["quantity_distributed"]) for r in items),
                "quantity_available": sum(int(r["quantity_available"]) for r in items),
                "open_demand_units": sum(int(r["open_demand_units"]) for r in items),
                "all_balanced": all(bool(r["ledger_balanced"]) for r in items),
            }
            return ok({"items": items, "totals": totals})
        finally:
            conn.close()

    if method == "GET" and path == "/api/inventory/movements":
        qp = get_query_params(event)
        clauses = []
        params = []
        if qp.get("item_type_code"):
            clauses.append("m.item_type_code = ?")
            params.append(qp["item_type_code"].strip())
        if qp.get("movement_type"):
            clauses.append("m.movement_type = ?")
            params.append(qp["movement_type"].strip())
        try:
            limit = min(max(int(qp.get("limit", "60")), 1), 250)
        except ValueError:
            limit = 60

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        conn = get_connection()
        try:
            rows = conn.execute(
                f"""
                SELECT
                    m.id, m.item_type_code, it.name AS item_name, it.unit,
                    m.movement_type, m.quantity_delta, m.balance_available_after,
                    m.reference_type, m.reference_id, m.actor, m.note, m.created_at
                FROM inventory_movements m
                JOIN item_types it ON it.code = m.item_type_code
                {where}
                ORDER BY m.created_at DESC, m.id DESC
                LIMIT ?
                """,
                [*params, limit],
            ).fetchall()
            return ok({"movements": rows_to_list(rows), "count": len(rows)})
        finally:
            conn.close()

    return error(404, f"Route not found: {method} {path}", code="ROUTE_NOT_FOUND")
