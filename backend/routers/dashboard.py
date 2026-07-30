"""Dashboard summary + fleet map endpoints."""

from fastapi import APIRouter

from db import prisma

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/summary")
async def dashboard_summary():
    rentals = await prisma.rental.find_many()
    total_equipment = await prisma.equipment.count()
    alerts_unresolved = await prisma.alert.count(where={"isResolved": False})

    active = [r for r in rentals if r.status == "rented"]
    overdue = [r for r in rentals if r.status == "overdue"]

    total_co2 = sum(r.co2EmissionKg for r in rentals)
    total_fuel = sum(r.fuelConsumedTotalLiters for r in rentals)
    penalty_total = sum(r.overduePenaltyInr for r in rentals)
    avg_util = sum(r.utilizationPct for r in rentals) / max(len(rentals), 1)

    return {
        "totalEquipment": total_equipment,
        "activeRentals": len(active),
        "overdueCount": len(overdue),
        "totalCO2Tonnes": round(total_co2 / 1000, 1),
        "totalFuelLiters": round(total_fuel, 1),
        "overduePenaltyTotal": penalty_total,
        "avgUtilization": round(avg_util, 1),
        "alertsUnresolved": alerts_unresolved,
        "totalRentals": len(rentals),
    }


@router.get("/map")
async def dashboard_map():
    """Latest rental per equipment with GPS + assigned-site coordinates."""
    rentals = await prisma.rental.find_many(
        order={"checkoutDate": "desc"},
        include={"equipment": True, "site": True},
    )

    latest = {}
    for r in rentals:
        latest.setdefault(r.equipmentId, r)

    markers = []
    for r in latest.values():
        markers.append({
            "equipmentId": r.equipmentId,
            "type": r.equipment.type if r.equipment else None,
            "model": r.equipment.model if r.equipment else None,
            "status": r.equipment.currentStatus if r.equipment else r.status,
            "rentalStatus": r.status,
            "gpsLat": r.gpsLatitude,
            "gpsLng": r.gpsLongitude,
            "siteLat": r.site.latitude if r.site else None,
            "siteLng": r.site.longitude if r.site else None,
            "deviationKm": r.gpsDeviationKm,
            "siteId": r.siteId,
            "siteCity": r.site.city if r.site else None,
            "operatorAssigned": r.operatorAssigned,
        })

    return markers
