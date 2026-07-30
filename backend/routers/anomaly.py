"""Anomaly detection endpoints: run detection, list, acknowledge."""

import json

from fastapi import APIRouter, HTTPException, Query

from ai.claude_client import has_api_key, narrate_anomaly
from db import prisma
from ml.anomaly_detector import AnomalyDetector
from utils.serializers import anomaly_to_dict, rental_to_dict

router = APIRouter(prefix="/api/anomalies", tags=["anomalies"])

detector = AnomalyDetector()

# Cap Claude narration calls per detection run to keep latency/cost bounded
MAX_AI_NARRATIONS = 10


@router.get("")
async def list_anomalies(
    type: str | None = Query(None, description="chronic_idle|rough_usage|ghost_machine|fuel_theft|gps_mismatch|never_returned|multivariate_outlier"),
    acknowledged: bool | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    where: dict = {}
    if type:
        where["anomalyType"] = type
    if acknowledged is not None:
        where["isAcknowledged"] = acknowledged

    total = await prisma.anomaly.count(where=where or None)
    anomalies = await prisma.anomaly.find_many(
        where=where or None,
        order={"severity": "desc"},
        skip=(page - 1) * page_size,
        take=page_size,
        include={"equipment": True},
    )

    return {
        "items": [anomaly_to_dict(a) for a in anomalies],
        "total": total,
        "page": page,
        "pageSize": page_size,
        "totalPages": (total + page_size - 1) // page_size,
    }


@router.post("/detect")
async def run_detection():
    """Run SciPy detection across all rentals and store fresh results."""
    rentals = await prisma.rental.find_many(include={"equipment": True, "site": True})
    if not rentals:
        raise HTTPException(status_code=404, detail="No rentals to analyze")

    dicts = [rental_to_dict(r) for r in rentals]
    detector.fit(dicts)
    results = detector.detect(dicts)

    # Replace previous unacknowledged detections with the fresh run
    await prisma.anomaly.delete_many(where={"isAcknowledged": False})

    narrated = 0
    stored = []
    for a in results:
        description = a["reason"]
        if has_api_key() and narrated < MAX_AI_NARRATIONS:
            description = await narrate_anomaly(a)
            narrated += 1

        record = await prisma.anomaly.create(data={
            "equipmentId": a["equipment_id"],
            "anomalyType": a["anomaly_type"],
            "severity": a["severity"],
            "description": description,
            "featuresJson": json.dumps(a["features"]),
        })
        stored.append(anomaly_to_dict(record))

    return {
        "detected": len(stored),
        "aiNarrated": narrated,
        "anomalies": stored,
    }


@router.post("/{anomaly_id}/acknowledge")
async def acknowledge_anomaly(anomaly_id: str):
    anomaly = await prisma.anomaly.find_unique(where={"id": anomaly_id})
    if not anomaly:
        raise HTTPException(status_code=404, detail=f"Anomaly {anomaly_id} not found")

    updated = await prisma.anomaly.update(
        where={"id": anomaly_id}, data={"isAcknowledged": True}
    )
    return anomaly_to_dict(updated)
