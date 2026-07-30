"""Business Advisor endpoints — ranked, explainable actions derived from existing fleet data."""

from fastapi import APIRouter, HTTPException, Query

from ai.gemini_client import has_api_key, narrate_recommendation
from db import prisma
from ml.business_advisor import ASSUMPTIONS, RECOMMENDATION_TYPES, advise, summarise
from utils.serializers import equipment_to_dict, rental_to_dict, site_to_dict

router = APIRouter(prefix="/api/advisor", tags=["advisor"])

# Cap Gemini rewrites per request so ?explain=true stays fast and cheap
MAX_AI_NARRATIONS = 5


def _period_to_days(period: str) -> int | None:
    """'90d' → 90, '12w' → 84, 'all' → None. Mirrors /api/analytics/usage."""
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


async def _load_and_advise(period: str):
    rentals = await prisma.rental.find_many(include={"equipment": True, "site": True})
    equipment = await prisma.equipment.find_many()
    sites = await prisma.site.find_many()

    recommendations, ctx = advise(
        [rental_to_dict(r) for r in rentals],
        [equipment_to_dict(e) for e in equipment],
        [site_to_dict(s) for s in sites],
        _period_to_days(period),
    )
    return recommendations, ctx


def _envelope(recommendations: list, ctx, all_recommendations: list) -> dict:
    """Totals describe the returned slice; the window describes the data behind it."""
    return {
        "asOf": ctx.as_of.isoformat() if ctx else None,
        "window": {
            "days": ctx.window_days if ctx else None,
            "rentalCount": ctx.window_rental_count if ctx else 0,
            "widened": ctx.widened if ctx else False,
        },
        "totals": summarise(recommendations),
        "totalsBeforeFilters": summarise(all_recommendations),
        "assumptions": ASSUMPTIONS,
        "recommendations": recommendations,
    }


@router.get("/recommendations")
async def list_recommendations(
    siteId: str | None = Query(None, description="Only actions touching this site"),
    type: str | None = Query(None, description=" | ".join(RECOMMENDATION_TYPES)),
    period: str = Query("90d", description="e.g. 30d, 12w, all"),
    minImpactInr: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=50),
    explain: bool = Query(False, description="Rewrite the top reasons with Gemini"),
):
    if type and type not in RECOMMENDATION_TYPES:
        raise HTTPException(
            status_code=422,
            detail=f"Unknown recommendation type '{type}'. Expected one of: "
                   f"{', '.join(RECOMMENDATION_TYPES)}",
        )

    recommendations, ctx = await _load_and_advise(period)
    if ctx is None:
        raise HTTPException(status_code=404, detail="No rentals available to analyse")

    filtered = recommendations
    if siteId:
        filtered = [
            r for r in filtered
            if siteId in (r["action"].get("siteId"), r["action"].get("fromSiteId"),
                          r["action"].get("toSiteId"))
        ]
    if type:
        filtered = [r for r in filtered if r["type"] == type]
    if minImpactInr:
        filtered = [r for r in filtered if r["impact"]["netSavingsInr"] >= minImpactInr]

    filtered = filtered[:limit]

    if explain and has_api_key():
        for rec in filtered[:MAX_AI_NARRATIONS]:
            rec["reason"] = await narrate_recommendation(rec)

    return _envelope(filtered, ctx, recommendations)


@router.get("/summary")
async def advisor_summary(period: str = Query("90d")):
    """Headline opportunity + the top three actions, for the dashboard strip."""
    recommendations, ctx = await _load_and_advise(period)
    if ctx is None:
        raise HTTPException(status_code=404, detail="No rentals available to analyse")

    by_type: dict = {}
    for rec in recommendations:
        by_type[rec["type"]] = by_type.get(rec["type"], 0) + 1

    return {
        "asOf": ctx.as_of.isoformat(),
        "window": {
            "days": ctx.window_days,
            "rentalCount": ctx.window_rental_count,
            "widened": ctx.widened,
        },
        "totals": summarise(recommendations),
        "byType": by_type,
        "assumptions": ASSUMPTIONS,
        "top": recommendations[:3],
    }


@router.get("/recommendations/{recommendation_id:path}")
async def recommendation_detail(recommendation_id: str, period: str = Query("90d")):
    recommendations, ctx = await _load_and_advise(period)
    if ctx is None:
        raise HTTPException(status_code=404, detail="No rentals available to analyse")

    for rec in recommendations:
        if rec["id"] == recommendation_id:
            return rec

    raise HTTPException(
        status_code=404,
        detail=(
            f"Recommendation '{recommendation_id}' is no longer current. Recommendation ids are "
            "derived from live fleet state, so one disappears once the situation behind it "
            "changes — for example when the machine is returned or transferred."
        ),
    )
