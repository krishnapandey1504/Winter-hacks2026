"""Tests for the deterministic BlanketRun relief allocation engine."""

from __future__ import annotations

from pathlib import Path

from core.allocation import execute_allocation, preview_allocation
from core.db import get_connection


def test_ranking_prioritizes_critical_then_fifo_and_never_exceeds_stock(empty_db: Path) -> None:
    conn = get_connection(empty_db)
    try:
        # Insert out-of-order requests: oldest is low, newest is critical, two high requests test FIFO tie-break
        conn.execute(
            """
            INSERT INTO shelter_requests (
                code, shelter_id, item_type_code, quantity_required, quantity_allocated,
                quantity_fulfilled, urgency, status, notes, is_demo, created_at, updated_at
            ) VALUES
              ('REQ-LOW',  1, 'wool_blanket', 20, 0, 0, 'low',      'pending', '', 0, '2026-12-20T01:00:00Z', '2026-12-20T01:00:00Z'),
              ('REQ-HI-2', 2, 'wool_blanket', 30, 0, 0, 'high',     'pending', '', 0, '2026-12-20T03:00:00Z', '2026-12-20T03:00:00Z'),
              ('REQ-HI-1', 3, 'wool_blanket', 25, 0, 0, 'high',     'pending', '', 0, '2026-12-20T02:00:00Z', '2026-12-20T02:00:00Z'),
              ('REQ-CRIT', 1, 'wool_blanket', 15, 0, 0, 'critical', 'pending', '', 0, '2026-12-20T05:00:00Z', '2026-12-20T05:00:00Z')
            """
        )

        # Dry-run preview must be deterministic and non-mutating
        preview1 = preview_allocation(conn)
        preview2 = preview_allocation(conn)
        assert preview1["decisions"] == preview2["decisions"]
        assert [d["request_code"] for d in preview1["decisions"]] == [
            "REQ-CRIT",
            "REQ-HI-1",
            "REQ-HI-2",
            "REQ-LOW",
        ]
        # Available stock is 50: CRIT gets 15, HI-1 gets 25, HI-2 gets partial 10, LOW gets 0
        assert [d["allocated_quantity"] for d in preview1["decisions"]] == [15, 25, 10, 0]
        assert preview1["total_units_allocated"] == 50
        assert preview1["shortfall_units"] == 40
        assert preview1["stock_after"]["wool_blanket"] == 0

        # Ensure preview left DB completely untouched
        inv_before = conn.execute("SELECT * FROM inventory WHERE item_type_code = 'wool_blanket'").fetchone()
        assert inv_before["quantity_available"] == 50
        assert inv_before["quantity_reserved"] == 0

        # Commit allocation
        result = execute_allocation(conn, triggered_by="Test Coordinator")
        assert result["run_code"] == "RUN-1001"
        assert result["requests_allocated"] == 3
        assert result["total_units_allocated"] == 50
        assert result["shortfall_units"] == 40

        inv_after = conn.execute("SELECT * FROM inventory WHERE item_type_code = 'wool_blanket'").fetchone()
        assert inv_after["quantity_received"] == 50
        assert inv_after["quantity_reserved"] == 50
        assert inv_after["quantity_distributed"] == 0
        assert inv_after["quantity_available"] == 0

        statuses = {
            r["code"]: (r["quantity_allocated"], r["status"])
            for r in conn.execute("SELECT code, quantity_allocated, status FROM shelter_requests").fetchall()
        }
        assert statuses["REQ-CRIT"] == (15, "allocated")
        assert statuses["REQ-HI-1"] == (25, "allocated")
        assert statuses["REQ-HI-2"] == (10, "partially_allocated")
        assert statuses["REQ-LOW"] == (0, "pending")

        # Audit log and distribution records created
        dist_count = conn.execute("SELECT COUNT(*) AS c FROM distributions").fetchone()["c"]
        assert dist_count == 3
        audit_row = conn.execute("SELECT * FROM audit_logs WHERE action = 'allocation_completed'").fetchone()
        assert audit_row is not None
    finally:
        conn.close()


def test_idempotent_second_run_with_zero_available_stock(seeded_db: Path) -> None:
    conn = get_connection(seeded_db)
    try:
        first = execute_allocation(conn, triggered_by="Coordinator A")
        assert first["total_units_allocated"] > 0

        # Verify inventory invariant holds across every item type
        rows = conn.execute("SELECT * FROM inventory").fetchall()
        for r in rows:
            assert r["quantity_available"] >= 0
            assert r["quantity_reserved"] >= 0
            assert r["quantity_received"] == (
                r["quantity_reserved"] + r["quantity_distributed"] + r["quantity_available"]
            )

        # Running again with no newly arrived stock should allocate zero wool blankets / quilts / coats
        second = execute_allocation(conn, triggered_by="Coordinator B")
        assert second["total_units_allocated"] == 0
        assert second["run_id"] is None
    finally:
        conn.close()


def test_paused_shelter_is_excluded_from_allocation(empty_db: Path) -> None:
    conn = get_connection(empty_db)
    try:
        conn.execute("UPDATE shelters SET status = 'paused' WHERE id = 1")
        conn.execute(
            """
            INSERT INTO shelter_requests (
                code, shelter_id, item_type_code, quantity_required, quantity_allocated,
                quantity_fulfilled, urgency, status, notes, is_demo, created_at, updated_at
            ) VALUES
              ('REQ-PAUSED', 1, 'wool_blanket', 40, 0, 0, 'critical', 'pending', '', 0, '2026-12-20T01:00:00Z', '2026-12-20T01:00:00Z'),
              ('REQ-ACTIVE', 2, 'wool_blanket', 30, 0, 0, 'medium',   'pending', '', 0, '2026-12-20T02:00:00Z', '2026-12-20T02:00:00Z')
            """
        )
        result = execute_allocation(conn, triggered_by="Test")
        assert [d["request_code"] for d in result["decisions"]] == ["REQ-ACTIVE"]
        assert result["total_units_allocated"] == 30
    finally:
        conn.close()
