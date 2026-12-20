"""Shared pytest fixtures isolating each test on its own persistent SQLite file."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from core.db import get_connection, init_database


@pytest.fixture()
def seeded_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    db_file = tmp_path / "blanketrun_test.sqlite3"
    monkeypatch.setenv("DB_PATH", str(db_file))
    monkeypatch.setenv("AUTO_SEED_DEMO", "true")
    monkeypatch.setenv("BLANKETRUN_RUNTIME", "local-lambda-adapter")
    init_database(db_file, seed_if_empty=True)
    return db_file


@pytest.fixture()
def empty_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    db_file = tmp_path / "blanketrun_empty.sqlite3"
    monkeypatch.setenv("DB_PATH", str(db_file))
    monkeypatch.setenv("AUTO_SEED_DEMO", "false")
    init_database(db_file, seed_if_empty=False)
    conn = get_connection(db_file)
    try:
        conn.execute(
            "INSERT INTO item_types (code, name, unit, category, sort_order) VALUES ('wool_blanket', 'Heavy Wool Blanket', 'pcs', 'Bedding', 1)"
        )
        conn.execute(
            """
            INSERT INTO inventory (item_type_code, quantity_received, quantity_reserved, quantity_distributed, quantity_available, updated_at)
            VALUES ('wool_blanket', 50, 0, 0, 50, '2026-12-20T00:00:00Z')
            """
        )
        conn.execute(
            """
            INSERT INTO shelters (code, name, locality, address, contact_name, contact_phone, capacity, current_occupancy, status, is_demo, created_at)
            VALUES
              ('SHL-1', 'Alpha Shelter', 'North', '1 Main St', 'A', '+91 90000 00001', 100, 90, 'active', 0, '2026-12-20T00:00:00Z'),
              ('SHL-2', 'Beta Shelter', 'South', '2 Side St', 'B', '+91 90000 00002', 100, 80, 'active', 0, '2026-12-20T00:00:00Z'),
              ('SHL-3', 'Gamma Shelter', 'East', '3 Park Rd', 'C', '+91 90000 00003', 100, 70, 'active', 0, '2026-12-20T00:00:00Z')
            """
        )
    finally:
        conn.close()
    return db_file
