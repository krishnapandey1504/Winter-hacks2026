# BlanketRun — Winter Relief Operations Network

> **Warmth moves at the speed of coordination.**  
> Official **Winter Hacks 2026 — Blanket Run Challenge** submission project.  
> A deterministic winter relief coordination platform connecting donors, pickup volunteers, relief coordinators, and shelters from registration through verified Proof of Delivery.

---

## Problem Statement

Most community winter relief drives fail in **logistics**, not generosity:

- **Fragmented donation collection:** Offers arrive across chats, forms, and phone calls without standardized item types, quantities, or pickup windows.
- **Duplicate volunteer assignments:** Without locking, multiple volunteers can depart for the same pickup while other donations sit untouched.
- **Poor inventory visibility:** Mixing promised, in-transit, and physically received stock leads to over-allocation across shelters.
- **Delayed distribution:** Manual triage loses critical time before night temperatures drop.

## Proposed Solution

BlanketRun replaces ad-hoc spreadsheets with a single operational ledger backed by:

1. **Structured Intake:** Donors submit item type, quantity, locality, and pickup window; every donation atomically publishes an unclaimed pickup task.
2. **Atomic Volunteer Task Claiming:** SQLite `BEGIN IMMEDIATE` write locks paired with a conditional `UPDATE` guarantee at most one volunteer can claim a task (`200 OK`); competing claims return `409 Conflict`.
3. **Closed-Loop Depot Inventory:** Stock increments only when a volunteer confirms physical depot delivery. Database `CHECK` constraints enforce `quantity_received = quantity_reserved + quantity_distributed + quantity_available` at all times.
4. **Deterministic Priority Allocation:** A reproducible engine ranks open shelter requests by urgency (`critical → high → medium → low`), then FIFO (`created_at ASC, id ASC`), allocating `min(remaining_needed, available_stock)` without ever exceeding stock.
5. **Auditable Proof of Delivery (POD):** Closing a distribution requires recipient name and reference code, moving stock from `reserved → distributed` and writing an immutable audit entry.

---

## Key Features

- Public overview page with live operational totals pulled directly from SQLite (`GET /api/stats`).
- Coordinator command dashboard with KPI strip, stacked inventory composition chart (Recharts), urgent triage queue, distribution table, and recent activity feed.
- Validated donation registration with printable confirmation receipt (`DON-xxxx` / `TSK-xxxx`).
- Volunteer workspace with active volunteer switcher, volunteer registration, locality/search filtering, atomic claim button, status progression, and task audit drawer.
- Shelter registry with occupancy and fulfilment progress meters, inline urgency edits, and demand request creation.
- Inventory ledger with reconciliation check (`BALANCED`), supply-vs-demand chart, append-only stock movement log, and CSV export.
- Distribution operations console with dry-run **Preview Allocation**, transactional **Run Deterministic Allocation**, vehicle dispatch, Proof of Delivery drawer, reservation release on cancel, allocation run history, and full **Audit History**.

---

## Screenshots

Captured at `1440×900` (`fullPage=true`) against the live local application. Preloaded records are demonstration seed data tagged `[DEMO]`.

| Landing Page (`/`) | Coordinator Dashboard (`/ops`) |
| :---: | :---: |
| ![Landing Page](docs/screenshots/01-landing-page.png) | ![Coordinator Dashboard](docs/screenshots/02-coordinator-dashboard.png) |

| Donation Registration (`/donate`) | Volunteer Workspace (`/volunteer`) |
| :---: | :---: |
| ![Donation Registration](docs/screenshots/03-donation-registration.png) | ![Volunteer Workspace](docs/screenshots/04-volunteer-workspace.png) |

| Shelters & Requests (`/shelters`) | Inventory Ledger (`/inventory`) |
| :---: | :---: |
| ![Shelters and Requests](docs/screenshots/05-shelters-requests.png) | ![Inventory Ledger](docs/screenshots/06-inventory-ledger.png) |

**Distributions & Proof of Delivery (`/distributions`)**

![Distributions and POD](docs/screenshots/07-distributions-pod.png)

---

## Technology Stack

| Layer | Technology |
| --- | --- |
| **Frontend** | React 18, Vite 6, JavaScript (ES modules), React Router 6, Recharts 2, Lucide React, standard CSS with design tokens |
| **Typography & Design** | Manrope, Inter, IBM Plex Mono · Swiss editorial palette (`#F5F1E8`, `#202522`, `#D95B36`, `#87917B`, `#D8D0C2`) |
| **Backend** | Python 3.11 (stdlib only), API Gateway Proxy Integration v1 handlers, unified router (`backend/router.py`) |
| **Database** | SQLite 3 (foreign keys, `CHECK` constraints, `BEGIN IMMEDIATE` write transactions, `WAL` host mode / `DELETE` SAM mode) |
| **AWS Definition** | AWS SAM (`template.yaml`, `samconfig.toml`, `env.local.json`) defining `AWS::Serverless::Api` and `AWS::Serverless::Function` |
| **Testing** | pytest (unit, integration, 12-thread concurrency, SQLite constraint & rollback tests), PyYAML SAM validator |

---

## System Architecture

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

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/API.md](docs/API.md) for full schema invariants, allocation math, and REST endpoint documentation.

---

## AWS Integration Explanation (Local vs. Deployed)

- **NOT deployed to AWS cloud.** No AWS account, credentials, or access keys are required or used.
- **Defined for AWS SAM (`template.yaml`):**
  - `Globals.Function.CodeUri: backend/` (packages only Python backend files, excluding `frontend/node_modules/`).
  - `BlanketRunApi` (`AWS::Serverless::Api`) with CORS.
  - `BlanketRunApiFunction` (`AWS::Serverless::Function`, Python 3.11, `Handler: router.lambda_handler`) declaring **27 API Gateway events across 23 unique paths**.
- **Why one router Lambda locally?** Under `sam local start-api --warm-containers EAGER`, separate Lambda functions run in isolated containers with separate `/tmp` filesystems. Routing all 27 API Gateway events through one warm function keeps SQLite shared across the entire workflow.
- **Two local execution modes:**
  1. **Custom Local Lambda Proxy Adapter (`backend/local_server.py`, port `3001`):** Active default runner on machines without Docker/SAM CLI. Executes the exact same `router.lambda_handler` against host-persistent `data/blanketrun.sqlite3`. *This is custom Python adapter code, not AWS SAM CLI execution.*
  2. **AWS SAM CLI Local (`sam local start-api`, port `3000`):** Runs `BlanketRunApiFunction` in a local Docker container using `env.local.json`. Requires AWS SAM CLI installed and Docker Desktop running.

---

## Local Installation & Startup

### Prerequisites
- Python **3.11+**
- Node.js **18+** and `npm`
- *(Optional, for container-based SAM CLI execution only)*: AWS SAM CLI + Docker Desktop running

### One-Command Startup (Windows PowerShell — Local Lambda Proxy Adapter)

```powershell
.\scripts\start_local.ps1
```

### Manual Startup (Two Terminals)

**Terminal 1 — Backend API (`http://127.0.0.1:3001`):**
```powershell
python .\scripts\init_db.py
python .\backend\local_server.py
```

**Terminal 2 — Frontend UI (`http://localhost:5173`):**
```powershell
cd .\frontend
npm install
npm run dev
```

### Running via AWS SAM CLI Locally (Optional — Requires SAM CLI + Docker Desktop)

```powershell
.\scripts\start_sam_local.ps1
```

Or manually:
```powershell
sam build
sam local start-api --env-vars env.local.json --warm-containers EAGER
```

Then start the frontend pointing at port `3000`:
```powershell
cd .\frontend
$env:VITE_API_BASE_URL = "http://127.0.0.1:3000"
npm run dev
```

### Resetting Demonstration Data

Use **Reset Demo Dataset** in the operations sidebar footer, or run:
```powershell
python .\scripts\init_db.py --reset
```

---

## Testing Instructions

```powershell
# 1. Backend unit, integration, concurrency & data integrity suite
python -m pytest -v

# 2. SAM template PyYAML, CodeUri, handler import & route-parity check
python .\scripts\validate_template.py

# 3. Frontend production build
cd .\frontend
npm run build
```

---

## Demo Video

- **YouTube URL:** `[PLACEHOLDER — Insert public/unlisted YouTube demo link before final submission]`
- **Demo Script:** [DEMO_SCRIPT.md](DEMO_SCRIPT.md)

## Team Members

- `[Team Member 1 Name]` — `[Role]` · `[GitHub / Email Placeholder]`
- `[Team Member 2 Name]` — `[Role]` · `[GitHub / Email Placeholder]`
- `[Add or remove rows as registered on Winter Hacks 2026]`

## AI Tools Disclosure

- **Google Antigravity** (AI coding assistant): Used for scaffolding, Python Lambda handlers, SQLite schema/constraints, React/Vite frontend components, CSS styling, pytest suites, documentation, and local QA inspection.
- **AI Image Generation (`image-generator`):** Used to generate the three illustrative editorial images in `frontend/public/images/` (`hero-relief-depot.jpg`, `volunteer-handoff.jpg`, `shelter-intake.jpg`). They do not depict real relief operations or donations.

See [docs/AI_DISCLOSURE.md](docs/AI_DISCLOSURE.md) for full details.

## Known Limitations

- **`sam local start-api` not yet executed on the development host** because `sam` CLI is not installed and Docker Desktop daemon was not running during audit. `template.yaml` is validated via PyYAML and route-parity checks; container execution should be verified on a machine with SAM CLI + Docker if required.
- **Containerized SQLite persistence:** Under `sam local start-api`, `/tmp/blanketrun/blanketrun.sqlite3` persists only while the warm container stays running. Restarting `sam local start-api` re-seeds the demo dataset. The default local adapter persists permanently to `data/blanketrun.sqlite3`.
- **Single-node SQLite database:** Designed for zero-credential local operation. A multi-region cloud production deployment should replace SQLite with Amazon DynamoDB (conditional writes) or Amazon RDS/Aurora and split `router.py` back into independent domain Lambdas.
- **No user authentication:** Volunteer switching and coordinator controls are intentionally open for local hackathon demonstration without external identity providers.
- **Demonstration data:** Seeded donations, volunteers, shelters, and requests are synthetic demonstration records flagged `is_demo = 1` and marked `[DEMO]` in the UI.
