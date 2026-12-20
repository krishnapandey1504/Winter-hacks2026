"""Deterministic Relief Allocation Engine for BlanketRun.

Exact 8-step algorithm (zero randomness, fully reproducible):
  1. Read open shelter demand (`pending` or `partially_allocated`).
  2. Rank deterministically: urgency_rank ASC (critical=1, high=2, medium=3, low=4),
     then created_at ASC (FIFO within urgency), then id ASC (strict tie-breaker).
  3. Check current available inventory per item type.
  4. Allocate min(remaining_needed, available_stock) without ever exceeding stock.
  5. Reserve allocated inventory (`available -= alloc`, `reserved += alloc`).
  6. Create distribution records (`status = 'allocated'`) and update request progress.
  7. Inventory transitions from `reserved` -> `distributed` upon verified Proof of Delivery.
  8. Record immutable allocation_run, inventory_movements, and audit_logs history.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from core.db import URGENCY_RANK, next_code, record_audit, utc_now_iso, write_transaction


def _compute_plan(conn: sqlite3.Connection) -> dict[str, Any]:
    """Pure read-only deterministic allocation simulation."""
    rows = conn.execute(
        """
        SELECT
            sr.id,
            sr.code,
            sr.shelter_id,
            s.code AS shelter_code,
            s.name AS shelter_name,
            s.locality AS shelter_locality,
            sr.item_type_code,
            it.name AS item_name,
            it.unit,
            sr.quantity_required,
            sr.quantity_allocated,
            sr.quantity_fulfilled,
            sr.urgency,
            sr.status,
            sr.created_at
        FROM shelter_requests sr
        JOIN shelters s ON s.id = sr.shelter_id
        JOIN item_types it ON it.code = sr.item_type_code
        WHERE sr.status IN ('pending', 'partially_allocated')
          AND s.status != 'paused'
        """
    ).fetchall()

    # Step 2: Strict deterministic ordering
    ranked = sorted(
        rows,
        key=lambda r: (
            URGENCY_RANK.get(r["urgency"], 99),
            r["created_at"],
            int(r["id"]),
        ),
    )

    # Step 3: Read current available inventory snapshot
    inv_rows = conn.execute("SELECT item_type_code, quantity_available FROM inventory").fetchall()
    working_stock: dict[str, int] = {r["item_type_code"]: int(r["quantity_available"]) for r in inv_rows}
    initial_stock = dict(working_stock)

    decisions: list[dict[str, Any]] = []
    total_allocated = 0
    total_shortfall = 0
    requests_with_allocation = 0

    for rank_idx, r in enumerate(ranked, start=1):
        item_code = r["item_type_code"]
        needed = int(r["quantity_required"]) - int(r["quantity_allocated"]) - int(r["quantity_fulfilled"])
        if needed <= 0:
            continue

        available_before = working_stock.get(item_code, 0)
        # Step 4: Deterministic capped allocation (never exceed stock)
        allocate_qty = min(needed, available_before)
        shortfall = needed - allocate_qty
        working_stock[item_code] = available_before - allocate_qty

        new_allocated_total = int(r["quantity_allocated"]) + allocate_qty
        covered_total = new_allocated_total + int(r["quantity_fulfilled"])

        if allocate_qty == 0:
            outcome = "unfulfilled_no_stock"
            new_status = r["status"]
        elif covered_total >= int(r["quantity_required"]):
            outcome = "full_allocation"
            new_status = "allocated"
        else:
            outcome = "partial_allocation"
            new_status = "partially_allocated"

        if allocate_qty > 0:
            requests_with_allocation += 1
            total_allocated += allocate_qty
        total_shortfall += shortfall

        decisions.append(
            {
                "rank": rank_idx,
                "request_id": int(r["id"]),
                "request_code": r["code"],
                "shelter_id": int(r["shelter_id"]),
                "shelter_code": r["shelter_code"],
                "shelter_name": r["shelter_name"],
                "shelter_locality": r["shelter_locality"],
                "item_type_code": item_code,
                "item_name": r["item_name"],
                "unit": r["unit"],
                "urgency": r["urgency"],
                "urgency_rank": URGENCY_RANK.get(r["urgency"], 99),
                "requested_at": r["created_at"],
                "remaining_needed": needed,
                "available_before": available_before,
                "allocated_quantity": allocate_qty,
                "shortfall_quantity": shortfall,
                "available_after": working_stock[item_code],
                "current_status": r["status"],
                "projected_status": new_status,
                "outcome": outcome,
            }
        )

    return {
        "algorithm": {
            "name": "BlanketRun Deterministic Priority Allocator v1",
            "ordering": ["urgency_rank ASC (critical=1, high=2, medium=3, low=4)", "created_at ASC", "id ASC"],
            "cap_rule": "allocate_qty = min(quantity_required - quantity_allocated - quantity_fulfilled, quantity_available)",
        },
        "requests_evaluated": len(decisions),
        "requests_allocated": requests_with_allocation,
        "total_units_allocated": total_allocated,
        "shortfall_units": total_shortfall,
        "stock_before": initial_stock,
        "stock_after": working_stock,
        "decisions": decisions,
    }


def preview_allocation(conn: sqlite3.Connection) -> dict[str, Any]:
    """Return a dry-run preview without modifying any database state."""
    plan = _compute_plan(conn)
    plan["dry_run"] = True
    return plan


def execute_allocation(conn: sqlite3.Connection, triggered_by: str = "Coordinator") -> dict[str, Any]:
    """Execute the deterministic allocation algorithm inside a single BEGIN IMMEDIATE transaction."""
    now_ts = utc_now_iso()

    with write_transaction(conn) as cur:
        # Re-read inside the write lock so stock checks and reservations are strictly atomic.
        rows = cur.execute(
            """
            SELECT
                sr.id,
                sr.code,
                sr.shelter_id,
                s.code AS shelter_code,
                s.name AS shelter_name,
                s.locality AS shelter_locality,
                sr.item_type_code,
                it.name AS item_name,
                it.unit,
                sr.quantity_required,
                sr.quantity_allocated,
                sr.quantity_fulfilled,
                sr.urgency,
                sr.status,
                sr.created_at
            FROM shelter_requests sr
            JOIN shelters s ON s.id = sr.shelter_id
            JOIN item_types it ON it.code = sr.item_type_code
            WHERE sr.status IN ('pending', 'partially_allocated')
              AND s.status != 'paused'
            """
        ).fetchall()

        ranked = sorted(
            rows,
            key=lambda r: (
                URGENCY_RANK.get(r["urgency"], 99),
                r["created_at"],
                int(r["id"]),
            ),
        )

        inv_rows = cur.execute(
            "SELECT item_type_code, quantity_received, quantity_reserved, quantity_distributed, quantity_available FROM inventory"
        ).fetchall()
        inv_map = {
            r["item_type_code"]: {
                "received": int(r["quantity_received"]),
                "reserved": int(r["quantity_reserved"]),
                "distributed": int(r["quantity_distributed"]),
                "available": int(r["quantity_available"]),
            }
            for r in inv_rows
        }

        decisions: list[dict[str, Any]] = []
        created_distributions: list[dict[str, Any]] = []
        total_allocated = 0
        total_shortfall = 0
        requests_allocated = 0

        # Pre-check if any allocation will actually happen
        provisional_stock = {k: v["available"] for k, v in inv_map.items()}
        will_allocate = False
        for r in ranked:
            needed = int(r["quantity_required"]) - int(r["quantity_allocated"]) - int(r["quantity_fulfilled"])
            if needed > 0 and provisional_stock.get(r["item_type_code"], 0) > 0:
                will_allocate = True
                break

        run_id: int | None = None
        run_code: str | None = None
        if will_allocate:
            run_code = next_code(cur, "allocation_runs", "RUN")
            cur.execute(
                """
                INSERT INTO allocation_runs (
                    code, triggered_by, requests_evaluated, requests_allocated,
                    total_units_allocated, shortfall_units, summary_json, created_at
                ) VALUES (?, ?, 0, 0, 0, 0, '{}', ?)
                """,
                (run_code, triggered_by, now_ts),
            )
            run_id = int(cur.lastrowid)

        for rank_idx, r in enumerate(ranked, start=1):
            item_code = r["item_type_code"]
            needed = int(r["quantity_required"]) - int(r["quantity_allocated"]) - int(r["quantity_fulfilled"])
            if needed <= 0:
                continue

            stock = inv_map[item_code]
            available_before = stock["available"]
            allocate_qty = min(needed, available_before)
            shortfall = needed - allocate_qty
            total_shortfall += shortfall

            new_allocated_total = int(r["quantity_allocated"]) + allocate_qty
            covered_total = new_allocated_total + int(r["quantity_fulfilled"])

            if allocate_qty == 0:
                outcome = "unfulfilled_no_stock"
                new_status = r["status"]
            elif covered_total >= int(r["quantity_required"]):
                outcome = "full_allocation"
                new_status = "allocated"
            else:
                outcome = "partial_allocation"
                new_status = "partially_allocated"

            dist_code: str | None = None
            if allocate_qty > 0 and run_id is not None:
                requests_allocated += 1
                total_allocated += allocate_qty

                # Step 5: Reserve inventory atomically
                stock["available"] -= allocate_qty
                stock["reserved"] += allocate_qty
                cur.execute(
                    """
                    UPDATE inventory
                    SET quantity_reserved = ?, quantity_available = ?, updated_at = ?
                    WHERE item_type_code = ?
                      AND quantity_available >= ?
                    """,
                    (stock["reserved"], stock["available"], now_ts, item_code, allocate_qty),
                )

                # Step 6: Update shelter request + create distribution record
                cur.execute(
                    """
                    UPDATE shelter_requests
                    SET quantity_allocated = ?, status = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (new_allocated_total, new_status, now_ts, int(r["id"])),
                )

                dist_code = next_code(cur, "distributions", "DST")
                cur.execute(
                    """
                    INSERT INTO distributions (
                        code, allocation_run_id, shelter_id, shelter_request_id,
                        item_type_code, quantity, urgency, status, is_demo, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, 'allocated', 0, ?, ?)
                    """,
                    (
                        dist_code,
                        run_id,
                        int(r["shelter_id"]),
                        int(r["id"]),
                        item_code,
                        allocate_qty,
                        r["urgency"],
                        now_ts,
                        now_ts,
                    ),
                )
                dist_id = int(cur.lastrowid)

                # Step 8a: Movement ledger record
                cur.execute(
                    """
                    INSERT INTO inventory_movements (
                        item_type_code, movement_type, quantity_delta, balance_available_after,
                        reference_type, reference_id, actor, note, created_at
                    ) VALUES (?, 'reserve', ?, ?, 'distribution', ?, ?, ?, ?)
                    """,
                    (
                        item_code,
                        -allocate_qty,
                        stock["available"],
                        dist_code,
                        triggered_by,
                        f"Reserved via {run_code} for {r['shelter_code']} ({r['code']})",
                        now_ts,
                    ),
                )

                created_distributions.append(
                    {
                        "id": dist_id,
                        "code": dist_code,
                        "shelter_code": r["shelter_code"],
                        "shelter_name": r["shelter_name"],
                        "request_code": r["code"],
                        "item_type_code": item_code,
                        "item_name": r["item_name"],
                        "quantity": allocate_qty,
                        "urgency": r["urgency"],
                        "status": "allocated",
                    }
                )

            decisions.append(
                {
                    "rank": rank_idx,
                    "request_id": int(r["id"]),
                    "request_code": r["code"],
                    "shelter_code": r["shelter_code"],
                    "shelter_name": r["shelter_name"],
                    "item_type_code": item_code,
                    "item_name": r["item_name"],
                    "unit": r["unit"],
                    "urgency": r["urgency"],
                    "urgency_rank": URGENCY_RANK.get(r["urgency"], 99),
                    "remaining_needed": needed,
                    "available_before": available_before,
                    "allocated_quantity": allocate_qty,
                    "shortfall_quantity": shortfall,
                    "available_after": stock["available"],
                    "projected_status": new_status,
                    "outcome": outcome,
                    "distribution_code": dist_code,
                }
            )

        summary = {
            "requests_evaluated": len(decisions),
            "requests_allocated": requests_allocated,
            "total_units_allocated": total_allocated,
            "shortfall_units": total_shortfall,
            "created_distribution_codes": [d["code"] for d in created_distributions],
        }

        if run_id is not None and run_code is not None:
            cur.execute(
                """
                UPDATE allocation_runs
                SET requests_evaluated = ?, requests_allocated = ?,
                    total_units_allocated = ?, shortfall_units = ?, summary_json = ?
                WHERE id = ?
                """,
                (
                    len(decisions),
                    requests_allocated,
                    total_allocated,
                    total_shortfall,
                    json.dumps(summary, sort_keys=True),
                    run_id,
                ),
            )
            # Step 8b: Audit log
            record_audit(
                cur,
                "allocation_run",
                run_code,
                "allocation_completed",
                triggered_by,
                summary,
                created_at=now_ts,
            )

        return {
            "dry_run": False,
            "run_id": run_id,
            "run_code": run_code,
            "executed_at": now_ts,
            "algorithm": {
                "name": "BlanketRun Deterministic Priority Allocator v1",
                "ordering": ["urgency_rank ASC (critical=1, high=2, medium=3, low=4)", "created_at ASC", "id ASC"],
            },
            "requests_evaluated": len(decisions),
            "requests_allocated": requests_allocated,
            "total_units_allocated": total_allocated,
            "shortfall_units": total_shortfall,
            "created_distributions": created_distributions,
            "decisions": decisions,
        }
