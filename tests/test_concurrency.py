"""Multi-threaded concurrency tests proving atomic duplicate-claim protection."""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

from core.db import get_connection
from handlers import volunteers


def test_atomic_concurrent_volunteer_claims_allow_exactly_one_winner(seeded_db: Path) -> None:
    conn = get_connection(seeded_db)
    try:
        open_task = conn.execute(
            "SELECT id, code FROM pickup_tasks WHERE status = 'available' ORDER BY id ASC LIMIT 1"
        ).fetchone()
        assert open_task is not None
        task_id = int(open_task["id"])

        vol_ids = [int(r["id"]) for r in conn.execute("SELECT id FROM volunteers ORDER BY id ASC").fetchall()]
        assert len(vol_ids) >= 4
    finally:
        conn.close()

    # Launch 12 simultaneous claim attempts synchronized on a barrier
    claimants = [vol_ids[i % len(vol_ids)] for i in range(12)]
    barrier = Barrier(len(claimants))

    def attempt_claim(volunteer_id: int) -> tuple[int, dict]:
        barrier.wait()
        event = {
            "httpMethod": "POST",
            "path": f"/api/tasks/{task_id}/claim",
            "pathParameters": {"id": str(task_id)},
            "body": json.dumps({"volunteer_id": volunteer_id}),
        }
        resp = volunteers.lambda_handler(event, None)
        return int(resp["statusCode"]), json.loads(resp["body"])

    with ThreadPoolExecutor(max_workers=len(claimants)) as pool:
        results = list(pool.map(attempt_claim, claimants))

    statuses = [code for code, _ in results]
    assert statuses.count(200) == 1, f"Expected exactly 1 winning claim, got statuses: {statuses}"
    assert statuses.count(409) == len(claimants) - 1, f"Expected 11 conflicts, got statuses: {statuses}"

    for code, payload in results:
        if code == 409:
            assert payload["error_code"] == "TASK_ALREADY_CLAIMED"

    # Confirm DB persisted a single volunteer owner and version incremented once
    conn = get_connection(seeded_db)
    try:
        row = conn.execute(
            "SELECT status, assigned_volunteer_id, version FROM pickup_tasks WHERE id = ?",
            (task_id,),
        ).fetchone()
        assert row["status"] == "claimed"
        assert row["assigned_volunteer_id"] is not None
        assert row["version"] == 2

        audit_claims = conn.execute(
            "SELECT COUNT(*) AS c FROM audit_logs WHERE entity_type = 'pickup_task' AND entity_id = ? AND action = 'task_claimed'",
            (open_task["code"],),
        ).fetchone()["c"]
        assert audit_claims == 1
    finally:
        conn.close()
