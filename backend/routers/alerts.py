"""Alert center endpoints: list, AI digest, resolve."""

from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Query

from ai.gemini_client import generate_alert_digest
from db import prisma
from utils.serializers import alert_to_dict

router = APIRouter(prefix="/api/alerts", tags=["alerts"])


@router.get("")
async def list_alerts(
    severity: str | None = Query(None, description="low|medium|high|critical"),
    alertType: str | None = Query(None, description="return_reminder|return_due|overdue|anomaly"),
    resolved: bool | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    where: dict = {}
    if severity:
        where["severity"] = severity
    if alertType:
        where["alertType"] = alertType
    if resolved is not None:
        where["isResolved"] = resolved

    total = await prisma.alert.count(where=where or None)
    alerts = await prisma.alert.find_many(
        where=where or None,
        order={"triggerDate": "desc"},
        skip=(page - 1) * page_size,
        take=page_size,
        include={"rental": True},
    )

    return {
        "items": [alert_to_dict(a) for a in alerts],
        "total": total,
        "page": page,
        "pageSize": page_size,
        "totalPages": (total + page_size - 1) // page_size,
    }


@router.get("/digest")
async def alert_digest():
    """AI-generated morning briefing grouping today's unresolved alerts by root cause."""
    alerts = await prisma.alert.find_many(
        where={"isResolved": False},
        order={"severity": "desc"},
        take=50,
        include={"rental": True},
    )
    digest = await generate_alert_digest([alert_to_dict(a) for a in alerts])
    return {"digest": digest, "alertCount": len(alerts)}


@router.post("/{alert_id}/resolve")
async def resolve_alert(alert_id: str):
    alert = await prisma.alert.find_unique(where={"id": alert_id})
    if not alert:
        raise HTTPException(status_code=404, detail=f"Alert {alert_id} not found")
    if alert.isResolved:
        raise HTTPException(status_code=409, detail="Alert is already resolved")

    updated = await prisma.alert.update(
        where={"id": alert_id},
        data={"isResolved": True, "resolvedDate": datetime.now(timezone.utc)},
    )
    return alert_to_dict(updated)
