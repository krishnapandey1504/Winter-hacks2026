# BlanketRun — Three-Minute Hackathon Demo Script

**Goal:** Show a live, end-to-end donor-to-delivery workflow powered by Python AWS Lambda handlers, persistent SQLite storage, atomic volunteer claims, and the deterministic allocation engine — with zero fake buttons or fabricated impact claims.

---

## Pre-Demo Check (10 seconds before presenting)
1. Ensure backend (`python backend/local_server.py`) and frontend (`npm run dev`) are running.
2. Open `http://localhost:5173`.
3. Optionally reset baseline seed data (`Reset Demo Dataset` in `/ops` sidebar footer) so the shortfall & pending requests demo cleanly.

---

## 0:00 – 0:30 · Problem & Landing Page (`/`)
- Point out the Swiss editorial aesthetic (warm ivory, charcoal, terracotta, dense ledgers) built for humanitarian operations instead of a generic dashboard template.
- Highlight the **Live Application Ledger** sourced directly from `GET /api/stats` and point out the transparent **`Includes Demo Seed Donations`** badge and **`Local Lambda Proxy Adapter · Not AWS-deployed`** indicator.
- Explain the 4 core failures BlanketRun fixes: fragmented intake, duplicate volunteer pickups, blind inventory, and delayed distribution.

## 0:30 – 1:05 · Register a Live Donation (`/donate`)
- Click **Donate Winter Items**.
- Submit a realistic test donation: e.g. Donor `Civic Reading Room`, Contact `+91 98450 33119`, Locality `Malleshwaram`, Item `Heavy Wool Blanket`, Quantity `30`, Window `Today 18:00–21:00`.
- Show the instant printable confirmation receipt with reference `DON-10xx` and auto-published volunteer task `TSK-10xx`.

## 1:05 – 1:45 · Atomic Volunteer Claim & Depot Intake (`/volunteer`)
- Open **Volunteer Workspace**. Point out the active volunteer switcher and `BEGIN IMMEDIATE` atomic lock note.
- Filter or locate the new `TSK-10xx` row and click **Claim Task**.
- Explain duplicate-claim protection: *"In `tests/test_concurrency.py`, 12 threads hit this exact endpoint simultaneously — 1 wins (`200`), 11 get `409 Conflict`."*
- Under **Assigned to…**, click **Mark Picked Up** → **Deliver to Depot**.
- Point out the toast confirming **`+30 pcs added to depot inventory`**.

## 1:45 – 2:35 · Deterministic Allocation & Proof of Delivery (`/distributions`)
- Visit **Inventory Ledger** briefly (`/inventory`) to show `received = reserved + distributed + available` balanced across every item type, with the new `+30` intake movement at the top.
- Open **Distributions & POD** (`/distributions`).
- Click **Preview Allocation** — highlight the dry-run ranking table:
  - Critical requests (`REQ-1010`, `REQ-1013`) ALWAYS rank ahead of High/Medium/Low, FIFO within tier.
  - Show a partial fill / shortfall clearly capped against real available stock (never over-allocated).
- Click **Run Deterministic Allocation** to commit atomically.
- On a `dispatched` run (like `DST-1007`), click **Record POD**, enter Recipient Name & Reference Code, and click **Verify & Close Delivery** — moving stock from `reserved → distributed` atomically.

## 2:35 – 3:00 · Auditability, Tests & AWS SAM Story (`/ops` + terminal)
- Switch to the **Audit History** tab (or `/ops` Coordinator Dashboard) to show the live KPIs, Recharts stock chart, and immutable audit trail updated from the actions just performed.
- Close with architecture honesty: *"All 6 API routes are genuine Python 3.11 Lambda handlers defined in `template.yaml` for AWS SAM CLI local execution. With no cloud account required, they execute locally against persistent SQLite — zero credentials, zero fake deployment claims, and all 7 pytest tests including concurrency pass."*
