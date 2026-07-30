"""Natural language search: Gemini parses the query into a structured filter → Prisma query."""

from datetime import datetime, timezone

from fastapi import APIRouter
from pydantic import BaseModel

from ai.gemini_client import parse_nl_query
from db import prisma
from utils.serializers import rental_to_dict

router = APIRouter(prefix="/api/search", tags=["search"])


class SearchRequest(BaseModel):
    query: str
    limit: int = 50


def _parse_date(value: str):
    return datetime.strptime(value[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)


def _filters_to_where(f: dict) -> dict:
    """Map the parsed filter object onto a Prisma where clause."""
    where: dict = {}

    equipment_is: dict = {}
    if f.get("equipment_type"):
        equipment_is["type"] = {"equals": f["equipment_type"], "mode": "insensitive"}
    if f.get("anomaly_type"):
        equipment_is["anomalies"] = {
            "some": {"anomalyType": {"equals": f["anomaly_type"], "mode": "insensitive"}}
        }
    elif f.get("has_anomaly") is not None:
        equipment_is["anomalies"] = {"some": {}} if f["has_anomaly"] else {"none": {}}
    if equipment_is:
        where["equipment"] = {"is": equipment_is}

    if f.get("site_city"):
        where["site"] = {"is": {"city": {"equals": f["site_city"], "mode": "insensitive"}}}
    if f.get("status"):
        where["status"] = f["status"]
    if f.get("operator_assigned") is not None:
        where["operatorAssigned"] = bool(f["operator_assigned"])

    range_map = {
        "min_engine_hours": ("engineHoursPerDay", "gte"),
        "max_engine_hours": ("engineHoursPerDay", "lte"),
        "min_idle_hours": ("idleHoursPerDay", "gte"),
        "max_idle_hours": ("idleHoursPerDay", "lte"),
        "min_utilization_pct": ("utilizationPct", "gte"),
        "max_utilization_pct": ("utilizationPct", "lte"),
        "min_fuel_efficiency_ratio": ("fuelEfficiencyRatio", "gte"),
        "max_fuel_efficiency_ratio": ("fuelEfficiencyRatio", "lte"),
        "min_overdue_days": ("overdueDays", "gte"),
        "min_co2_emission_kg": ("co2EmissionKg", "gte"),
        "max_co2_emission_kg": ("co2EmissionKg", "lte"),
        "min_gps_deviation_km": ("gpsDeviationKm", "gte"),
    }
    for key, (field, op) in range_map.items():
        if f.get(key) is not None:
            where.setdefault(field, {})[op] = float(f[key])

    if f.get("date_from"):
        where.setdefault("checkoutDate", {})["gte"] = _parse_date(f["date_from"])
    if f.get("date_to"):
        where.setdefault("checkoutDate", {})["lte"] = _parse_date(f["date_to"])

    return where


@router.post("")
async def natural_language_search(body: SearchRequest):
    filters = await parse_nl_query(body.query)
    where = _filters_to_where(filters or {})

    rentals = await prisma.rental.find_many(
        where=where or None,
        order={"checkoutDate": "desc"},
        take=body.limit,
        include={"equipment": True, "site": True, "operator": True},
    )

    return {
        "query": body.query,
        "parsedFilters": filters,
        "resultCount": len(rentals),
        "results": [rental_to_dict(r) for r in rentals],
    }
