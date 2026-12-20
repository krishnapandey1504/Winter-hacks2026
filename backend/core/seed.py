"""Realistic, clearly labelled DEMONSTRATION seed dataset for BlanketRun.

Every record created here carries `is_demo = 1` so UI screens, APIs, and exports
can transparently distinguish demonstration data from live user submissions.
All numeric totals reconcile with strict SQLite CHECK constraints.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone

from core.db import record_audit, write_transaction

ITEM_TYPES = [
    ("wool_blanket", "Heavy Wool Blanket", "pcs", "Bedding", 1),
    ("thermal_quilt", "Thermal Quilt", "pcs", "Bedding", 2),
    ("winter_coat", "Insulated Winter Coat", "pcs", "Outerwear", 3),
    ("fleece_jacket", "Fleece Layer Jacket", "pcs", "Outerwear", 4),
    ("thermal_gloves", "Wool Insulated Gloves", "pairs", "Accessories", 5),
    ("thermal_socks", "Merino Thermal Socks", "pairs", "Accessories", 6),
]


def _iso_hours_ago(base: datetime, hours: float) -> str:
    dt = base - timedelta(hours=hours)
    return dt.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def seed_demo_data(conn: sqlite3.Connection, force: bool = False) -> bool:
    """Seed realistic demonstration records idempotently.

    Returns True if seed data was inserted, False if database already had records.
    """
    existing = conn.execute("SELECT COUNT(*) AS c FROM item_types").fetchone()["c"]
    has_ops_data = conn.execute("SELECT COUNT(*) AS c FROM shelters").fetchone()["c"] > 0

    if not force and existing > 0 and has_ops_data:
        return False

    now = datetime.now(timezone.utc)

    with write_transaction(conn) as cur:
        if force:
            for tbl in (
                "audit_logs",
                "distributions",
                "allocation_runs",
                "shelter_requests",
                "inventory_movements",
                "pickup_tasks",
                "donations",
                "inventory",
                "shelters",
                "volunteers",
                "item_types",
            ):
                cur.execute(f"DELETE FROM {tbl}")
            cur.execute("DELETE FROM sqlite_sequence")

        # 1. Item catalog + zeroed inventory rows
        for code, name, unit, category, sort_order in ITEM_TYPES:
            cur.execute(
                """
                INSERT OR IGNORE INTO item_types (code, name, unit, category, sort_order)
                VALUES (?, ?, ?, ?, ?)
                """,
                (code, name, unit, category, sort_order),
            )
            cur.execute(
                """
                INSERT OR IGNORE INTO inventory (
                    item_type_code, quantity_received, quantity_reserved,
                    quantity_distributed, quantity_available, updated_at
                ) VALUES (?, 0, 0, 0, 0, ?)
                """,
                (code, _iso_hours_ago(now, 72)),
            )

        # 2. Volunteers (clearly labelled demo records)
        volunteers = [
            ("VOL-1001", "Meera Nair (Demo)", "+91 98200 41102", "meera.demo@example.org", "Indiranagar", "Hatchback", "active", 70),
            ("VOL-1002", "Rohan Kulkarni (Demo)", "+91 98200 41109", "rohan.demo@example.org", "Jayanagar", "Cargo Van", "on_route", 66),
            ("VOL-1003", "Ananya Bose (Demo)", "+91 98200 41114", "ananya.demo@example.org", "Koramangala", "Scooter", "active", 60),
            ("VOL-1004", "Tariq Siddiqui (Demo)", "+91 98200 41128", "tariq.demo@example.org", "Malleshwaram", "SUV", "active", 54),
            ("VOL-1005", "Kavya Menon (Demo)", "+91 98200 41135", "kavya.demo@example.org", "Whitefield", "Hatchback", "off_duty", 48),
        ]
        for code, name, phone, email, locality, vehicle, status, hrs in volunteers:
            cur.execute(
                """
                INSERT INTO volunteers (
                    code, name, phone, email, locality, vehicle_type, availability_status, is_demo, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (code, name, phone, email, locality, vehicle, status, _iso_hours_ago(now, hrs)),
            )

        vol_map = {r["code"]: r["id"] for r in cur.execute("SELECT id, code FROM volunteers").fetchall()}

        # 3. Shelters
        shelters = [
            ("SHL-1001", "Central Station Night Shelter", "Majestic", "14 Platform Road, Near West Gate", "Suresh Rao", "+91 80 4100 1101", 180, 174, "at_capacity", 96),
            ("SHL-1002", "St. Jude Community Hall", "Shivajinagar", "22 Russell Market Lane", "Sister Hannah D'Souza", "+91 80 4100 1108", 120, 108, "active", 94),
            ("SHL-1003", "Old Depot Transit Refuge", "Yeshwanthpur", "8 Goods Shed Road", "Prakash Gowda", "+91 80 4100 1114", 150, 129, "active", 92),
            ("SHL-1004", "Eastside Civic Dormitory", "KR Puram", "41 Old Madras Service Rd", "Farida Begum", "+91 80 4100 1122", 110, 92, "active", 90),
            ("SHL-1005", "South Park Family Shelter", "Jayanagar", "7th Block Civic Complex", "Nitin Deshmukh", "+91 80 4100 1130", 85, 64, "active", 88),
        ]
        for code, name, locality, addr, cname, cphone, cap, occ, status, hrs in shelters:
            cur.execute(
                """
                INSERT INTO shelters (
                    code, name, locality, address, contact_name, contact_phone,
                    capacity, current_occupancy, status, is_demo, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)
                """,
                (code, name, locality, addr, cname, cphone, cap, occ, status, _iso_hours_ago(now, hrs)),
            )

        shl_map = {r["code"]: r["id"] for r in cur.execute("SELECT id, code FROM shelters").fetchall()}

        # 4. Donations & linked Pickup Tasks
        # Statuses cover every stage: received (builds initial inventory), picked_up, claimed, available
        donations = [
            # Received into depot inventory
            ("DON-1001", "Aarav Textiles Co-op", "ops@aaravtextiles.example.org", "Malleshwaram", "wool_blanket", 95, "09:00–12:00", "Baled wool blankets, dry-cleaned and tied.", "received", 62, "VOL-1002", "delivered_to_depot", 61, 60, 58),
            ("DON-1002", "Indiranagar Residents Guild", "+91 98450 22011", "Indiranagar", "wool_blanket", 45, "14:00–18:00", "Stacked at security gate.", "received", 55, "VOL-1001", "delivered_to_depot", 54, 53, 51),
            ("DON-1003", "Northridge Alumni Circle", "+91 98450 22018", "Koramangala", "thermal_quilt", 60, "10:00–13:00", "Double-stitched cotton shell quilts.", "received", 50, "VOL-1004", "delivered_to_depot", 49, 48, 46),
            ("DON-1004", "Bhatia Family Trust", "donations@bhatiatrust.example.org", "Jayanagar", "winter_coat", 52, "11:00–15:00", "Adult sizes M–XXL, sanitized.", "received", 46, "VOL-1002", "delivered_to_depot", 45, 44, 42),
            ("DON-1005", "HSR Running Club", "+91 98450 22029", "HSR Layout", "fleece_jacket", 48, "07:00–09:30", "Medium and large fleece zip layers.", "received", 42, "VOL-1003", "delivered_to_depot", 41, 40, 38),
            ("DON-1006", "St. Martha's Youth Wing", "+91 98450 22034", "Richmond Town", "thermal_gloves", 90, "15:00–19:00", "Bundled in cartons of 30 pairs.", "received", 39, "VOL-1001", "delivered_to_depot", 38, 37, 35),
            ("DON-1007", "Vijayanagar Knit Collective", "+91 98450 22042", "Vijayanagar", "thermal_socks", 120, "12:00–16:00", "New merino-blend pairs in sealed packs.", "received", 35, "VOL-1004", "delivered_to_depot", 34, 33, 31),
            # Active in transit (picked_up)
            ("DON-1008", "Cooke Town Bookshop", "+91 98450 22055", "Cooke Town", "wool_blanket", 30, "16:00–19:00", "Two cardboard boxes beside front desk.", "picked_up", 6, "VOL-1002", "picked_up", 5, 2.5, None),
            # Claimed awaiting pickup
            ("DON-1009", "Divya Krishnan", "+91 98450 22061", "Jayanagar", "winter_coat", 16, "18:00–20:30", "Please ring bell #4 on ground floor.", "assigned", 4.5, "VOL-1001", "claimed", 3.5, None, None),
            # Available pickup tasks waiting for volunteers
            ("DON-1010", "Lakeside Apartment Assoc.", "+91 98450 22074", "Ulsoor", "wool_blanket", 28, "Today 19:00–21:30", "Guardhouse pickup. Easy van access.", "pending_pickup", 3, None, "available", None, None, None),
            ("DON-1011", "Sandeep & Priya Verma", "sandeep.v@example.org", "Indiranagar", "thermal_quilt", 18, "Tomorrow 08:30–11:00", "Clean folded quilts in canvas bags.", "pending_pickup", 2, None, "available", None, None, None),
            ("DON-1012", "Koramangala Co-Work Hub", "+91 98450 22089", "Koramangala", "thermal_socks", 40, "Tomorrow 10:00–14:00", "Reception lobby collection box.", "pending_pickup", 1.2, None, "available", None, None, None),
            ("DON-1013", "Rajajinagar Tailors Guild", "+91 98450 22095", "Rajajinagar", "fleece_jacket", 22, "Tomorrow 11:00–16:00", "Freshly mended warm fleece jackets.", "pending_pickup", 0.6, None, "available", None, None, None),
        ]

        received_totals: dict[str, int] = {code: 0 for code, *_ in ITEM_TYPES}
        for (
            dcode,
            donor,
            contact,
            locality,
            item_code,
            qty,
            window,
            notes,
            d_status,
            created_h,
            vol_code,
            t_status,
            claimed_h,
            picked_h,
            delivered_h,
        ) in donations:
            created_ts = _iso_hours_ago(now, created_h)
            updated_ts = _iso_hours_ago(now, delivered_h or picked_h or claimed_h or created_h)
            cur.execute(
                """
                INSERT INTO donations (
                    code, donor_name, contact, locality, item_type_code, quantity,
                    pickup_window, notes, status, is_demo, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (dcode, donor, contact, locality, item_code, qty, window, notes, d_status, created_ts, updated_ts),
            )
            don_id = cur.lastrowid
            tcode = dcode.replace("DON", "TSK")
            vol_id = vol_map[vol_code] if vol_code else None
            cur.execute(
                """
                INSERT INTO pickup_tasks (
                    code, donation_id, assigned_volunteer_id, status,
                    claimed_at, picked_up_at, delivered_at, version, notes, is_demo, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (
                    tcode,
                    don_id,
                    vol_id,
                    t_status,
                    _iso_hours_ago(now, claimed_h) if claimed_h is not None else None,
                    _iso_hours_ago(now, picked_h) if picked_h is not None else None,
                    _iso_hours_ago(now, delivered_h) if delivered_h is not None else None,
                    3 if t_status == "delivered_to_depot" else (2 if vol_id else 1),
                    notes,
                    created_ts,
                    updated_ts,
                ),
            )
            if d_status == "received":
                received_totals[item_code] += qty
                cur.execute(
                    """
                    INSERT INTO inventory_movements (
                        item_type_code, movement_type, quantity_delta, balance_available_after,
                        reference_type, reference_id, actor, note, created_at
                    ) VALUES (?, 'intake', ?, ?, 'pickup_task', ?, ?, ?, ?)
                    """,
                    (
                        item_code,
                        qty,
                        received_totals[item_code],
                        tcode,
                        vol_code or "System",
                        f"Demo intake from {donor}",
                        updated_ts,
                    ),
                )

        # Apply initial received totals to inventory
        for item_code, total_rx in received_totals.items():
            cur.execute(
                """
                UPDATE inventory
                SET quantity_received = ?, quantity_available = ?, updated_at = ?
                WHERE item_type_code = ?
                """,
                (total_rx, total_rx, _iso_hours_ago(now, 31), item_code),
            )

        # 5. Shelter Requests (mix of fulfilled, allocated, partially_allocated, and pending across urgencies)
        # Careful inventory math after seed distributions:
        #   wool_blanket:  rx=140 -> dist=50, res=35, avail=55
        #   thermal_quilt: rx=60  -> dist=20, res=15, avail=25
        #   winter_coat:   rx=52  -> dist=18, res=12, avail=22
        #   fleece_jacket: rx=48  -> dist=10, res=0,  avail=38
        #   thermal_gloves:rx=90  -> dist=30, res=0,  avail=60
        #   thermal_socks: rx=120 -> dist=40, res=0,  avail=80
        requests = [
            ("REQ-1001", "SHL-1001", "wool_blanket", 50, 0, 50, "critical", "fulfilled", "Overnight influx at west platform wing.", 28),
            ("REQ-1002", "SHL-1002", "thermal_quilt", 20, 0, 20, "high", "fulfilled", "Senior residents bedding replacement.", 26),
            ("REQ-1003", "SHL-1003", "winter_coat", 18, 0, 18, "high", "fulfilled", "Day-labour night arrivals lacking coats.", 24),
            ("REQ-1004", "SHL-1004", "thermal_gloves", 30, 0, 30, "medium", "fulfilled", "Early shift outdoor commuters.", 22),
            ("REQ-1005", "SHL-1005", "thermal_socks", 40, 0, 40, "low", "fulfilled", "Children & elders ward replenishment.", 20),
            ("REQ-1006", "SHL-1001", "fleece_jacket", 10, 0, 10, "medium", "fulfilled", "Inner thermal layers for new intake.", 18),
            # Currently reserved/dispatched/allocated
            ("REQ-1007", "SHL-1001", "wool_blanket", 35, 35, 0, "critical", "allocated", "Cold snap forecast — overflow cots open.", 9),
            ("REQ-1008", "SHL-1003", "thermal_quilt", 15, 15, 0, "high", "allocated", "North hall east bay mattresses.", 8),
            ("REQ-1009", "SHL-1002", "winter_coat", 12, 12, 0, "critical", "allocated", "Emergency intake from bus terminal.", 7),
            # Pending requests ready for deterministic allocation demo!
            ("REQ-1010", "SHL-1002", "wool_blanket", 45, 0, 0, "critical", "pending", "45 wool blankets required before midnight drop to 9°C.", 5),
            ("REQ-1011", "SHL-1003", "wool_blanket", 30, 0, 0, "high", "pending", "Supplemental bedding for second floor bay.", 4),
            ("REQ-1012", "SHL-1004", "thermal_quilt", 35, 0, 0, "high", "pending", "Family wing expansion requires quilts (tests partial fill).", 3.5),
            ("REQ-1013", "SHL-1004", "winter_coat", 28, 0, 0, "critical", "pending", "Urgent adult coats (exceeds remaining 22 coats to demonstrate shortfall).", 3),
            ("REQ-1014", "SHL-1005", "thermal_gloves", 36, 0, 0, "medium", "pending", "Standard weekly cold-weather pack.", 2.2),
            ("REQ-1015", "SHL-1005", "thermal_socks", 50, 0, 0, "low", "pending", "Routine stock refill.", 1.5),
        ]

        for rcode, scode, item_code, req_q, alloc_q, fulf_q, urg, st, note, hrs in requests:
            ts = _iso_hours_ago(now, hrs)
            cur.execute(
                """
                INSERT INTO shelter_requests (
                    code, shelter_id, item_type_code, quantity_required, quantity_allocated,
                    quantity_fulfilled, urgency, status, notes, is_demo, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (rcode, shl_map[scode], item_code, req_q, alloc_q, fulf_q, urg, st, note, ts, ts),
            )

        req_map = {r["code"]: r["id"] for r in cur.execute("SELECT id, code FROM shelter_requests").fetchall()}

        # 6. Historical allocation run + distributions (delivered + dispatched + allocated)
        run_ts = _iso_hours_ago(now, 17)
        cur.execute(
            """
            INSERT INTO allocation_runs (
                code, triggered_by, requests_evaluated, requests_allocated,
                total_units_allocated, shortfall_units, summary_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "RUN-1001",
                "Coordinator Seed",
                9,
                9,
                230,
                0,
                '{"note":"Initial demonstration baseline run","is_demo":true}',
                run_ts,
            ),
        )
        run_id = cur.lastrowid

        distributions = [
            # Delivered with POD
            ("DST-1001", "SHL-1001", "REQ-1001", "wool_blanket", 50, "critical", "delivered", "KA-01-BR-14", "Rohan Kulkarni (Demo)", 16, 15, "Suresh Rao", "POD-2026-011", "Counted and signed at west gate."),
            ("DST-1002", "SHL-1002", "REQ-1002", "thermal_quilt", 20, "high", "delivered", "KA-01-BR-08", "Tariq Siddiqui (Demo)", 15, 14, "Sister Hannah D'Souza", "POD-2026-012", "Stored in dry linen room."),
            ("DST-1003", "SHL-1003", "REQ-1003", "winter_coat", 18, "high", "delivered", "KA-01-BR-14", "Rohan Kulkarni (Demo)", 14, 13, "Prakash Gowda", "POD-2026-013", "All hangers verified."),
            ("DST-1004", "SHL-1004", "REQ-1004", "thermal_gloves", 30, "medium", "delivered", "KA-01-BR-03", "Meera Nair (Demo)", 13, 12, "Farida Begum", "POD-2026-014", "Received intact."),
            ("DST-1005", "SHL-1005", "REQ-1005", "thermal_socks", 40, "low", "delivered", "KA-01-BR-05", "Ananya Bose (Demo)", 12, 11, "Nitin Deshmukh", "POD-2026-015", "Sealed packs confirmed."),
            ("DST-1006", "SHL-1001", "REQ-1006", "fleece_jacket", 10, "medium", "delivered", "KA-01-BR-03", "Meera Nair (Demo)", 11, 10, "Suresh Rao", "POD-2026-016", "Handed to evening desk."),
            # Dispatched (in transit to shelter, awaiting POD)
            ("DST-1007", "SHL-1001", "REQ-1007", "wool_blanket", 35, "critical", "dispatched", "KA-01-BR-14", "Rohan Kulkarni (Demo)", 1.5, None, None, None, None),
            # Allocated (reserved at depot, awaiting dispatch)
            ("DST-1008", "SHL-1003", "REQ-1008", "thermal_quilt", 15, "high", "allocated", "", "", None, None, None, None, None),
            ("DST-1009", "SHL-1002", "REQ-1009", "winter_coat", 12, "critical", "allocated", "", "", None, None, None, None, None),
        ]

        inv_state: dict[str, dict[str, int]] = {
            r["item_type_code"]: {
                "received": r["quantity_received"],
                "reserved": r["quantity_reserved"],
                "distributed": r["quantity_distributed"],
                "available": r["quantity_available"],
            }
            for r in cur.execute("SELECT * FROM inventory").fetchall()
        }

        for (
            dcode,
            scode,
            rcode,
            item_code,
            qty,
            urg,
            st,
            veh,
            drv,
            disp_h,
            deliv_h,
            pod_name,
            pod_ref,
            pod_notes,
        ) in distributions:
            created_ts = _iso_hours_ago(now, 10 if st != "delivered" else 17)
            updated_ts = _iso_hours_ago(now, deliv_h or disp_h or 7)
            cur.execute(
                """
                INSERT INTO distributions (
                    code, allocation_run_id, shelter_id, shelter_request_id, item_type_code,
                    quantity, urgency, status, assigned_vehicle, driver_name,
                    dispatched_at, delivered_at, pod_recipient_name, pod_reference_code,
                    pod_notes, is_demo, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (
                    dcode,
                    run_id,
                    shl_map[scode],
                    req_map[rcode],
                    item_code,
                    qty,
                    urg,
                    st,
                    veh,
                    drv,
                    _iso_hours_ago(now, disp_h) if disp_h is not None else None,
                    _iso_hours_ago(now, deliv_h) if deliv_h is not None else None,
                    pod_name,
                    pod_ref,
                    pod_notes,
                    created_ts,
                    updated_ts,
                ),
            )

            s = inv_state[item_code]
            s["available"] -= qty
            cur.execute(
                """
                INSERT INTO inventory_movements (
                    item_type_code, movement_type, quantity_delta, balance_available_after,
                    reference_type, reference_id, actor, note, created_at
                ) VALUES (?, 'reserve', ?, ?, 'distribution', ?, 'Allocation Engine', ?, ?)
                """,
                (item_code, -qty, s["available"], dcode, f"Reserved for {scode} ({rcode})", created_ts),
            )
            if st == "delivered":
                s["distributed"] += qty
                cur.execute(
                    """
                    INSERT INTO inventory_movements (
                        item_type_code, movement_type, quantity_delta, balance_available_after,
                        reference_type, reference_id, actor, note, created_at
                    ) VALUES (?, 'deliver', ?, ?, 'distribution', ?, ?, ?, ?)
                    """,
                    (
                        item_code,
                        -qty,
                        s["available"],
                        dcode,
                        drv or "Coordinator",
                        f"Delivered to {scode} ({pod_ref})",
                        updated_ts,
                    ),
                )
            else:
                s["reserved"] += qty

        for item_code, s in inv_state.items():
            cur.execute(
                """
                UPDATE inventory
                SET quantity_reserved = ?, quantity_distributed = ?, quantity_available = ?, updated_at = ?
                WHERE item_type_code = ?
                """,
                (s["reserved"], s["distributed"], s["available"], _iso_hours_ago(now, 1.5), item_code),
            )

        # 7. Initial Audit Logs
        audit_entries = [
            ("system", "SEED-2026", "demo_dataset_loaded", "System", {"label": "Winter Hacks 2026 demonstration dataset", "is_demo": True}, 72),
            ("allocation_run", "RUN-1001", "allocation_completed", "Coordinator Seed", {"allocated_units": 230, "requests_allocated": 9}, 17),
            ("distribution", "DST-1001", "proof_of_delivery_recorded", "Rohan Kulkarni (Demo)", {"shelter": "SHL-1001", "pod_reference": "POD-2026-011", "quantity": 50}, 15),
            ("distribution", "DST-1006", "proof_of_delivery_recorded", "Meera Nair (Demo)", {"shelter": "SHL-1001", "pod_reference": "POD-2026-016", "quantity": 10}, 10),
            ("pickup_task", "TSK-1008", "status_updated", "Rohan Kulkarni (Demo)", {"from": "claimed", "to": "picked_up", "item": "wool_blanket", "quantity": 30}, 2.5),
            ("distribution", "DST-1007", "distribution_dispatched", "Coordinator", {"shelter": "SHL-1001", "vehicle": "KA-01-BR-14", "quantity": 35}, 1.5),
            ("shelter_request", "REQ-1013", "request_created", "Farida Begum", {"shelter": "SHL-1004", "item": "winter_coat", "quantity": 28, "urgency": "critical"}, 3.0),
            ("pickup_task", "TSK-1010", "task_created", "System", {"donation": "DON-1010", "locality": "Ulsoor", "quantity": 28}, 3.0),
        ]
        for etype, eid, action, actor, details, hrs in audit_entries:
            record_audit(cur, etype, eid, action, actor, details, created_at=_iso_hours_ago(now, hrs))

    return True
