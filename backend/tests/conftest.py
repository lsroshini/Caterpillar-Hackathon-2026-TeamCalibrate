"""Synthetic fleets for advisor tests.

Hand-built rather than loaded from the CSV: each fixture isolates one situation so a failing
test names the behaviour that broke, and the suite stays honest if the dataset is reseeded.
"""

import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

AS_OF = date(2025, 7, 14)

# Roughly Bengaluru / Chennai (~290 km) and Kochi (~2000 km from Delhi NCR)
NEAR_A = (12.97, 77.59)
NEAR_B = (13.08, 80.27)
FAR = (28.61, 77.21)


def make_rental(
    rid,
    equipment_id,
    site_id,
    *,
    utilization=72.0,
    engine=7.0,
    idle=2.7,
    days=14,
    status="returned",
    rate=10000,
    checkout_offset=10,
    equipment_type="Excavator",
    fuel_ratio=1.05,
    fuel_rate=12.6,
    oem_rate=12.0,
    co2=1500.0,
    gps_deviation=1.0,
    overdue_days=0,
    site_city="Testville",
    lat=NEAR_A[0],
    lng=NEAR_A[1],
    operator_id="OP001",
):
    checkout = AS_OF - timedelta(days=checkout_offset)
    return {
        "id": rid,
        "equipment_id": equipment_id,
        "site_id": site_id,
        "operator_id": operator_id,
        "operator_assigned": operator_id is not None,
        "checkout_date": checkout.isoformat(),
        "expected_return_date": (checkout + timedelta(days=days)).isoformat(),
        "actual_return_date": None if status in ("rented", "overdue") else AS_OF.isoformat(),
        "rental_days": days,
        "status": status,
        "checkout_method": "QR_Scan",
        "engine_hours_per_day": engine,
        "idle_hours_per_day": idle,
        "utilization_pct": utilization,
        "fuel_consumed_per_day_liters": fuel_rate * engine,
        "fuel_consumed_total_liters": fuel_rate * engine * days,
        "fuel_rate_lph_actual": fuel_rate,
        "fuel_efficiency_ratio": fuel_ratio,
        "daily_rate_inr": rate,
        "total_cost_inr": rate * days,
        "overdue_days": overdue_days,
        "overdue_penalty_inr": 0,
        "co2_emission_kg": co2,
        "co2_per_engine_hour_kg": 20.0,
        "gps_latitude": lat,
        "gps_longitude": lng,
        "gps_deviation_km": gps_deviation,
        "vibration_avg_mms": 3.0,
        "equipment_type": equipment_type,
        "model": "Test Model",
        "oem_fuel_rate_lph": oem_rate,
        "site_city": site_city,
        "project_type": "Highway Construction",
        "project_phase": "Earthwork",
        "site_latitude": lat,
        "site_longitude": lng,
    }


def make_site(site_id, lat, lng, city="Testville"):
    return {
        "id": site_id,
        "city": city,
        "project_type": "Highway Construction",
        "project_phase": "Earthwork",
        "latitude": lat,
        "longitude": lng,
    }


def make_equipment(eid, etype="Excavator", status="available", rate=10000, oem=12.0):
    return {
        "id": eid,
        "type": etype,
        "model": "Test Model",
        "daily_rate_inr": rate,
        "oem_fuel_rate_lph": oem,
        "current_status": status,
    }


@pytest.fixture
def balanced_fleet():
    """Every site and machine sitting near the fleet average — nothing to recommend."""
    rentals, equipment = [], []
    for s in range(3):
        site_id = f"S{s:03d}"
        for m in range(20):
            eid = f"EQ{s}{m:02d}"
            rentals.append(make_rental(
                f"r{s}{m}", eid, site_id,
                utilization=72.0, engine=7.0, idle=2.7,
                checkout_offset=10 + m,
                lat=NEAR_A[0] + s, lng=NEAR_A[1] + s,
            ))
            equipment.append(make_equipment(eid, status="rented"))
    sites = [make_site(f"S{s:03d}", NEAR_A[0] + s, NEAR_A[1] + s) for s in range(3)]
    return rentals, equipment, sites


@pytest.fixture
def imbalanced_fleet():
    """A hot receiver and an underused donor, close enough that a transfer pays."""
    rentals, equipment = [], []

    # Hot site S001 — high utilization across many rentals
    for m in range(20):
        eid = f"EQH{m:02d}"
        rentals.append(make_rental(
            f"h{m}", eid, "S001",
            utilization=90.0, engine=9.5, idle=1.0,
            checkout_offset=10 + m, lat=NEAR_A[0], lng=NEAR_A[1],
        ))
        equipment.append(make_equipment(eid, status="rented"))

    # Cold site S002 — low utilization, includes one ACTIVE donor
    for m in range(20):
        eid = f"EQC{m:02d}"
        active = m == 0
        rentals.append(make_rental(
            f"c{m}", eid, "S002",
            utilization=45.0, engine=3.5, idle=4.0,
            status="rented" if active else "returned",
            checkout_offset=5 if active else 10 + m,
            days=30 if active else 14,
            lat=NEAR_B[0], lng=NEAR_B[1], site_city="Farville",
        ))
        equipment.append(make_equipment(eid, status="rented"))

    sites = [
        make_site("S001", *NEAR_A),
        make_site("S002", *NEAR_B, city="Farville"),
    ]
    return rentals, equipment, sites


@pytest.fixture
def distant_fleet(imbalanced_fleet):
    """Same imbalance, but the donor is too far for the haul to pay for itself."""
    rentals, equipment, _ = imbalanced_fleet
    for r in rentals:
        if r["site_id"] == "S002":
            r["site_latitude"], r["site_longitude"] = FAR
    sites = [make_site("S001", *NEAR_A), make_site("S002", *FAR, city="Farville")]
    return rentals, equipment, sites


@pytest.fixture
def thin_fleet():
    """Fewer rentals than MIN_WINDOW_RENTALS — the window must widen and say so."""
    rentals, equipment = [], []
    for m in range(6):
        eid = f"EQT{m:02d}"
        rentals.append(make_rental(
            f"t{m}", eid, "S001",
            checkout_offset=40 + m * 30,  # spread beyond a 90d window
        ))
        equipment.append(make_equipment(eid, status="rented"))
    return rentals, equipment, [make_site("S001", *NEAR_A)]
