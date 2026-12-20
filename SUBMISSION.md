# BlanketRun — Winter Hacks 2026 Submission Write-Up

## Project Title
**BlanketRun — Winter Relief Operations Network**

---

## Problem
During winter cold snaps, community donation drives rarely fail from a lack of goodwill — they fail in last-mile coordination:

1. **Fragmented intake:** Blanket and winter-clothing donations arrive through chat groups, calls, and ad-hoc forms with inconsistent item names, quantities, and pickup windows.
2. **Duplicate volunteer assignments:** Multiple volunteers can unknowingly drive to the same donation address while other urgent bundles wait uncollected.
3. **Opaque inventory state:** Without separating *received*, *reserved*, *distributed*, and *available* stock, coordinators accidentally promise items already earmarked for another shelter.
4. **Delayed, unverified distribution:** Manual triage consumes hours when overnight temperatures drop, and there is no auditable Proof of Delivery closing the loop.

---

## Solution
BlanketRun unifies donors, pickup volunteers, relief coordinators, and shelters inside a single operational platform built around a deterministic allocation and tracking ledger:

1. **Donor Intake (`/donate`):** Standardizes donations (item type, quantity, locality, pickup window) and atomically creates an unclaimed volunteer pickup task (`TSK-xxxx`).
2. **Volunteer Workspace (`/volunteer`):** Enables locality-filtered pickup claiming with transactional lock protection, status progression (`claimed → picked_up → delivered_to_depot`), and verified depot intake.
3. **Shelter Registry & Demand Queue (`/shelters`):** Captures shelter capacity, occupancy, contact details, item requirements, urgency tier, and live fulfilment progress.
4. **Inventory Accounting (`/inventory`):** Tracks `received`, `reserved`, `distributed`, and `available` quantities with database-enforced reconciliation and CSV export.
5. **Deterministic Allocation & Dispatch (`/distributions`):** Lets coordinators dry-run preview allocations, commit reservations atomically, assign dispatch vehicles, and record signed Proof of Delivery (POD).

---

## Innovation
- **Priority-based deterministic shelter allocation:** Requests are ranked strictly by `(urgency_rank ASC [critical=1, high=2, medium=3, low=4], created_at ASC, id ASC)`. Re-running on identical state produces identical allocation decisions with zero randomness and never exceeds available stock.
- **Database-enforced inventory reconciliation:** SQLite `CHECK` constraints enforce `quantity_received >= 0`, `quantity_reserved >= 0`, `quantity_distributed >= 0`, `quantity_available >= 0`, and `quantity_received = quantity_reserved + quantity_distributed + quantity_available` on every item type.
- **Atomic duplicate volunteer claim prevention:** Claims execute inside `BEGIN IMMEDIATE` with a conditional `UPDATE ... WHERE id = ? AND status = 'available' AND assigned_volunteer_id IS NULL`. Tested with 12 barrier-synchronized concurrent threads (`1 × 200 OK`, `11 × 409 Conflict`).
- **Closed-loop distribution tracking:** Inventory increases only upon physical depot delivery, reserves only during deterministic allocation, returns to available stock if cancelled, and moves to `distributed` only after Proof of Delivery.
- **Auditable Proof of Delivery:** Every delivery requires a recipient name and reference code (e.g. intake sheet ID), creating an immutable `audit_logs` record and `inventory_movements` ledger entry.

---

## AWS Usage
We report only **verified** AWS configuration in this repository:

- **AWS SAM Template (`template.yaml`):** Valid `AWS::Serverless-2016-10-31` template defining `BlanketRunApi` (`AWS::Serverless::Api` with CORS) and `BlanketRunApiFunction` (`AWS::Serverless::Function`, Python 3.11, `CodeUri: backend/`, `Handler: router.lambda_handler`) declaring **27 API Gateway events across 23 unique paths**.
- **AWS Lambda Handlers:** Modular domain handlers (`system.py`, `donations.py`, `volunteers.py`, `shelters.py`, `inventory.py`, `distributions.py`) authored for API Gateway Proxy Integration v1, invoked through `router.lambda_handler`.
- **Verification status:** `template.yaml` passed PyYAML CloudFormation-tag parsing, isolated `CodeUri: backend/` checks, handler import verification, and route-parity checks via `scripts/validate_template.py`.
- **Honest limitation:** This project is **NOT deployed to AWS cloud** (no AWS account or access keys used), and actual `sam local start-api` container execution was **not run on the audit host** because `sam` CLI was not installed and Docker Desktop was stopped. During local development and testing, `backend/local_server.py` (a custom Python stdlib adapter) executes the exact same `router.lambda_handler` against persistent SQLite (`data/blanketrun.sqlite3`).

---

## Impact
BlanketRun is a hackathon prototype using synthetic demonstration data (`is_demo = 1`, tagged `[DEMO]`). It makes **no claim of real-world donations collected or shelters served**.

Its potential operational impact when adopted by winter relief coordinators includes:
- Reducing wasted volunteer trips caused by duplicate pickup claims.
- Eliminating over-promising of blankets/coats through hard stock reservations.
- Ensuring high-urgency night shelters are consistently prioritized ahead of routine refills.
- Providing transparent, auditable handover records from donor registration to shelter intake.

---

## Challenges & How They Were Addressed
1. **Preventing race conditions in duplicate volunteer claims without a cloud database:** Solved with SQLite `BEGIN IMMEDIATE` write locks and conditional `UPDATE ... WHERE status = 'available' AND assigned_volunteer_id IS NULL`, verified by a 12-thread barrier concurrency test.
2. **Preventing multi-container SQLite split-brain under AWS SAM Local:** Initial `template.yaml` had 6 separate Lambda functions pointing to `/var/task/data/blanketrun.sqlite3`, which would be read-only or isolated per container. Consolidated routing into `backend/router.py` (`BlanketRunApiFunction`) with `CodeUri: backend/` and `/tmp/blanketrun/blanketrun.sqlite3` (`SQLITE_JOURNAL_MODE=DELETE`) under `--warm-containers EAGER`, eliminating `frontend/node_modules/` packaging bloat too.
3. **Strict stock integrity across cancellations and partial fills:** Added explicit state-machine validation, database `CHECK` constraints, and transactional reversal logic releasing `reserved → available` when an allocation is cancelled.
4. **Maintaining readable humanitarian data density:** Chose a Swiss editorial design system (warm ivory, charcoal, terracotta, sage, stone hairlines) with tabular numerals (`IBM Plex Mono`) and top-right chart legends so urgent cues remain unmistakable without visual clutter.

---

## AI Disclosure
This project was developed with assistance from **Google Antigravity** (AI coding assistant) for project scaffolding, Python backend handlers, SQLite schema and constraints, React/Vite frontend components, CSS design tokens, automated pytest tests, documentation, and local QA browser inspection.

Three illustrative editorial images in `frontend/public/images/` (`hero-relief-depot.jpg`, `volunteer-handoff.jpg`, `shelter-intake.jpg`) were created using the built-in `image-generator` tool. They are illustrative assets only and do not represent real-world donations, volunteers, or shelters.
