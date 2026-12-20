"""Strict pre-submission audit tests routed through `router.lambda_handler`.

Tests Sections C & D of the pre-submission audit:
  - Complete 11-step donor-to-POD workflow through the exact SAM router entrypoint.
  - Database CHECK constraints block negative inventory & ledger drift.
  - Failed operations roll back cleanly without partial updates.
  - Deterministic allocation returns identical order & numbers across repeated snapshots.
  - Seeded demonstration records (`is_demo=1`) remain separated from live submissions (`is_demo=0`).
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

import router
from core.db import get_connection, write_transaction


def _call_router(
    method: str,
    path: str,
    body: dict | None = None,
    query: dict | None = None,
    actor: str = "Audit Suite",
) -> tuple[int, dict]:
    """Invoke the exact API Gateway entrypoint declared in template.yaml."""
    event = {
        "httpMethod": method,
        "path": path,
        "headers": {"X-Actor-Name": actor},
        "queryStringParameters": query,
        "pathParameters": None,
        "body": json.dumps(body) if body is not None else None,
        "isBase64Encoded": False,
    }
    resp = router.lambda_handler(event, None)
    return int(resp["statusCode"]), json.loads(resp["body"])


def test_complete_11_step_audit_workflow_via_sam_router(seeded_db: Path) -> None:
    # Baseline check: demo vs live separation
    code, stats0 = _call_router("GET", "/api/stats")
    assert code == 200
    assert stats0["data_origin"]["has_demo_data"] is True
    demo_before = stats0["data_origin"]["demo_donations"]
    live_before = stats0["data_origin"]["live_donations"]
    assert demo_before > 0 and live_before == 0

    code, inv0 = _call_router("GET", "/api/inventory")
    assert code == 200 and inv0["totals"]["all_balanced"] is True
    gloves0 = next(i for i in inv0["items"] if i["item_type_code"] == "thermal_gloves")

    # Step 1: Register a donation
    code, don = _call_router(
        "POST",
        "/api/donations",
        {
            "donor_name": "Audit Live Donor",
            "contact": "+91 98450 99881",
            "locality": "Whitefield",
            "item_type_code": "thermal_gloves",
            "quantity": 30,
            "pickup_window": "Today 19:00-21:00",
            "notes": "Audit verification bundle",
        },
        actor="Audit Live Donor",
    )
    assert code == 201
    assert don["donation"]["is_demo"] == 0
    don_code = don["donation"]["code"]

    # Step 2: Verify pickup task is created in available pool
    task_id = don["pickup_task"]["id"]
    task_code = don["pickup_task"]["code"]
    code, task_detail = _call_router("GET", f"/api/tasks/{task_id}")
    assert code == 200
    assert task_detail["task"]["status"] == "available"
    assert task_detail["task"]["donation_code"] == don_code

    # Step 3: Claim the task as a volunteer
    code, vols = _call_router("GET", "/api/volunteers")
    vol_a = vols["volunteers"][0]["id"]
    vol_b = vols["volunteers"][1]["id"]
    code, claim1 = _call_router("POST", f"/api/tasks/{task_id}/claim", {"volunteer_id": vol_a})
    assert code == 200
    assert claim1["task"]["status"] == "claimed"

    # Step 4: Attempt second claim and verify duplicate assignment is rejected
    code, claim2 = _call_router("POST", f"/api/tasks/{task_id}/claim", {"volunteer_id": vol_b})
    assert code == 409
    assert claim2["error_code"] == "TASK_ALREADY_CLAIMED"

    # Step 5: Confirm pickup then physical depot intake
    code, picked = _call_router(
        "PATCH", f"/api/tasks/{task_id}/status", {"status": "picked_up", "volunteer_id": vol_a}
    )
    assert code == 200 and picked["task"]["status"] == "picked_up"

    code, intake = _call_router(
        "PATCH",
        f"/api/tasks/{task_id}/status",
        {"status": "delivered_to_depot", "volunteer_id": vol_a, "note": "Intake counted"},
    )
    assert code == 200 and intake["task"]["status"] == "delivered_to_depot"

    code, inv1 = _call_router("GET", "/api/inventory")
    gloves1 = next(i for i in inv1["items"] if i["item_type_code"] == "thermal_gloves")
    assert gloves1["quantity_received"] == gloves0["quantity_received"] + 30
    assert gloves1["quantity_available"] == gloves0["quantity_available"] + 30
    assert inv1["totals"]["all_balanced"] is True

    # Step 6: Register critical shelter demand
    code, shelters = _call_router("GET", "/api/shelters")
    shelter_id = shelters["shelters"][0]["id"]
    code, req = _call_router(
        "POST",
        f"/api/shelters/{shelter_id}/requests",
        {
            "item_type_code": "thermal_gloves",
            "quantity_required": 25,
            "urgency": "critical",
            "notes": "Audit urgent need",
        },
    )
    assert code == 201
    req_code = req["request"]["code"]

    # Step 7: Preview twice (verify deterministic parity) then execute allocation
    code, prev1 = _call_router("POST", "/api/allocations/preview")
    code2, prev2 = _call_router("POST", "/api/allocations/preview")
    assert code == 200 and code2 == 200
    assert prev1["decisions"] == prev2["decisions"]
    assert prev1["decisions"][0]["urgency"] == "critical"

    code, run = _call_router("POST", "/api/allocations/run")
    assert code == 201
    created = next(d for d in run["created_distributions"] if d["request_code"] == req_code)
    assert created["quantity"] == 25

    # Step 8: Verify inventory reservation reconciled cleanly
    code, inv2 = _call_router("GET", "/api/inventory")
    gloves2 = next(i for i in inv2["items"] if i["item_type_code"] == "thermal_gloves")
    assert gloves2["quantity_reserved"] >= gloves1["quantity_reserved"] + 25
    assert inv2["totals"]["all_balanced"] is True

    # Step 9: Dispatch the distribution
    dist_id = created["id"]
    code, disp = _call_router(
        "PATCH",
        f"/api/distributions/{dist_id}/status",
        {"status": "dispatched", "assigned_vehicle": "KA-01-AUDIT", "driver_name": "Audit Driver"},
    )
    assert code == 200 and disp["distribution"]["status"] == "dispatched"

    # Step 10: Record Proof of Delivery
    code, pod = _call_router(
        "PATCH",
        f"/api/distributions/{dist_id}/status",
        {
            "status": "delivered",
            "pod_recipient_name": "Audit Warden",
            "pod_reference_code": "POD-AUDIT-001",
            "pod_notes": "All 25 pairs counted.",
        },
    )
    assert code == 200 and pod["distribution"]["status"] == "delivered"

    # Step 11: Verify final inventory, demo/live separation, and immutable audit trail
    code, inv3 = _call_router("GET", "/api/inventory")
    assert inv3["totals"]["all_balanced"] is True
    gloves3 = next(i for i in inv3["items"] if i["item_type_code"] == "thermal_gloves")
    assert gloves3["quantity_distributed"] == gloves0["quantity_distributed"] + 25
    assert gloves3["quantity_available"] >= 0
    assert gloves3["quantity_reserved"] >= 0

    code, stats_final = _call_router("GET", "/api/stats")
    assert stats_final["data_origin"]["demo_donations"] == demo_before
    assert stats_final["data_origin"]["live_donations"] == live_before + 1

    code, audit = _call_router("GET", "/api/audit", query={"limit": "100"})
    assert code == 200
    actions = {(e["entity_id"], e["action"]) for e in audit["entries"]}
    assert (don_code, "donation_registered") in actions
    assert (task_code, "task_claimed") in actions
    assert (task_code, "depot_intake_completed") in actions
    assert (req_code, "request_created") in actions
    assert (created["code"], "distribution_dispatched") in actions
    assert (created["code"], "proof_of_delivery_recorded") in actions


def test_sqlite_check_constraints_reject_negative_and_unbalanced_inventory(seeded_db: Path) -> None:
    conn = get_connection(seeded_db)
    try:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "UPDATE inventory SET quantity_available = -1 WHERE item_type_code = 'wool_blanket'"
            )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "UPDATE inventory SET quantity_reserved = quantity_reserved + 10 WHERE item_type_code = 'wool_blanket'"
            )
    finally:
        conn.close()


def test_failed_transaction_rolls_back_without_partial_updates(seeded_db: Path) -> None:
    conn = get_connection(seeded_db)
    try:
        before = conn.execute(
            "SELECT quantity_received, quantity_available FROM inventory WHERE item_type_code = 'wool_blanket'"
        ).fetchone()
        audit_before = conn.execute("SELECT COUNT(*) AS c FROM audit_logs").fetchone()["c"]

        with pytest.raises(RuntimeError, match="Simulated mid-transaction failure"):
            with write_transaction(conn) as cur:
                cur.execute(
                    """
                    UPDATE inventory
                    SET quantity_received = quantity_received + 99,
                        quantity_available = quantity_available + 99
                    WHERE item_type_code = 'wool_blanket'
                    """
                )
                cur.execute(
                    """
                    INSERT INTO audit_logs (entity_type, entity_id, action, actor, details_json, created_at)
                    VALUES ('test', 'RB-1', 'partial_write', 'Test', '{}', '2026-12-20T00:00:00Z')
                    """
                )
                raise RuntimeError("Simulated mid-transaction failure")

        after = conn.execute(
            "SELECT quantity_received, quantity_available FROM inventory WHERE item_type_code = 'wool_blanket'"
        ).fetchone()
        audit_after = conn.execute("SELECT COUNT(*) AS c FROM audit_logs").fetchone()["c"]
        assert (after["quantity_received"], after["quantity_available"]) == (
            before["quantity_received"],
            before["quantity_available"],
        )
        assert audit_after == audit_before
    finally:
        conn.close()


def test_invalid_router_routes_and_failed_pod_do_not_mutate_state(seeded_db: Path) -> None:
    code, resp = _call_router("GET", "/api/does-not-exist")
    assert code == 404 and resp["error_code"] == "ROUTE_NOT_FOUND"

    # Attempt POD without required recipient/reference on dispatched DST-1007
    code, inv_before = _call_router("GET", "/api/inventory")
    code, dists = _call_router("GET", "/api/distributions", query={"status": "dispatched"})
    target = dists["distributions"][0]
    code, err = _call_router("PATCH", f"/api/distributions/{target['id']}/status", {"status": "delivered"})
    assert code == 400 and err["error_code"] == "VALIDATION_ERROR"

    code, inv_after = _call_router("GET", "/api/inventory")
    assert inv_after["totals"] == inv_before["totals"]
