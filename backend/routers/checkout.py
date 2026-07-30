"""Check-out / check-in flows."""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from config import CO2_FACTOR, OVERDUE_PENALTY_MULTIPLIER
from db import prisma
from utils.geo import haversine_km

router = APIRouter(prefix="/api", tags=["checkout"])


class CheckoutRequest(BaseModel):
    equipmentId: str
    siteId: str | None = None
    operatorId: str | None = None
    method: str = Field("Manual_Entry", description="RFID | QR_Scan | Manual_Entry")
    expectedReturnDate: str  # YYYY-MM-DD


class CheckinRequest(BaseModel):
    rentalId: str
    returnCondition: str | None = None
    actualFuelLevel: float | None = None
    engineHoursPerDay: float | None = None
    idleHoursPerDay: float | None = None
    fuelConsumedTotalLiters: float | None = None


def _parse_date(value: str) -> datetime:
    try:
        return datetime.strptime(value[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError:
        raise HTTPException(status_code=422, detail=f"Invalid date: {value}")


@router.post("/checkout")
async def checkout(body: CheckoutRequest):
    equipment = await prisma.equipment.find_unique(where={"id": body.equipmentId})
    if not equipment:
        raise HTTPException(status_code=404, detail=f"Equipment {body.equipmentId} not found")
    if equipment.currentStatus != "available":
        raise HTTPException(
            status_code=409,
            detail=f"Equipment {body.equipmentId} is not available (status: {equipment.currentStatus})",
        )

    site = None
    if body.siteId:
        site = await prisma.site.find_unique(where={"id": body.siteId})
        if not site:
            raise HTTPException(status_code=404, detail=f"Site {body.siteId} not found")

    if body.operatorId:
        operator = await prisma.operator.find_unique(where={"id": body.operatorId})
        if not operator:
            raise HTTPException(status_code=404, detail=f"Operator {body.operatorId} not found")

    now = datetime.now(timezone.utc)
    expected_return = _parse_date(body.expectedReturnDate)
    if expected_return <= now:
        raise HTTPException(status_code=422, detail="expectedReturnDate must be in the future")

    rental = await prisma.rental.create(data={
        "equipmentId": body.equipmentId,
        "siteId": body.siteId,
        "operatorId": body.operatorId,
        "operatorAssigned": body.operatorId is not None,
        "checkoutDate": now,
        "expectedReturnDate": expected_return,
        "rentalDays": max((expected_return - now).days, 1),
        "status": "rented",
        "checkoutMethod": body.method,
        "engineHoursPerDay": 0.0,
        "idleHoursPerDay": 0.0,
        "utilizationPct": 0.0,
        "fuelConsumedPerDayLiters": 0.0,
        "fuelConsumedTotalLiters": 0.0,
        "fuelRateLphActual": 0.0,
        "fuelEfficiencyRatio": 0.0,
        "dailyRateInr": equipment.dailyRateInr,
        "totalCostInr": equipment.dailyRateInr * max((expected_return - now).days, 1),
        "co2EmissionKg": 0.0,
        "co2PerEngineHourKg": 0.0,
        "gpsLatitude": site.latitude if site else 0.0,
        "gpsLongitude": site.longitude if site else 0.0,
        "gpsDeviationKm": 0.0 if site else None,
        "vibrationAvgMms": 0.0,
    })

    await prisma.equipment.update(
        where={"id": body.equipmentId}, data={"currentStatus": "rented"}
    )

    # T-3 reminder and T-0 due alerts, generated at checkout time
    await prisma.alert.create_many(data=[
        {
            "rentalId": rental.id,
            "alertType": "return_reminder",
            "severity": "low",
            "message": f"{body.equipmentId} is due for return on {expected_return.date()} (T-3 reminder)",
            "triggerDate": expected_return - timedelta(days=3),
        },
        {
            "rentalId": rental.id,
            "alertType": "return_due",
            "severity": "medium",
            "message": f"{body.equipmentId} is due for return today at site {body.siteId or 'unknown'}",
            "triggerDate": expected_return,
        },
    ])

    return {
        "rentalId": rental.id,
        "equipmentId": body.equipmentId,
        "siteId": body.siteId,
        "operatorId": body.operatorId,
        "status": "rented",
        "checkoutDate": now.date().isoformat(),
        "expectedReturnDate": expected_return.date().isoformat(),
        "dailyRateInr": equipment.dailyRateInr,
    }


@router.post("/checkin")
async def checkin(body: CheckinRequest):
    rental = await prisma.rental.find_unique(
        where={"id": body.rentalId}, include={"equipment": True, "site": True}
    )
    if not rental:
        raise HTTPException(status_code=404, detail=f"Rental {body.rentalId} not found")
    if rental.actualReturnDate is not None:
        raise HTTPException(status_code=409, detail="Rental is already closed")

    now = datetime.now(timezone.utc)
    checkout_date = rental.checkoutDate
    expected = rental.expectedReturnDate

    actual_days = max((now - checkout_date).days, 1)
    overdue_days = max((now.date() - expected.date()).days, 0)
    penalty = int(overdue_days * rental.dailyRateInr * OVERDUE_PENALTY_MULTIPLIER)
    base_cost = actual_days * rental.dailyRateInr
    status = "returned_late" if overdue_days > 0 else "returned"

    # Usage + carbon recomputation from check-in readings (if supplied)
    engine_hpd = body.engineHoursPerDay if body.engineHoursPerDay is not None else rental.engineHoursPerDay
    idle_hpd = body.idleHoursPerDay if body.idleHoursPerDay is not None else rental.idleHoursPerDay
    fuel_total = (
        body.fuelConsumedTotalLiters
        if body.fuelConsumedTotalLiters is not None
        else rental.fuelConsumedTotalLiters
    )
    fuel_per_day = fuel_total / actual_days if actual_days else 0.0
    fuel_rate = fuel_per_day / engine_hpd if engine_hpd else 0.0
    oem_rate = rental.equipment.oemFuelRateLph if rental.equipment else 0.0
    efficiency_ratio = round(fuel_rate / oem_rate, 2) if oem_rate else 0.0
    utilization = round(engine_hpd / (engine_hpd + idle_hpd) * 100, 1) if (engine_hpd + idle_hpd) else 0.0
    co2_total = round(fuel_total * CO2_FACTOR, 1)
    co2_per_hour = round(co2_total / (engine_hpd * actual_days), 2) if engine_hpd else 0.0

    updated = await prisma.rental.update(
        where={"id": body.rentalId},
        data={
            "actualReturnDate": now,
            "rentalDays": actual_days,
            "status": status,
            "overdueDays": overdue_days,
            "overduePenaltyInr": penalty,
            "totalCostInr": base_cost + penalty,
            "engineHoursPerDay": engine_hpd,
            "idleHoursPerDay": idle_hpd,
            "utilizationPct": utilization,
            "fuelConsumedTotalLiters": fuel_total,
            "fuelConsumedPerDayLiters": round(fuel_per_day, 1),
            "fuelRateLphActual": round(fuel_rate, 1),
            "fuelEfficiencyRatio": efficiency_ratio,
            "co2EmissionKg": co2_total,
            "co2PerEngineHourKg": co2_per_hour,
        },
    )

    await prisma.equipment.update(
        where={"id": rental.equipmentId}, data={"currentStatus": "available"}
    )

    # Resolve any open alerts on this rental
    await prisma.alert.update_many(
        where={"rentalId": body.rentalId, "isResolved": False},
        data={"isResolved": True, "resolvedDate": now},
    )

    return {
        "rentalId": updated.id,
        "equipmentId": rental.equipmentId,
        "status": status,
        "actualReturnDate": now.date().isoformat(),
        "rentalDays": actual_days,
        "overdueDays": overdue_days,
        "overduePenaltyInr": penalty,
        "totalCostInr": base_cost + penalty,
        "returnCondition": body.returnCondition,
    }
