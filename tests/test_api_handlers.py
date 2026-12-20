"""End-to-end Lambda handler tests covering the full donor-to-delivery workflow."""

from __future__ import annotations

import json
from pathlib import Path

from handlers import distributions, donations, inventory, shelters, system, volunteers


def _invoke(handler, method: str, path: str, body: dict | None = None, path_params: dict | None = None, query: dict | None = None):
    event = {
        "httpMethod": method,
        "path": path,
        "pathParameters": path_params,
        "queryStringParameters": query,
        "body": json.dumps(body) if body is not None else None,
        "headers": {"X-Actor-Name": "Pytest Runner"},
    }
    resp = handler.lambda_handler(event, None)
    return int(resp["statusCode"]), json.loads(resp["body"])


def test_full_donor_to_delivery_lifecycle_and_pod(seeded_db: Path) -> None:
    # 0. Baseline health & stats
    code, health = _invoke(system, "GET", "/api/health")
    assert code == 200
    assert health["is_aws_deployed"] is False
    assert health["database"]["persistent"] is True

    code, inv0 = _invoke(inventory, "GET", "/api/inventory")
    assert code == 200
    assert inv0["totals"]["all_balanced"] is True
    blankets0 = next(i for i in inv0["items"] if i["item_type_code"] == "wool_blanket")

    # 1. Register a live donation
    code, don_resp = _invoke(
        donations,
        "POST",
        "/api/donations",
        {
            "donor_name": "Harbour Relief Club",
            "contact": "+91 99001 44556",
            "locality": "Basavanagudi",
            "item_type_code": "wool_blanket",
            "quantity": 40,
            "pickup_window": "Today 17:00-19:00",
            "notes": "Two tied bales",
        },
    )
    assert code == 201
    task_id = don_resp["pickup_task"]["id"]
    assert don_resp["donation"]["is_demo"] == 0

    # 2. Register a new volunteer & claim the task atomically
    code, vol_resp = _invoke(
        volunteers,
        "POST",
        "/api/volunteers",
        {
            "name": "Devika Rao",
            "phone": "+91 99002 12345",
            "email": "devika@example.org",
            "locality": "Basavanagudi",
            "vehicle_type": "Hatchback",
        },
    )
    assert code == 201
    vol_id = vol_resp["volunteer"]["id"]

    code, claim_resp = _invoke(
        volunteers,
        "POST",
        f"/api/tasks/{task_id}/claim",
        {"volunteer_id": vol_id},
        path_params={"id": str(task_id)},
    )
    assert code == 200
    assert claim_resp["task"]["status"] == "claimed"

    # Duplicate claim must be rejected with 409
    code, dup_resp = _invoke(
        volunteers,
        "POST",
        f"/api/tasks/{task_id}/claim",
        {"volunteer_id": vol_id},
        path_params={"id": str(task_id)},
    )
    assert code == 409
    assert dup_resp["error_code"] == "TASK_ALREADY_CLAIMED"

    # 3. Invalid shortcut transition (claimed -> delivered_to_depot directly) must fail
    code, _ = _invoke(
        volunteers,
        "PATCH",
        f"/api/tasks/{task_id}/status",
        {"status": "delivered_to_depot", "volunteer_id": vol_id},
        path_params={"id": str(task_id)},
    )
    assert code == 400

    # 4. Advance claimed -> picked_up -> delivered_to_depot
    code, _ = _invoke(
        volunteers,
        "PATCH",
        f"/api/tasks/{task_id}/status",
        {"status": "picked_up", "volunteer_id": vol_id},
        path_params={"id": str(task_id)},
    )
    assert code == 200

    code, intake_resp = _invoke(
        volunteers,
        "PATCH",
        f"/api/tasks/{task_id}/status",
        {"status": "delivered_to_depot", "volunteer_id": vol_id},
        path_params={"id": str(task_id)},
    )
    assert code == 200
    assert intake_resp["task"]["status"] == "delivered_to_depot"

    code, inv1 = _invoke(inventory, "GET", "/api/inventory")
    blankets1 = next(i for i in inv1["items"] if i["item_type_code"] == "wool_blanket")
    assert blankets1["quantity_received"] == blankets0["quantity_received"] + 40
    assert blankets1["quantity_available"] == blankets0["quantity_available"] + 40

    # 5. Log a critical shelter request & run deterministic allocation
    code, shl_list = _invoke(shelters, "GET", "/api/shelters")
    shelter_id = shl_list["shelters"][0]["id"]
    code, req_resp = _invoke(
        shelters,
        "POST",
        f"/api/shelters/{shelter_id}/requests",
        {
            "item_type_code": "wool_blanket",
            "quantity_required": 20,
            "urgency": "critical",
            "notes": "Immediate overnight arrival",
        },
        path_params={"id": str(shelter_id)},
    )
    assert code == 201
    new_req_code = req_resp["request"]["code"]

    code, run_resp = _invoke(distributions, "POST", "/api/allocations/run")
    assert code == 201
    assert run_resp["total_units_allocated"] > 0

    created = next(d for d in run_resp["created_distributions"] if d["request_code"] == new_req_code)
    dist_id = created["id"]

    # 6. Dispatch and complete Proof of Delivery (POD)
    code, disp_resp = _invoke(
        distributions,
        "PATCH",
        f"/api/distributions/{dist_id}/status",
        {"status": "dispatched", "assigned_vehicle": "KA-01-BR-99", "driver_name": "Devika Rao"},
        path_params={"id": str(dist_id)},
    )
    assert code == 200
    assert disp_resp["distribution"]["status"] == "dispatched"

    # Missing POD fields must be rejected
    code, _ = _invoke(
        distributions,
        "PATCH",
        f"/api/distributions/{dist_id}/status",
        {"status": "delivered"},
        path_params={"id": str(dist_id)},
    )
    assert code == 400

    code, pod_resp = _invoke(
        distributions,
        "PATCH",
        f"/api/distributions/{dist_id}/status",
        {
            "status": "delivered",
            "pod_recipient_name": "Shelter Warden",
            "pod_reference_code": "POD-TEST-900",
            "pod_notes": "All 20 blankets inspected.",
        },
        path_params={"id": str(dist_id)},
    )
    assert code == 200
    assert pod_resp["distribution"]["status"] == "delivered"

    # 7. Verify inventory ledger reconciliation invariant holds
    code, inv2 = _invoke(inventory, "GET", "/api/inventory")
    assert inv2["totals"]["all_balanced"] is True
    blankets2 = next(i for i in inv2["items"] if i["item_type_code"] == "wool_blanket")
    assert blankets2["quantity_distributed"] == blankets0["quantity_distributed"] + created["quantity"]


def test_cancelling_allocated_distribution_releases_reserved_stock(seeded_db: Path) -> None:
    code, inv_before = _invoke(inventory, "GET", "/api/inventory")
    code, dist_list = _invoke(distributions, "GET", "/api/distributions", query={"status": "allocated"})
    assert code == 200
    target = dist_list["distributions"][0]
    item_code = target["item_type_code"]
    qty = target["quantity"]

    item_before = next(i for i in inv_before["items"] if i["item_type_code"] == item_code)

    code, cancel_resp = _invoke(
        distributions,
        "PATCH",
        f"/api/distributions/{target['id']}/status",
        {"status": "cancelled", "reason": "Reassigning stock to emergency shelter"},
        path_params={"id": str(target["id"])},
    )
    assert code == 200
    assert cancel_resp["distribution"]["status"] == "cancelled"

    code, inv_after = _invoke(inventory, "GET", "/api/inventory")
    item_after = next(i for i in inv_after["items"] if i["item_type_code"] == item_code)
    assert item_after["quantity_reserved"] == item_before["quantity_reserved"] - qty
    assert item_after["quantity_available"] == item_before["quantity_available"] + qty
    assert inv_after["totals"]["all_balanced"] is True


def test_donation_validation_rejects_bad_inputs(seeded_db: Path) -> None:
    code, resp = _invoke(
        donations,
        "POST",
        "/api/donations",
        {
            "donor_name": "Bad Input",
            "contact": "not-a-phone-or-email",
            "locality": "Central",
            "item_type_code": "wool_blanket",
            "quantity": -5,
            "pickup_window": "Anytime",
        },
    )
    assert code == 400
    assert resp["error_code"] == "VALIDATION_ERROR"
