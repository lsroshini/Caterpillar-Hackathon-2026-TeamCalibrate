"""Demand forecasting endpoints (SciPy curve fitting + cross-site transfer)."""

from fastapi import APIRouter, HTTPException, Query

from db import prisma
from ml.demand_forecaster import DemandForecaster
from utils.serializers import rental_to_dict

router = APIRouter(prefix="/api/forecast", tags=["forecast"])

forecaster = DemandForecaster()


@router.get("/{site_id}")
async def demand_forecast(
    site_id: str,
    equipmentType: str | None = Query(None),
    horizon: int = Query(56, ge=7, le=180, description="Forecast horizon in days"),
):
    site = await prisma.site.find_unique(where={"id": site_id})
    if not site:
        raise HTTPException(status_code=404, detail=f"Site {site_id} not found")

    all_rentals = await prisma.rental.find_many(
        include={"equipment": True, "site": True}
    )
    all_dicts = [rental_to_dict(r) for r in all_rentals]
    site_dicts = [r for r in all_dicts if r.get("site_id") == site_id]

    if not site_dicts:
        raise HTTPException(status_code=404, detail=f"No rental history for site {site_id}")

    horizon_weeks = max(1, round(horizon / 7))
    fit = forecaster.fit_site(site_dicts, equipment_type=equipmentType)
    predictions = forecaster.predict(fit, horizon_weeks=horizon_weeks)
    similar = forecaster.find_similar_sites(site_id, all_dicts)

    # Weekly historical pattern for charting
    weekly = forecaster._weekly_vector(site_dicts)

    return {
        "siteId": site_id,
        "city": site.city,
        "projectType": site.projectType,
        "equipmentType": equipmentType,
        "fit": fit,
        "predictions": predictions,
        "similarSites": similar,
        "seasonalPattern": [
            {"week_offset": -len(weekly) + i + 1, "actual_demand": c}
            for i, c in enumerate(weekly)
        ],
        "insufficientData": fit is None,
    }
