"""CSV → Neon seeder.

Parses rental_tracking_dataset.csv and normalizes it into
equipment / sites / operators / rentals, then derives equipment status
and generates alerts for overdue + active rentals.

Run:  python seed.py [--reset]
"""

import asyncio
import csv
import sys
from datetime import datetime, timedelta, timezone

from prisma import Prisma

from config import CSV_PATH


def parse_date(value: str):
    if not value:
        return None
    return datetime.strptime(value.strip(), "%Y-%m-%d").replace(tzinfo=timezone.utc)


def parse_float(value: str, default=None):
    if value is None or value == "":
        return default
    return float(value)


async def seed(reset: bool = False):
    db = Prisma()
    await db.connect()

    if reset:
        print("Clearing existing data...")
        await db.alert.delete_many()
        await db.anomaly.delete_many()
        await db.rental.delete_many()
        await db.equipment.delete_many()
        await db.site.delete_many()
        await db.operator.delete_many()

    existing = await db.rental.count()
    if existing > 0:
        print(f"Database already has {existing} rentals — skipping seed. Use --reset to reseed.")
        await db.disconnect()
        return

    with open(CSV_PATH, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    print(f"Loaded {len(rows)} rows from {CSV_PATH.name}")

    # 1. Unique equipment
    equipment = {}
    for r in rows:
        eid = r["equipment_id"]
        if eid not in equipment:
            equipment[eid] = {
                "id": eid,
                "type": r["equipment_type"],
                "model": r["model"],
                "dailyRateInr": int(r["daily_rate_inr"]),
                "oemFuelRateLph": float(r["oem_fuel_rate_lph"]),
            }
    await db.equipment.create_many(data=list(equipment.values()))
    print(f"Inserted {len(equipment)} equipment")

    # 2. Unique sites
    sites = {}
    for r in rows:
        sid = r["site_id"]
        if sid and sid not in sites:
            sites[sid] = {
                "id": sid,
                "city": r["site_city"],
                "projectType": r["project_type"],
                "projectPhase": r["project_phase"],
                "latitude": float(r["site_latitude"]),
                "longitude": float(r["site_longitude"]),
            }
    await db.site.create_many(data=list(sites.values()))
    print(f"Inserted {len(sites)} sites")

    # 3. Unique operators
    operators = sorted({r["operator_id"] for r in rows if r["operator_id"]})
    await db.operator.create_many(
        data=[{"id": oid, "name": f"Operator {oid[2:]}"} for oid in operators]
    )
    print(f"Inserted {len(operators)} operators")

    # 4. Rentals (every CSV row = one rental)
    rental_data = []
    for r in rows:
        rental_data.append({
            "equipmentId": r["equipment_id"],
            "siteId": r["site_id"] or None,
            "operatorId": r["operator_id"] or None,
            "operatorAssigned": r["operator_assigned"] == "True",
            "checkoutDate": parse_date(r["checkout_date"]),
            "expectedReturnDate": parse_date(r["expected_return_date"]),
            "actualReturnDate": parse_date(r["actual_return_date"]),
            "rentalDays": int(r["rental_days"]),
            "status": r["status"],
            "checkoutMethod": r["checkout_method"],
            "engineHoursPerDay": float(r["engine_hours_per_day"]),
            "idleHoursPerDay": float(r["idle_hours_per_day"]),
            "utilizationPct": float(r["utilization_pct"]),
            "fuelConsumedPerDayLiters": float(r["fuel_consumed_per_day_liters"]),
            "fuelConsumedTotalLiters": float(r["fuel_consumed_total_liters"]),
            "fuelRateLphActual": float(r["fuel_rate_lph_actual"]),
            "fuelEfficiencyRatio": float(r["fuel_efficiency_ratio"]),
            "dailyRateInr": int(r["daily_rate_inr"]),
            "totalCostInr": int(r["total_cost_inr"]),
            "overdueDays": int(r["overdue_days"] or 0),
            "overduePenaltyInr": int(r["overdue_penalty_inr"] or 0),
            "co2EmissionKg": float(r["co2_emission_kg"]),
            "co2PerEngineHourKg": float(r["co2_per_engine_hour_kg"]),
            "gpsLatitude": float(r["gps_latitude"]),
            "gpsLongitude": float(r["gps_longitude"]),
            "gpsDeviationKm": parse_float(r["gps_deviation_km"]),
            "vibrationAvgMms": float(r["vibration_avg_mms"]),
        })
    await db.rental.create_many(data=rental_data)
    print(f"Inserted {len(rental_data)} rentals")

    # 5. Derive equipment current status from its most recent rental
    all_rentals = await db.rental.find_many(order={"checkoutDate": "desc"})
    latest = {}
    for r in all_rentals:
        latest.setdefault(r.equipmentId, r)

    status_counts = {"rented": 0, "overdue": 0, "available": 0}
    for eid, r in latest.items():
        if r.status == "overdue":
            new_status = "overdue"
        elif r.status == "rented" or r.actualReturnDate is None and r.status not in ("returned", "returned_late"):
            new_status = "rented"
        else:
            new_status = "available"
        status_counts[new_status] += 1
        await db.equipment.update(where={"id": eid}, data={"currentStatus": new_status})
    print(f"Equipment status derived: {status_counts}")

    # 6. Generate alerts
    alerts = []
    now = datetime.now(timezone.utc)
    for r in all_rentals:
        if r.status == "overdue":
            severity = "critical" if r.overdueDays > 14 else "high"
            alerts.append({
                "rentalId": r.id,
                "alertType": "overdue",
                "severity": severity,
                "message": (
                    f"{r.equipmentId} is {r.overdueDays} days overdue "
                    f"(₹{r.overduePenaltyInr:,} in penalties accumulated)"
                ),
                "triggerDate": r.expectedReturnDate,
                "isResolved": False,
            })
        elif r.status == "rented":
            alerts.append({
                "rentalId": r.id,
                "alertType": "return_reminder",
                "severity": "low",
                "message": f"{r.equipmentId} is due for return on {r.expectedReturnDate.date()} (T-3 reminder)",
                "triggerDate": r.expectedReturnDate - timedelta(days=3),
                "isResolved": False,
            })
            alerts.append({
                "rentalId": r.id,
                "alertType": "return_due",
                "severity": "medium",
                "message": f"{r.equipmentId} is due for return today at site {r.siteId or 'unknown'}",
                "triggerDate": r.expectedReturnDate,
                "isResolved": False,
            })
        elif r.status == "returned_late":
            alerts.append({
                "rentalId": r.id,
                "alertType": "overdue",
                "severity": "medium",
                "message": (
                    f"{r.equipmentId} was returned {r.overdueDays} days late "
                    f"(₹{r.overduePenaltyInr:,} penalty charged)"
                ),
                "triggerDate": r.expectedReturnDate,
                "isResolved": True,
                "resolvedDate": r.actualReturnDate or now,
            })
    await db.alert.create_many(data=alerts)
    print(f"Inserted {len(alerts)} alerts")

    await db.disconnect()
    print("Seed complete.")


if __name__ == "__main__":
    asyncio.run(seed(reset="--reset" in sys.argv))
