"""Convert Prisma models to snake_case dicts consumed by the ML engine and API responses."""

from typing import Any, Optional


def rental_to_dict(r: Any) -> dict:
    """Flatten a Rental (optionally with equipment/site/operator relations) to snake_case."""
    d = {
        "id": r.id,
        "equipment_id": r.equipmentId,
        "site_id": r.siteId,
        "operator_id": r.operatorId,
        "operator_assigned": r.operatorAssigned,
        "checkout_date": r.checkoutDate.date().isoformat() if r.checkoutDate else None,
        "expected_return_date": r.expectedReturnDate.date().isoformat() if r.expectedReturnDate else None,
        "actual_return_date": r.actualReturnDate.date().isoformat() if r.actualReturnDate else None,
        "rental_days": r.rentalDays,
        "status": r.status,
        "checkout_method": r.checkoutMethod,
        "engine_hours_per_day": r.engineHoursPerDay,
        "idle_hours_per_day": r.idleHoursPerDay,
        "utilization_pct": r.utilizationPct,
        "fuel_consumed_per_day_liters": r.fuelConsumedPerDayLiters,
        "fuel_consumed_total_liters": r.fuelConsumedTotalLiters,
        "fuel_rate_lph_actual": r.fuelRateLphActual,
        "fuel_efficiency_ratio": r.fuelEfficiencyRatio,
        "daily_rate_inr": r.dailyRateInr,
        "total_cost_inr": r.totalCostInr,
        "overdue_days": r.overdueDays,
        "overdue_penalty_inr": r.overduePenaltyInr,
        "co2_emission_kg": r.co2EmissionKg,
        "co2_per_engine_hour_kg": r.co2PerEngineHourKg,
        "gps_latitude": r.gpsLatitude,
        "gps_longitude": r.gpsLongitude,
        "gps_deviation_km": r.gpsDeviationKm,
        "vibration_avg_mms": r.vibrationAvgMms,
    }

    equipment = getattr(r, "equipment", None)
    if equipment is not None:
        d["equipment_type"] = equipment.type
        d["model"] = equipment.model
        d["oem_fuel_rate_lph"] = equipment.oemFuelRateLph

    site = getattr(r, "site", None)
    if site is not None:
        d["site_city"] = site.city
        d["project_type"] = site.projectType
        d["project_phase"] = site.projectPhase
        d["site_latitude"] = site.latitude
        d["site_longitude"] = site.longitude

    return d


def equipment_to_dict(e: Any) -> dict:
    return {
        "id": e.id,
        "type": e.type,
        "model": e.model,
        "daily_rate_inr": e.dailyRateInr,
        "oem_fuel_rate_lph": e.oemFuelRateLph,
        "current_status": e.currentStatus,
    }


def site_to_dict(s: Any) -> dict:
    return {
        "id": s.id,
        "city": s.city,
        "project_type": s.projectType,
        "project_phase": s.projectPhase,
        "latitude": s.latitude,
        "longitude": s.longitude,
    }


def alert_to_dict(a: Any, rental: Optional[Any] = None) -> dict:
    d = {
        "id": a.id,
        "rental_id": a.rentalId,
        "alert_type": a.alertType,
        "severity": a.severity,
        "message": a.message,
        "trigger_date": a.triggerDate.date().isoformat() if a.triggerDate else None,
        "is_resolved": a.isResolved,
        "resolved_date": a.resolvedDate.date().isoformat() if a.resolvedDate else None,
    }
    rental = rental or getattr(a, "rental", None)
    if rental is not None:
        d["equipment_id"] = rental.equipmentId
        d["site_id"] = rental.siteId
        if rental.overduePenaltyInr:
            d["overdue_penalty_inr"] = rental.overduePenaltyInr
            d["overdue_days"] = rental.overdueDays
    return d


def anomaly_to_dict(a: Any) -> dict:
    d = {
        "id": a.id,
        "equipment_id": a.equipmentId,
        "anomaly_type": a.anomalyType,
        "severity": a.severity,
        "description": a.description,
        "detected_at": a.detectedAt.isoformat() if a.detectedAt else None,
        "is_acknowledged": a.isAcknowledged,
        "features_json": a.featuresJson,
    }
    equipment = getattr(a, "equipment", None)
    if equipment is not None:
        d["equipment_type"] = equipment.type
        d["model"] = equipment.model
    return d
