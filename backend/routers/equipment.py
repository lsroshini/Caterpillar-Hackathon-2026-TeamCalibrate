"""Equipment list + detail endpoints."""

from fastapi import APIRouter, HTTPException, Query

from db import prisma
from utils.serializers import anomaly_to_dict, rental_to_dict

router = APIRouter(prefix="/api/equipment", tags=["equipment"])

PAGE_SIZE = 20


@router.get("")
async def list_equipment(
    status: str | None = Query(None, description="available|rented|overdue"),
    type: str | None = Query(None, description="Equipment type filter"),
    search: str | None = Query(None, description="Match against id or model"),
    page: int = Query(1, ge=1),
    page_size: int = Query(PAGE_SIZE, ge=1, le=100),
):
    where: dict = {}
    if status:
        where["currentStatus"] = status
    if type:
        where["type"] = type
    if search:
        where["OR"] = [
            {"id": {"contains": search, "mode": "insensitive"}},
            {"model": {"contains": search, "mode": "insensitive"}},
        ]

    total = await prisma.equipment.count(where=where or None)
    items = await prisma.equipment.find_many(
        where=where or None,
        order={"id": "asc"},
        skip=(page - 1) * page_size,
        take=page_size,
    )

    return {
        "items": [
            {
                "id": e.id,
                "type": e.type,
                "model": e.model,
                "dailyRateInr": e.dailyRateInr,
                "oemFuelRateLph": e.oemFuelRateLph,
                "currentStatus": e.currentStatus,
            }
            for e in items
        ],
        "total": total,
        "page": page,
        "pageSize": page_size,
        "totalPages": (total + page_size - 1) // page_size,
    }


@router.get("/{equipment_id}")
async def equipment_detail(equipment_id: str):
    equipment = await prisma.equipment.find_unique(where={"id": equipment_id})
    if not equipment:
        raise HTTPException(status_code=404, detail=f"Equipment {equipment_id} not found")

    rentals = await prisma.rental.find_many(
        where={"equipmentId": equipment_id},
        order={"checkoutDate": "desc"},
        include={"site": True, "operator": True},
    )
    anomalies = await prisma.anomaly.find_many(
        where={"equipmentId": equipment_id},
        order={"severity": "desc"},
    )

    total_revenue = sum(r.totalCostInr for r in rentals)
    total_co2 = sum(r.co2EmissionKg for r in rentals)
    avg_util = sum(r.utilizationPct for r in rentals) / max(len(rentals), 1)

    return {
        "id": equipment.id,
        "type": equipment.type,
        "model": equipment.model,
        "dailyRateInr": equipment.dailyRateInr,
        "oemFuelRateLph": equipment.oemFuelRateLph,
        "currentStatus": equipment.currentStatus,
        "stats": {
            "rentalCount": len(rentals),
            "totalRevenueInr": total_revenue,
            "totalCo2Kg": round(total_co2, 1),
            "avgUtilizationPct": round(avg_util, 1),
        },
        "rentalHistory": [rental_to_dict(r) for r in rentals],
        "anomalies": [anomaly_to_dict(a) for a in anomalies],
    }
