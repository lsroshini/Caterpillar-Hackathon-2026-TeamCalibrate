"""Carbon footprint tracker endpoints."""

from fastapi import APIRouter

from config import CAR_TRIP_CO2_KG
from db import prisma

router = APIRouter(prefix="/api/carbon", tags=["carbon"])


@router.get("/summary")
async def carbon_summary():
    rentals = await prisma.rental.find_many(include={"equipment": True})

    total_co2 = sum(r.co2EmissionKg for r in rentals)
    total_fuel = sum(r.fuelConsumedTotalLiters for r in rentals)
    total_engine_hours = sum(r.engineHoursPerDay * r.rentalDays for r in rentals)
    avg_intensity = total_co2 / max(total_engine_hours, 1)

    idle_rentals = [r for r in rentals if r.utilizationPct < 30]
    idle_co2 = sum(r.co2EmissionKg for r in idle_rentals)

    avg_util = sum(r.utilizationPct for r in rentals) / max(len(rentals), 1)
    avg_ratio = sum(r.fuelEfficiencyRatio for r in rentals) / max(len(rentals), 1)
    overdue_pct = sum(
        1 for r in rentals if r.status in ("returned_late", "overdue")
    ) / max(len(rentals), 1)
    green_score = round(
        (avg_util / 100 * 40)
        + (max(0, 2 - avg_ratio) / 2 * 35)
        + ((1 - overdue_pct) * 25),
        1,
    )

    co2_by_type: dict = {}
    for r in rentals:
        t = r.equipment.type if r.equipment else "Unknown"
        co2_by_type[t] = round(co2_by_type.get(t, 0) + r.co2EmissionKg, 1)

    return {
        "total_co2_kg": round(total_co2, 1),
        "total_co2_tonnes": round(total_co2 / 1000, 1),
        "total_fuel_liters": round(total_fuel, 1),
        "avg_co2_per_rental_kg": round(total_co2 / max(len(rentals), 1), 1),
        "avg_co2_per_engine_hour_kg": round(avg_intensity, 2),
        "idle_waste_co2_kg": round(idle_co2, 1),
        "idle_waste_pct": round(idle_co2 / max(total_co2, 1) * 100, 1),
        "green_fleet_score": green_score,
        "car_trip_equivalent": round(total_co2 / CAR_TRIP_CO2_KG),
        "co2_by_type": co2_by_type,
    }


@router.get("/by-site")
async def carbon_by_site():
    rentals = await prisma.rental.find_many(
        where={"siteId": {"not": None}},
        include={"site": True},
    )

    site_data: dict = {}
    for r in rentals:
        sid = r.siteId
        if sid not in site_data:
            site_data[sid] = {
                "site_id": sid,
                "city": r.site.city if r.site else None,
                "project_type": r.site.projectType if r.site else None,
                "total_co2_kg": 0.0,
                "total_fuel_liters": 0.0,
                "rental_count": 0,
                "_utilizations": [],
            }
        site_data[sid]["total_co2_kg"] += r.co2EmissionKg
        site_data[sid]["total_fuel_liters"] += r.fuelConsumedTotalLiters
        site_data[sid]["rental_count"] += 1
        site_data[sid]["_utilizations"].append(r.utilizationPct)

    for s in site_data.values():
        utils = s.pop("_utilizations")
        s["avg_utilization"] = round(sum(utils) / max(len(utils), 1), 1)
        s["co2_per_rental"] = round(s["total_co2_kg"] / max(s["rental_count"], 1), 1)
        s["total_co2_kg"] = round(s["total_co2_kg"], 1)
        s["total_fuel_liters"] = round(s["total_fuel_liters"], 1)

    return sorted(site_data.values(), key=lambda x: -x["total_co2_kg"])


@router.get("/wastage")
async def carbon_wastage():
    """Emissions wasted by idle machines — the 'what could we save' view."""
    rentals = await prisma.rental.find_many()

    idle_emissions = 0.0
    idle_cost = 0
    idle_machines = set()
    for r in rentals:
        idle_fraction = 1 - (r.utilizationPct / 100)
        if r.utilizationPct < 50:
            idle_emissions += r.co2EmissionKg * idle_fraction
            idle_cost += round(r.dailyRateInr * r.rentalDays * idle_fraction)
            idle_machines.add(r.equipmentId)

    return {
        "idleEmissionsKg": round(idle_emissions, 1),
        "idleMachineCount": len(idle_machines),
        "idleCostEstimateInr": idle_cost,
        "equivalentCarTrips": round(idle_emissions / CAR_TRIP_CO2_KG),
        "potentialSavingsKg": round(idle_emissions, 1),
    }
