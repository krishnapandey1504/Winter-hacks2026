# BlanketRun — Three-Minute Hackathon Demo Script

**Target Duration:** 3:00  
**Pre-Demo Setup:** Start the app (`.\scripts\start_local.ps1`), open `http://localhost:5173`, and optionally click **Reset Demo Dataset** in the `/ops` sidebar footer so pending requests and shortfalls are fresh.

---

## 0:00 – 0:25 · 1. Problem Introduction (`/`)
- **Screen:** Landing Page (`http://localhost:5173/`)
- **Action:** Briefly scroll from the hero to the **Live Application Ledger** and point out the `Includes Demo Seed Donations` badge and `Local Lambda Proxy Adapter · Not AWS-deployed` footer pill.
- **Narration:** *"Every winter, community blanket drives lose hours to logistics—chat-thread donations, duplicate volunteer trips, and promised stock that isn't actually at the depot. BlanketRun is a deterministic winter relief operations network connecting donors, volunteers, coordinators, and shelters on one reconciled ledger. Every number on this page comes straight from SQLite, and our demonstration seed records are clearly tagged `[DEMO]`."*

## 0:25 – 0:55 · 2. Donation Registration (`/donate`)
- **Screen:** Click **Donate Winter Items** (`/donate`).
- **Action:** Fill and submit:
  - Donor: `Civic Reading Room`
  - Contact: `+91 98450 33119`
  - Locality: `Malleshwaram`
  - Item: `Heavy Wool Blanket`
  - Quantity: `30`
  - Pickup Availability: `Today 18:00–21:00`
- **Narration:** *"When a donor registers 30 wool blankets, validation runs on both client and server, persists the donation, and atomically publishes an unclaimed pickup task—here `DON-1014` linked to `TSK-1014`—with a printable receipt."*

## 0:55 – 1:20 · 3. Volunteer Task Assignment (`/volunteer`)
- **Screen:** Click **Open Volunteer Workspace** (`/volunteer`).
- **Action:** Locate `TSK-1014` under **Available Pickups**. Select an active volunteer in the **Acting As** dropdown and click **Claim Task**.
- **Narration:** *"Volunteers filter open pickups by locality and claim a task with one click. Notice it immediately leaves the open pool and moves to this volunteer's assigned queue."*

## 1:20 – 1:40 · 4. Duplicate-Claim Protection
- **Screen:** Stay on `/volunteer` (pointing to the atomic lock banner) or briefly reference `tests/test_concurrency.py`.
- **Action:** Point to `BEGIN IMMEDIATE + conditional UPDATE ... WHERE status = 'available'`. (Optionally mention or show the pytest output.)
- **Narration:** *"To stop two drivers heading to the same pickup, claiming runs inside a `BEGIN IMMEDIATE` transaction with a conditional update requiring `status = 'available'` and no owner. In our automated concurrency test, 12 threads hit the exact same claim endpoint simultaneously—exactly one gets `200 OK`, and the other 11 get `409 Conflict`."*

## 1:40 – 2:00 · 5. Inventory Updates (Depot Intake → `/inventory`)
- **Screen:** Under **Assigned** on `/volunteer`, click **Mark Picked Up** → **Deliver to Depot**. Then open `/inventory`.
- **Action:** Show the toast `+30 pcs added to depot inventory`, then highlight the `BALANCED` column and the new `+30` intake movement at the top of **Stock Movements**.
- **Narration:** *"Inventory never inflates when a donor pledges. It increases only when a volunteer physically delivers to the depot. On the Inventory Ledger, SQLite `CHECK` constraints enforce `received = reserved + distributed + available` across every item type."*

## 2:00 – 2:30 · 6. Deterministic Allocation (`/distributions`)
- **Screen:** Open **Distributions & POD** (`/distributions`).
- **Action:** Click **Preview Allocation** to display the dry-run ranking table, then click **Run Deterministic Allocation**.
- **Narration:** *"Next, the deterministic allocation engine ranks open shelter requests strictly by urgency—critical first, then FIFO—and caps every fill at available stock. Watch the preview: shortfalls are surfaced honestly, nothing is over-allocated, and committing reserves the stock inside a single transaction."*

## 2:30 – 2:48 · 7. Proof of Delivery (`/distributions`)
- **Screen:** Stay on `/distributions`.
- **Action:** On a `dispatched` row (such as `DST-1007`), click **Record POD**, enter Recipient Name `Suresh Rao` and Reference Code `POD-2026-DEMO`, then click **Verify & Close Delivery**. Briefly open the **Audit History** tab.
- **Narration:** *"A dispatch only completes once Proof of Delivery is signed with a recipient name and reference code. Stock transitions atomically from `reserved` to `distributed`, shelter fulfilment updates, and the entire trail is preserved in the immutable audit log."*

## 2:48 – 3:00 · 8. AWS SAM Local Execution & Close
- **Screen:** Brief glance at `template.yaml` / terminal output (or Coordinator Dashboard `/ops`).
- **Action:** Mention `template.yaml`, `validate_template.py`, and `pytest -v`.
- **Narration:** *"All 23 API paths are defined in `template.yaml` as a Python 3.11 AWS SAM Lambda router (`CodeUri: backend/`), with no cloud account or access keys required. When SAM CLI and Docker are available, `start_sam_local.ps1` runs it directly via `sam local start-api`. Locally here, our custom proxy adapter executes the exact same `router.lambda_handler` against persistent SQLite, with 11/11 pytest checks passing. Thank you!"*
