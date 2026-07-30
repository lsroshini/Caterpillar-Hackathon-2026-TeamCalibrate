"""Reference-data endpoints for frontend dropdowns and activity feeds."""

from fastapi import APIRouter, Query

from db import prisma
from utils.serializers import rental_to_dict

router = APIRouter(prefix="/api", tags=["meta"])


@router.get("/sites")
async def list_sites():
    sites = await prisma.site.find_many(order={"id": "asc"})
    return [
        {
            "id": s.id,
            "city": s.city,
            "projectType": s.projectType,
            "projectPhase": s.projectPhase,
            "latitude": s.latitude,
            "longitude": s.longitude,
        }
        for s in sites
    ]


@router.get("/operators")
async def list_operators():
    operators = await prisma.operator.find_many(order={"id": "asc"})
    return [
        {"id": o.id, "name": o.name, "isActive": o.isActive} for o in operators
    ]


@router.get("/rentals/recent")
async def recent_rentals(limit: int = Query(10, ge=1, le=50)):
    rentals = await prisma.rental.find_many(
        order={"checkoutDate": "desc"},
        take=limit,
        include={"equipment": True, "site": True},
    )
    return [rental_to_dict(r) for r in rentals]


@router.get("/rentals/active")
async def active_rentals():
    rentals = await prisma.rental.find_many(
        where={"status": "rented"},
        order={"expectedReturnDate": "asc"},
        include={"equipment": True, "site": True},
    )
    return [rental_to_dict(r) for r in rentals]
