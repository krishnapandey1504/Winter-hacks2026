"""Initialize and optionally seed or reset the persistent BlanketRun SQLite database."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from core.db import ensure_schema, get_connection, get_db_path
from core.seed import seed_demo_data


def main() -> None:
    parser = argparse.ArgumentParser(description="Initialize BlanketRun persistent SQLite database.")
    parser.add_argument("--reset", action="store_true", help="Drop all rows and reload clean demonstration seed data.")
    parser.add_argument("--empty", action="store_true", help="Create schema only without inserting demonstration data.")
    args = parser.parse_args()

    db_path = get_db_path()
    conn = get_connection(db_path)
    try:
        ensure_schema(conn)
        if args.empty:
            print(f"Schema ready (no seed data requested): {db_path}")
        elif args.reset:
            seed_demo_data(conn, force=True)
            print(f"Database reset to clean demonstration baseline: {db_path}")
        else:
            inserted = seed_demo_data(conn, force=False)
            state = "seeded with demonstration dataset" if inserted else "already populated (kept existing records)"
            print(f"Database ready ({state}): {db_path}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
