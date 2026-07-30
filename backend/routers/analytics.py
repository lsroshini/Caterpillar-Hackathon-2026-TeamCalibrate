"""Usage + fuel analytics endpoints."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Query

from db import prisma
from ml.overdue_predictor import OverduePredictor
from utils.serializers import rental_to_dict

router = APIRouter(prefix="/api/analytics", tags=["analytics"])

overdue_predictor = OverduePredictor()


def _period_to_days(period: str) -> int | None:
    """'30d' → 30, '12w' → 84, 'all' → None."""
    if not period or period == "all":
        return None
    try:
        if period.endswith("d"):
            return int(period[:-1])
        if period.endswith("w"):
            return int(period[:-1]) * 7
        return int(period)
    except ValueError:
        raise HTTPException(status_code=422, detail=f"Invalid period: {period}")


@router.get("/usage")
async def usage_analytics(
    siteId: str | None = Query(None),
    period: str = Query("all", description="e.g. 30d, 12w, all"),
    top_n: int = Query(5, ge=1, le=20),
):
    where: dict = {}
    if siteId:
        where["siteId"] = siteId

    days = _period_to_days(period)
    if days:
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        where["checkoutDate"] = {"gte": cutoff}

    rentals = await prisma.rental.find_many(
        where=where or None, include={"equipment": True, "site": True}
    )
    if not rentals:
        return {
            "rentalCount": 0, "avgEngineHrs": 0, "avgIdleHrs": 0,
            "avgUtilization": 0, "fuelConsumedTotal": 0,
            "topIdlers": [], "topPerformers": [],
        }

    n = len(rentals)
    avg_engine = sum(r.engineHoursPerDay for r in rentals) / n
    avg_idle = sum(r.idleHoursPerDay for r in rentals) / n
    avg_util = sum(r.utilizationPct for r in rentals) / n
    fuel_total = sum(r.fuelConsumedTotalLiters for r in rentals)

    def summary(r):
        return {
            "equipmentId": r.equipmentId,
            "type": r.equipment.type if r.equipment else None,
            "siteId": r.siteId,
            "siteCity": r.site.city if r.site else None,
            "utilizationPct": r.utilizationPct,
            "engineHoursPerDay": r.engineHoursPerDay,
            "idleHoursPerDay": r.idleHoursPerDay,
            "idleCostEstimateInr": round(
                r.dailyRateInr * r.rentalDays * (1 - r.utilizationPct / 100)
            ),
        }

    by_util = sorted(rentals, key=lambda r: r.utilizationPct)
    return {
        "rentalCount": n,
        "avgEngineHrs": round(avg_engine, 1),
        "avgIdleHrs": round(avg_idle, 1),
        "avgUtilization": round(avg_util, 1),
        "fuelConsumedTotal": round(fuel_total, 1),
        "topIdlers": [summary(r) for r in by_util[:top_n]],
        "topPerformers": [summary(r) for r in by_util[-top_n:][::-1]],
    }


@router.get("/fuel")
async def fuel_analytics(equipmentId: str | None = Query(None)):
    where = {"equipmentId": equipmentId} if equipmentId else None
    rentals = await prisma.rental.find_many(where=where, include={"equipment": True})

    if equipmentId and not rentals:
        raise HTTPException(status_code=404, detail=f"No rentals for equipment {equipmentId}")

    if equipmentId:
        n = len(rentals)
        avg_actual = sum(r.fuelRateLphActual for r in rentals) / n
        oem = rentals[0].equipment.oemFuelRateLph if rentals[0].equipment else 0
        avg_ratio = sum(r.fuelEfficiencyRatio for r in rentals) / n
        return {
            "equipmentId": equipmentId,
            "actualRate": round(avg_actual, 2),
            "oemRate": oem,
            "efficiencyRatio": round(avg_ratio, 2),
            "anomalyFlag": avg_ratio > 1.8,
            "rentals": [
                {
                    "rentalId": r.id,
                    "checkoutDate": r.checkoutDate.date().isoformat(),
                    "fuelRateLphActual": r.fuelRateLphActual,
                    "fuelEfficiencyRatio": r.fuelEfficiencyRatio,
                    "fuelConsumedTotalLiters": r.fuelConsumedTotalLiters,
                }
                for r in rentals
            ],
        }

    # Fleet-wide: aggregate per equipment, worst efficiency first
    per_equipment: dict = {}
    for r in rentals:
        d = per_equipment.setdefault(r.equipmentId, {
            "equipmentId": r.equipmentId,
            "type": r.equipment.type if r.equipment else None,
            "oemRate": r.equipment.oemFuelRateLph if r.equipment else 0,
            "rates": [], "ratios": [],
        })
        d["rates"].append(r.fuelRateLphActual)
        d["ratios"].append(r.fuelEfficiencyRatio)

    results = []
    for d in per_equipment.values():
        avg_ratio = sum(d["ratios"]) / len(d["ratios"])
        results.append({
            "equipmentId": d["equipmentId"],
            "type": d["type"],
            "actualRate": round(sum(d["rates"]) / len(d["rates"]), 2),
            "oemRate": d["oemRate"],
            "efficiencyRatio": round(avg_ratio, 2),
            "anomalyFlag": avg_ratio > 1.8,
        })

    return sorted(results, key=lambda x: -x["efficiencyRatio"])


@router.get("/overdue-risk")
async def overdue_risk():
    """Overdue probability scoring for every active rental (SciPy-fitted from history)."""
    all_rentals = await prisma.rental.find_many(include={"equipment": True})
    dicts = [rental_to_dict(r) for r in all_rentals]

    overdue_predictor.fit(dicts)

    results = []
    for r in dicts:
        if r["status"] != "rented":
            continue
        risk = overdue_predictor.predict_risk(r)
        results.append({
            "rentalId": r["id"],
            "equipmentId": r["equipment_id"],
            "equipmentType": r.get("equipment_type"),
            "siteId": r["site_id"],
            "operatorId": r["operator_id"],
            "expectedReturnDate": r["expected_return_date"],
            **risk,
        })

    return sorted(results, key=lambda x: -x["risk_pct"])
