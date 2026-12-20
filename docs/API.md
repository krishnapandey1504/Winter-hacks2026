# BlanketRun API Reference

All endpoints accept and return JSON, follow **API Gateway Proxy Integration v1** event/response conventions, and include `X-BlanketRun-Runtime` response headers identifying whether execution is `local-lambda-adapter` or `sam-local`.

Base URLs:
- Local Lambda Proxy Adapter: `http://127.0.0.1:3001` (proxied automatically via Vite at `/api`)
- AWS SAM CLI Local: `http://127.0.0.1:3000`

Optional header:
- `X-Actor-Name`: attributed actor recorded in `audit_logs` and `inventory_movements`.

---

## System & Dashboard (`backend/handlers/system.py`)

### `GET /api/health`
Returns runtime identity, `is_aws_deployed: false`, SQLite metadata, and demo/live donation counts.

### `GET /api/item-types`
Lists canonical winter relief item types (`wool_blanket`, `thermal_quilt`, `winter_coat`, `fleece_jacket`, `thermal_gloves`, `thermal_socks`).

### `GET /api/stats`
Aggregates every live KPI directly from SQLite:
- `summary`: `total_donated_items`, `inventory_received`, `inventory_reserved`, `inventory_distributed`, `inventory_available`, `pending_shelter_requests`, `urgent_requests`, `critical_requests`, `active_volunteers`, `completed_distributions`, etc.
- `inventory_breakdown`: per-item stock states.
- `urgent_requests`: top 8 open `critical`/`high` requests ranked deterministically.
- `recent_activity`: 10 latest `audit_logs` records.
- `data_origin`: transparent `has_demo_data`, `demo_donations`, `live_donations`.

### `GET /api/audit?entity_type=&limit=50`
Returns immutable audit records ordered newest first (limit capped at 200).

### `POST /api/admin/reset-demo`
Restores the clean baseline demonstration seed dataset (`is_demo = 1`) and appends a `demo_dataset_reset` audit entry.

---

## Donations (`backend/handlers/donations.py`)

### `GET /api/donations?status=&item_type_code=&q=`
Lists donations joined with linked pickup task and assigned volunteer details.

### `POST /api/donations`
Validates input, inserts a live donation (`is_demo = 0`), atomically creates an open `pickup_tasks` row (`status = 'available'`), and writes an audit log.

Request:
```json
{
  "donor_name": "Harbour Relief Club",
  "contact": "+91 99001 44556",
  "locality": "Basavanagudi",
  "item_type_code": "wool_blanket",
  "quantity": 40,
  "pickup_window": "Today 17:00-19:00",
  "notes": "Two tied bales at gate"
}
```
Response (`201 Created`): returns `donation`, `pickup_task` (`id`, `code`, `status: "available"`), and confirmation `message`.

### `GET /api/donations/{id}`
Returns single donation details and linked task state.

---

## Volunteers & Atomic Pickup Tasks (`backend/handlers/volunteers.py`)

### `GET /api/volunteers`
Lists volunteers with live `active_tasks` and `completed_tasks` counts.

### `POST /api/volunteers`
Registers a new persistent volunteer profile (`name`, `phone`, optional `email`, `locality`, `vehicle_type`).

### `GET /api/tasks?status=&volunteer_id=&locality=&item_type_code=&q=`
Lists pickup tasks ordered by actionability (`available`, `claimed`, `picked_up`, `delivered_to_depot`).

### `GET /api/tasks/{id}`
Returns task detail plus chronological `audit_logs` history for that task.

### `POST /api/tasks/{id}/claim`
Atomically claims an open pickup task using SQLite `BEGIN IMMEDIATE` + conditional `UPDATE`:
```json
{ "volunteer_id": 1 }
```
- `200 OK`: claim succeeded; task moves to `claimed`, `version` increments, donation moves to `assigned`.
- `409 Conflict` (`error_code: "TASK_ALREADY_CLAIMED"`): another volunteer claimed the task first.
- `404 Not Found`: task or volunteer does not exist.

### `PATCH /api/tasks/{id}/status`
Strict state machine transitions:
- `claimed` → `picked_up` (donation moves to `picked_up`)
- `claimed` → `cancelled` (releases task back to `available`, donation reverts to `pending_pickup`)
- `picked_up` → `delivered_to_depot` (atomically adds quantity to `inventory.quantity_received` and `quantity_available`, appends `intake` movement, sets donation to `received`)

Body:
```json
{ "status": "delivered_to_depot", "volunteer_id": 1, "note": "Verified at central bay" }
```

---

## Shelters & Demand Requests (`backend/handlers/shelters.py`)

### `GET /api/shelters?status=&q=`
Lists shelters with live aggregated `total_requested`, `total_allocated`, `total_fulfilled`, `open_request_count`, and `critical_open_count`.

### `POST /api/shelters`
Creates a shelter record (`name`, `locality`, `address`, `contact_name`, `contact_phone`, `capacity`, `current_occupancy`, `status`).

### `GET /api/shelters/{id}/requests`
Lists requests belonging to one shelter ordered by urgency then FIFO.

### `POST /api/shelters/{id}/requests`
Logs a new demand request:
```json
{
  "item_type_code": "wool_blanket",
  "quantity_required": 35,
  "urgency": "critical",
  "notes": "Overnight cold wave influx"
}
```

### `GET /api/requests?urgency=&status=&shelter_id=&item_type_code=&q=`
Lists all shelter requests with computed `remaining_needed`.

### `PATCH /api/requests/{id}`
Updates `urgency` (`critical`, `high`, `medium`, `low`) or cancels an unallocated pending request (`status: "cancelled"`). Rejects cancellation (`409`) if stock is already allocated or fulfilled.

---

## Inventory (`backend/handlers/inventory.py`)

### `GET /api/inventory?category=&q=`
Returns reconciled balances (`quantity_received`, `quantity_reserved`, `quantity_distributed`, `quantity_available`, `open_demand_units`, `ledger_balanced`) and aggregate `totals`.

### `GET /api/inventory/movements?item_type_code=&movement_type=&limit=60`
Returns append-only stock movement ledger (`intake`, `reserve`, `deliver`, `release`).

---

## Deterministic Allocation & Distributions (`backend/handlers/distributions.py`)

### `POST /api/allocations/preview`
Pure read-only dry run returning exact ranking order, `available_before`, `allocated_quantity`, `shortfall_quantity`, `available_after`, and `outcome` (`full_allocation`, `partial_allocation`, `unfulfilled_no_stock`).

### `POST /api/allocations/run`
Executes the exact same deterministic plan atomically inside `BEGIN IMMEDIATE`, creating an `allocation_runs` record, reserving stock, updating `shelter_requests`, inserting `distributions` (`status = 'allocated'`), appending `inventory_movements`, and logging `audit_logs`.

### `GET /api/allocations/runs`
Lists the 25 most recent allocation run summaries.

### `GET /api/distributions?status=&urgency=&q=`
Lists distribution orders joined with shelter, request, run, item, and POD data.

### `PATCH /api/distributions/{id}/status`
Valid transitions:
- `allocated` → `dispatched` (requires `assigned_vehicle`, `driver_name`)
- `dispatched` → `delivered` (Proof of Delivery: requires `pod_recipient_name`, `pod_reference_code`, optional `pod_notes`; atomically moves `reserved → distributed` and updates request fulfilment)
- `allocated` / `dispatched` → `cancelled` (optional `reason`; atomically releases `reserved → available` and reopens request demand)

---

## Error Response Envelope

```json
{
  "error": "Task TSK-1010 is no longer available (status: claimed). Duplicate assignment blocked.",
  "error_code": "TASK_ALREADY_CLAIMED",
  "details": {
    "task_code": "TSK-1010",
    "current_status": "claimed"
  }
}
```
