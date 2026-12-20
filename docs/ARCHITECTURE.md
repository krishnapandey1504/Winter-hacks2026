# BlanketRun System Architecture

## 1. High-Level Architecture (Local Emulation vs. AWS SAM Definition)

```mermaid
flowchart LR
    UI["React + Vite Frontend\n(Port 5173)"] -->|/api HTTP JSON| GATEWAY["API Gateway Layer\nCustom Local Adapter (3001)\nOR SAM Local start-api (3000)"]
    GATEWAY -->|API Gateway v1 Event| ROUTER["router.lambda_handler\n(BlanketRunApiFunction)"]
    ROUTER --> SYS["handlers/system.py"]
    ROUTER --> DON["handlers/donations.py"]
    ROUTER --> VOL["handlers/volunteers.py"]
    ROUTER --> SHL["handlers/shelters.py"]
    ROUTER --> INV["handlers/inventory.py"]
    ROUTER --> DST["handlers/distributions.py"]
    SYS --> DB[("SQLite 3\nHost: data/blanketrun.sqlite3\nSAM Local: /tmp/blanketrun/blanketrun.sqlite3")]
    DON --> DB
    VOL --> DB
    SHL --> DB
    INV --> DB
    DST --> DB
```

### Honest Runtime Distinction

| Layer | Status in this Repository | Cloud Requirement |
| --- | --- | --- |
| **AWS SAM Template (`template.yaml`)** | Valid `AWS::Serverless-2016-10-31` defining `BlanketRunApi` + `BlanketRunApiFunction` (`CodeUri: backend/`, `Handler: router.lambda_handler`) with 27 API Gateway events across 23 paths | None for local use (`sam local start-api` needs Docker Desktop + SAM CLI) |
| **Local Lambda Proxy Adapter (`backend/local_server.py`)** | Custom Python stdlib HTTP adapter (NOT AWS SAM CLI) invoking the exact `router.lambda_handler(event, context)` in-process | None — pure Python 3.11 stdlib |
| **Deployed AWS Cloud Infrastructure** | **Not deployed** — intentionally omitted per project constraints (no AWS account or keys) | N/A |

> **Why a single router Lambda for SAM Local SQLite:** Multiple separate `AWS::Serverless::Function` containers do not share `/tmp`, which would isolate SQLite writes across endpoints. Packaging `backend/` into `BlanketRunApiFunction` with `--warm-containers EAGER` ensures every route shares one SQLite database while keeping handlers modular by domain. In a cloud production deployment, these 6 domain modules can be split back into independent Lambda functions backed by DynamoDB (for conditional atomic claims) or Aurora/RDS.

---

## 2. Database Schema & Accounting Invariants

Key tables in `backend/core/db.py`:
- `item_types`: canonical supply catalog (`code`, `name`, `unit`, `category`).
- `donations` ↔ `pickup_tasks` (1:1 via `UNIQUE(donation_id)`).
- `volunteers`: field drivers/runners.
- `inventory`: single authoritative stock row per item type with strict SQLite constraint:
  ```sql
  CHECK (quantity_received >= 0)
  CHECK (quantity_reserved >= 0)
  CHECK (quantity_distributed >= 0)
  CHECK (quantity_available >= 0)
  CHECK (quantity_received = quantity_reserved + quantity_distributed + quantity_available)
  ```
- `inventory_movements`: append-only ledger (`intake`, `reserve`, `deliver`, `release`).
- `shelters` → `shelter_requests` with strict constraint:
  ```sql
  CHECK (quantity_allocated + quantity_fulfilled <= quantity_required)
  ```
- `allocation_runs` → `distributions` (tracks vehicle dispatch + Proof of Delivery).
- `audit_logs`: immutable operational trail across all entities.

### Inventory State Machine

| Event | `received` | `reserved` | `distributed` | `available` |
| --- | :---: | :---: | :---: | :---: |
| Donation registered (`POST /api/donations`) | — | — | — | — |
| Task delivered to depot (`delivered_to_depot`) | `+Q` | — | — | `+Q` |
| Allocation executed (`POST /api/allocations/run`) | — | `+A` | — | `-A` |
| Distribution dispatched (`dispatched`) | — | unchanged | — | unchanged |
| Proof of Delivery signed (`delivered`) | — | `-A` | `+A` | — |
| Distribution cancelled (`cancelled`) | — | `-A` | — | `+A` |

---

## 3. Deterministic Allocation Algorithm

Implemented in `backend/core/allocation.py`:

1. Read all open requests where `shelter_requests.status IN ('pending', 'partially_allocated')` and `shelters.status != 'paused'`.
2. Sort deterministically:
   ```python
   key = lambda r: (URGENCY_RANK[r["urgency"]], r["created_at"], int(r["id"]))
   # critical=1, high=2, medium=3, low=4
   ```
3. Read current `inventory.quantity_available` inside a `BEGIN IMMEDIATE` write lock.
4. For each ranked request: `needed = required - allocated - fulfilled`, `allocate_qty = min(needed, available)`.
5. Reserve stock atomically (`quantity_reserved += allocate_qty`, `quantity_available -= allocate_qty`).
6. Update `shelter_requests.quantity_allocated` and status (`allocated` or `partially_allocated`), and insert `distributions` (`status = 'allocated'`).
7. On signed Proof of Delivery, move `reserved → distributed` and increment `quantity_fulfilled`.
8. Record `allocation_runs`, `inventory_movements`, and `audit_logs`.

Re-running on the same state always produces the exact same plan and zero negative stock or over-allocation.

---

## 4. Atomic Duplicate Claim Prevention

Local SQLite implementation (`backend/handlers/volunteers.py`):
```sql
BEGIN IMMEDIATE;
UPDATE pickup_tasks
SET assigned_volunteer_id = ?,
    status = 'claimed',
    claimed_at = ?,
    version = version + 1,
    updated_at = ?
WHERE id = ?
  AND status = 'available'
  AND assigned_volunteer_id IS NULL;
```
- `BEGIN IMMEDIATE` acquires a RESERVED write lock prior to evaluating the `WHERE` clause.
- If `rowcount == 1`, the caller wins atomically (`200 OK`).
- If `rowcount == 0`, the handler inspects the row and returns `409 Conflict` (`TASK_ALREADY_CLAIMED`) if already assigned.
- Verified by `tests/test_concurrency.py` with 12 simultaneous barrier-synchronized threads (exact result: 1 winner, 11 conflicts).

*Future cloud migration note:* In a cloud-deployed DynamoDB backend, this exact invariant maps 1:1 to a conditional `UpdateItem` with `ConditionExpression: "#status = :available AND attribute_not_exists(assigned_volunteer_id)"`.
