"""Business Advisor — turns fleet metrics into ranked, explainable actions.

Pure functions over `rental_to_dict`-shaped dicts, with no Prisma or FastAPI import,
so the whole engine is testable without a database (the router does all I/O).

Two properties the rest of the module is built to preserve:

1. Every number reaches the caller with the rentals and formula that produced it.
   Nothing is asserted in `reason` that is not also in `evidence.metrics`.
2. Nothing here reads the wall clock. The analysis window is anchored to the
   newest checkout in the data, so results are deterministic for a given input
   and the module still works on a dataset that is not "today".
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from statistics import mean, median, quantiles

from config import (
    CO2_FACTOR,
    DIESEL_PRICE_INR_PER_LITRE,
    EMERGENCY_HIRE_PREMIUM,
    FUEL_RATIO_FLAG,
    GPS_DEVIATION_FLAG_KM,
    HIGH_ENGINE_HOURS_PER_DAY,
    IDLE_EXCESS_RATIO,
    IDLE_FUEL_FRACTION,
    LOW_UTIL_RECALL_PCT,
    MAX_TRANSFER_KM,
    MIN_UTIL_GAP_PCT,
    MIN_WINDOW_RENTALS,
    OVERDUE_PENALTY_MULTIPLIER,
    OVERDUE_RISK_FLAG_PCT,
    SERVICE_COST_INR,
    TARGET_SAVINGS_INR,
    TRANSFER_COST_PER_KM_INR,
    TRANSFER_MOBILISATION_INR,
    TRUCK_CO2_KG_PER_KM,
)
from ml.demand_forecaster import DemandForecaster
from ml.overdue_predictor import OverduePredictor
from utils.economics import (
    avoided_hire_inr,
    excess_fuel_litres,
    excess_idle_litres,
    expected_penalty_inr,
    fuel_co2_kg,
    fuel_cost_inr,
    haulage_cost_inr,
    idle_co2_kg,
    idle_cost_inr,
    service_net_saving_inr,
    transport_co2_kg,
)
from utils.geo import haversine_km

# Windows tried in order until one holds MIN_WINDOW_RENTALS. None = all history.
WINDOW_LADDER = (90, 180, 365, None)

ACTIVE_STATUSES = ("rented", "overdue")

RECOMMENDATION_TYPES = (
    "rebalance_transfer",
    "add_capacity",
    "deploy_yard_stock",
    "recall_idle",
    "reduce_idle",
    "service_inefficient_unit",
    "prevent_overdue_penalty",
    "investigate_deviation",
)

# How much a family's timing matters, independent of its rupee value.
URGENCY = {
    "recall_idle": 1.0,
    "prevent_overdue_penalty": 0.95,
    "rebalance_transfer": 0.9,
    "deploy_yard_stock": 0.9,
    "investigate_deviation": 0.8,
    "add_capacity": 0.7,
    "service_inefficient_unit": 0.6,
    "reduce_idle": 0.5,
}

TYPE_LABELS = {
    "rebalance_transfer": "chronic idle",
    "recall_idle": "chronic idle",
    "investigate_deviation": "GPS deviation",
    "service_inefficient_unit": "fuel inefficiency",
    "prevent_overdue_penalty": "overdue risk",
    "reduce_idle": "excess idle",
    "add_capacity": "capacity shortfall",
    "deploy_yard_stock": "capacity shortfall",
}

ASSUMPTIONS = {
    "transferCostPerKmInr": TRANSFER_COST_PER_KM_INR,
    "transferMobilisationInr": TRANSFER_MOBILISATION_INR,
    "truckCo2KgPerKm": TRUCK_CO2_KG_PER_KM,
    "dieselPriceInrPerLitre": DIESEL_PRICE_INR_PER_LITRE,
    "serviceCostInr": SERVICE_COST_INR,
    "emergencyHirePremium": EMERGENCY_HIRE_PREMIUM,
    "idleFuelFraction": IDLE_FUEL_FRACTION,
    "co2KgPerLitre": CO2_FACTOR,
    "overduePenaltyMultiplier": OVERDUE_PENALTY_MULTIPLIER,
    "maxTransferKm": MAX_TRANSFER_KM,
    "minUtilGapPct": MIN_UTIL_GAP_PCT,
}


# ── helpers ──────────────────────────────────────────────


def _as_date(value) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _num(value, default=0.0) -> float:
    if value is None or value == "":
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _quartiles(values: list[float]) -> tuple[float, float, float]:
    """P25 / P50 / P75, degrading gracefully on tiny samples."""
    clean = [v for v in values if v is not None]
    if not clean:
        return (0.0, 0.0, 0.0)
    if len(clean) < 4:
        m = median(clean)
        return (min(clean), m, max(clean))
    q = quantiles(clean, n=4)
    return (q[0], q[1], q[2])


def _round1(value: float) -> float:
    return round(float(value), 1)


# ── context ──────────────────────────────────────────────


@dataclass
class SiteTypeStats:
    equipment_type: str
    count: int
    machine_ids: list
    median_rental_days: float
    avg_utilization: float
    avg_engine_hours: float
    median_daily_rate_inr: float


@dataclass
class SiteStats:
    id: str
    city: str
    project_type: str
    project_phase: str
    latitude: float
    longitude: float
    rental_count: int
    machine_count: int
    avg_utilization: float
    avg_engine_hours: float
    avg_idle_hours: float
    total_co2_kg: float
    by_type: dict
    rental_ids: list
    forecast: dict | None = None


@dataclass
class FleetContext:
    as_of: date
    window_days: int | None
    window_rental_count: int
    widened_steps: int
    rentals: list
    all_rentals: list
    fleet: dict
    unit_util_q: tuple
    site_util_q: tuple
    sites: dict
    active_rentals: list
    available_equipment: list
    equipment_by_id: dict
    type_medians: dict
    overdue_days_by_type: dict
    _distances: dict = field(default_factory=dict)

    @property
    def widened(self) -> bool:
        return self.widened_steps > 0

    def distance_km(self, site_a: str, site_b: str) -> float | None:
        """Memoised great-circle distance between two known sites."""
        if not site_a or not site_b or site_a == site_b:
            return None
        key = (site_a, site_b) if site_a < site_b else (site_b, site_a)
        if key in self._distances:
            return self._distances[key]
        a, b = self.sites.get(site_a), self.sites.get(site_b)
        if a is None or b is None:
            return None
        d = round(haversine_km(a.latitude, a.longitude, b.latitude, b.longitude), 1)
        self._distances[key] = d
        return d

    def window_label(self) -> str:
        return "all history" if self.window_days is None else f"{self.window_days}d"


def build_context(
    rentals: list[dict],
    equipment: list[dict],
    sites: list[dict],
    requested_days: int | None = 90,
) -> FleetContext | None:
    """Aggregate everything the generators need, once, so they all agree on the same fleet."""
    if not rentals:
        return None

    dated = [r for r in rentals if _as_date(r.get("checkout_date"))]
    if not dated:
        return None

    as_of = max(_as_date(r["checkout_date"]) for r in dated)

    # Widen the window until it holds enough rentals to say anything meaningful.
    ladder = _window_ladder(requested_days)
    window_days, in_window, widened_steps = ladder[0], [], 0
    for step, days in enumerate(ladder):
        in_window = _within(dated, as_of, days)
        window_days, widened_steps = days, step
        if len(in_window) >= MIN_WINDOW_RENTALS:
            break

    equipment_by_id = {e["id"]: e for e in equipment}
    site_by_id = {s["id"]: s for s in sites}

    fleet = _fleet_stats(in_window)
    unit_util_q = _quartiles([_num(r.get("utilization_pct")) for r in in_window])

    site_stats = _site_stats(in_window, site_by_id)
    _attach_forecasts(site_stats, dated)
    site_util_q = _quartiles([s.avg_utilization for s in site_stats.values()])

    predictor = OverduePredictor()
    predictor.fit(dated)
    active = []
    for r in dated:
        if r.get("status") not in ACTIVE_STATUSES:
            continue
        enriched = dict(r)
        enriched["_risk"] = predictor.predict_risk(r)
        active.append(enriched)

    return FleetContext(
        as_of=as_of,
        window_days=window_days,
        window_rental_count=len(in_window),
        widened_steps=widened_steps,
        rentals=in_window,
        all_rentals=dated,
        fleet=fleet,
        unit_util_q=unit_util_q,
        site_util_q=site_util_q,
        sites=site_stats,
        active_rentals=active,
        available_equipment=[
            e for e in equipment if (e.get("current_status") or "") == "available"
        ],
        equipment_by_id=equipment_by_id,
        type_medians=_type_medians(in_window),
        overdue_days_by_type=_overdue_days_by_type(dated),
    )


def _window_ladder(requested: int | None) -> list:
    if requested is None:
        return [None]
    steps = [requested] + [d for d in WINDOW_LADDER if d is not None and d > requested] + [None]
    seen, ordered = set(), []
    for s in steps:
        if s not in seen:
            seen.add(s)
            ordered.append(s)
    return ordered


def _within(rentals: list[dict], as_of: date, days: int | None) -> list[dict]:
    if days is None:
        return list(rentals)
    cutoff = as_of - timedelta(days=days)
    return [r for r in rentals if _as_date(r["checkout_date"]) >= cutoff]


def _fleet_stats(rentals: list[dict]) -> dict:
    if not rentals:
        return {
            "avg_utilization": 0.0, "avg_engine_hours": 0.0, "avg_idle_hours": 0.0,
            "avg_fuel_ratio": 0.0, "median_daily_rate_inr": 0.0,
        }
    return {
        "avg_utilization": _round1(mean(_num(r.get("utilization_pct")) for r in rentals)),
        "avg_engine_hours": round(mean(_num(r.get("engine_hours_per_day")) for r in rentals), 2),
        "avg_idle_hours": round(mean(_num(r.get("idle_hours_per_day")) for r in rentals), 2),
        "avg_fuel_ratio": round(mean(_num(r.get("fuel_efficiency_ratio")) for r in rentals), 2),
        "median_daily_rate_inr": median([_num(r.get("daily_rate_inr")) for r in rentals]),
    }


def _site_stats(rentals: list[dict], site_by_id: dict) -> dict:
    grouped = defaultdict(list)
    for r in rentals:
        if r.get("site_id"):
            grouped[r["site_id"]].append(r)

    stats = {}
    for site_id, rows in grouped.items():
        meta = site_by_id.get(site_id, {})
        by_type = {}
        type_rows = defaultdict(list)
        for r in rows:
            if r.get("equipment_type"):
                type_rows[r["equipment_type"]].append(r)
        for etype, trows in type_rows.items():
            by_type[etype] = SiteTypeStats(
                equipment_type=etype,
                count=len({r["equipment_id"] for r in trows}),
                machine_ids=sorted({r["equipment_id"] for r in trows}),
                median_rental_days=median([_num(r.get("rental_days"), 1) for r in trows]),
                avg_utilization=_round1(mean(_num(r.get("utilization_pct")) for r in trows)),
                avg_engine_hours=round(mean(_num(r.get("engine_hours_per_day")) for r in trows), 2),
                median_daily_rate_inr=median([_num(r.get("daily_rate_inr")) for r in trows]),
            )

        stats[site_id] = SiteStats(
            id=site_id,
            city=meta.get("city") or rows[0].get("site_city") or "",
            project_type=meta.get("project_type") or rows[0].get("project_type") or "",
            project_phase=meta.get("project_phase") or rows[0].get("project_phase") or "",
            latitude=_num(meta.get("latitude") or rows[0].get("site_latitude")),
            longitude=_num(meta.get("longitude") or rows[0].get("site_longitude")),
            rental_count=len(rows),
            machine_count=len({r["equipment_id"] for r in rows}),
            avg_utilization=_round1(mean(_num(r.get("utilization_pct")) for r in rows)),
            avg_engine_hours=round(mean(_num(r.get("engine_hours_per_day")) for r in rows), 2),
            avg_idle_hours=round(mean(_num(r.get("idle_hours_per_day")) for r in rows), 2),
            total_co2_kg=_round1(sum(_num(r.get("co2_emission_kg")) for r in rows)),
            by_type=by_type,
            rental_ids=[r["id"] for r in rows if r.get("id")],
        )
    return stats


def _attach_forecasts(site_stats: dict, all_rentals: list[dict]) -> None:
    """Fit each site's demand curve on its full history — a 90d slice is too short to fit."""
    forecaster = DemandForecaster()
    by_site = defaultdict(list)
    for r in all_rentals:
        if r.get("site_id"):
            by_site[r["site_id"]].append(r)

    for site_id, stats in site_stats.items():
        rows = by_site.get(site_id, [])
        try:
            fit = forecaster.fit_site(rows)
        except (ValueError, KeyError):
            fit = None
        if not fit:
            continue  # too little history — no fabricated trend
        predictions = forecaster.predict(fit, horizon_weeks=2)
        if not predictions:
            continue
        avg_weekly = fit.get("avg_weekly_demand") or 0.0
        next_week = predictions[0]["predicted_demand"]
        stats.forecast = {
            "avg_weekly_demand": avg_weekly,
            "next_week_demand": next_week,
            "delta_pct": _round1((next_week - avg_weekly) / avg_weekly * 100) if avg_weekly else 0.0,
            "r_squared": fit.get("r_squared") or 0.0,
            "model": fit.get("model", "seasonal"),
        }


def _type_medians(rentals: list[dict]) -> dict:
    by_type = defaultdict(list)
    for r in rentals:
        if r.get("equipment_type"):
            by_type[r["equipment_type"]].append(r)
    return {
        etype: {
            "median_daily_rate_inr": median([_num(r.get("daily_rate_inr")) for r in rows]),
            "median_rental_days": median([_num(r.get("rental_days"), 1) for r in rows]),
        }
        for etype, rows in by_type.items()
    }


def _overdue_days_by_type(rentals: list[dict]) -> dict:
    """How late this equipment type actually runs when it runs late."""
    by_type = defaultdict(list)
    for r in rentals:
        if r.get("status") == "returned_late":
            days = _num(r.get("overdue_days"))
            if days > 0 and r.get("equipment_type"):
                by_type[r["equipment_type"]].append(days)
    return {etype: median(vals) for etype, vals in by_type.items() if vals}


# ── recommendation construction ──────────────────────────


def _recommendation(
    *,
    rec_id: str,
    rec_type: str,
    verb: str,
    title: str,
    reason: str,
    breakdown: list[dict],
    metrics: list[dict],
    rental_ids: list[str],
    formula: str,
    sample_n: int,
    ctx: FleetContext,
    equipment_id: str | None = None,
    equipment_type: str | None = None,
    from_site_id: str | None = None,
    to_site_id: str | None = None,
    site_id: str | None = None,
    distance_km: float | None = None,
    utilization_delta_pct: float = 0.0,
    co2_reduction_kg: float = 0.0,
    idle_hours_recovered: float = 0.0,
    forecast_r2: float | None = None,
    confidence_cap: float | None = None,
    extra_impact: dict | None = None,
) -> dict:
    net = sum(int(item["amountInr"]) for item in breakdown)
    impact = {
        "netSavingsInr": net,
        "savingsBreakdown": breakdown,
        "utilizationDeltaPct": _round1(utilization_delta_pct),
        "co2ReductionKg": _round1(co2_reduction_kg),
        "idleHoursRecoveredPerDay": _round1(idle_hours_recovered),
    }
    if extra_impact:
        impact.update(extra_impact)

    return {
        "id": rec_id,
        "type": rec_type,
        "title": title,
        "reason": reason,
        "action": {
            "verb": verb,
            "equipmentId": equipment_id,
            "equipmentType": equipment_type,
            "fromSiteId": from_site_id,
            "toSiteId": to_site_id,
            "siteId": site_id or to_site_id or from_site_id,
            "distanceKm": distance_km,
        },
        "impact": impact,
        "evidence": {
            "window": {
                "asOf": ctx.as_of.isoformat(),
                "days": ctx.window_days,
                "rentalCount": ctx.window_rental_count,
                "widened": ctx.widened,
            },
            "metrics": metrics,
            "rentalIds": rental_ids,
            "formula": formula,
            "assumptions": ASSUMPTIONS,
        },
        "generatedBy": f"rule:{rec_type}@v1",
        "_meta": {
            "sample_n": sample_n,
            "forecast_r2": forecast_r2,
            "confidence_cap": confidence_cap,
        },
    }


def _metric(label: str, value, unit: str, source: str) -> dict:
    return {"label": label, "value": value, "unit": unit, "source": source}


# ── R1: rebalance_transfer ───────────────────────────────


def generate_rebalance_transfer(ctx: FleetContext) -> list[dict]:
    """Move an under-worked machine to a site that is running hot, if the haul pays for itself."""
    hot_sites = _hot_sites(ctx)
    if not hot_sites:
        return []

    donor_ceiling = ctx.unit_util_q[0]
    out = []

    for donor in ctx.active_rentals:
        donor_util = _num(donor.get("utilization_pct"))
        donor_site = donor.get("site_id")
        etype = donor.get("equipment_type")
        if not donor_site or not etype or donor_util > donor_ceiling:
            continue

        best = None
        for site in hot_sites:
            if site.id == donor_site or etype not in site.by_type:
                continue
            gap = site.avg_utilization - donor_util
            if gap < MIN_UTIL_GAP_PCT:
                continue
            distance = ctx.distance_km(donor_site, site.id)
            if distance is None or distance > MAX_TRANSFER_KM:
                continue

            type_stats = site.by_type[etype]
            hire_days = type_stats.median_rental_days
            avoided = avoided_hire_inr(_num(donor.get("daily_rate_inr")), hire_days)
            haulage = haulage_cost_inr(distance)
            net = avoided - haulage
            if net <= 0:
                continue
            if best is None or net > best["net"]:
                best = {
                    "site": site, "distance": distance, "avoided": avoided,
                    "haulage": haulage, "net": net, "hire_days": hire_days,
                    "type_stats": type_stats,
                }

        if best is None:
            continue

        site = best["site"]
        donor_city = donor.get("site_city") or ""
        co2 = idle_co2_kg(_num(donor.get("co2_emission_kg")), donor_util) - transport_co2_kg(
            best["distance"]
        )

        reason = (
            f"{site.id} {site.city} is running at {site.avg_utilization}% average utilization "
            f"across {site.rental_count} rentals — in the top quartile of all sites — while "
            f"{donor['equipment_id']} has averaged only {_round1(donor_util)}% at "
            f"{donor_site} {donor_city} over the last {ctx.window_label()}."
        )
        metrics = [
            _metric(f"{site.id} avg utilization (all types)", site.avg_utilization, "%",
                    f"/api/analytics/usage?siteId={site.id}"),
            _metric(f"{site.id} rentals in window", site.rental_count, "count",
                    f"/api/analytics/usage?siteId={site.id}"),
            _metric(f"{site.id} {etype} median rental", best["hire_days"], "days",
                    f"/api/analytics/usage?siteId={site.id}"),
            _metric(f"{donor['equipment_id']} utilization", _round1(donor_util), "%",
                    f"/api/equipment/{donor['equipment_id']}"),
            _metric("Site separation", best["distance"], "km",
                    f"haversine({donor_site}, {site.id})"),
        ]
        forecast_note, forecast_r2 = _forecast_corroboration(site)
        if forecast_note:
            reason += forecast_note
            metrics.append(
                _metric(f"{site.id} forecast Δ next week", site.forecast["delta_pct"], "%",
                        f"/api/forecast/{site.id}")
            )

        out.append(_recommendation(
            rec_id=f"rebalance:{donor['equipment_id']}:{donor_site}:{site.id}",
            rec_type="rebalance_transfer",
            verb="transfer",
            title=(
                f"Move {etype} {donor['equipment_id']} from {donor_site} {donor_city} "
                f"to {site.id} {site.city}"
            ),
            reason=reason,
            breakdown=[
                {"label": f"Avoided {best['hire_days']:g}-day {etype} hire at {site.id}",
                 "amountInr": best["avoided"]},
                {"label": f"Haulage {best['distance']:g} km + mobilisation",
                 "amountInr": -best["haulage"]},
            ],
            metrics=metrics,
            rental_ids=_dedupe([donor.get("id")] + site.rental_ids),
            formula=(
                "net = avoided_hire − haulage;  "
                "avoided_hire = daily_rate × median_rental_days_for_type_at_site;  "
                "haulage = distance_km × transferCostPerKmInr + transferMobilisationInr"
            ),
            sample_n=site.rental_count,
            ctx=ctx,
            equipment_id=donor["equipment_id"],
            equipment_type=etype,
            from_site_id=donor_site,
            to_site_id=site.id,
            distance_km=best["distance"],
            utilization_delta_pct=site.avg_utilization - donor_util,
            co2_reduction_kg=co2,
            idle_hours_recovered=_num(donor.get("idle_hours_per_day")),
            forecast_r2=forecast_r2,
        ))

    return out


def _hot_sites(ctx: FleetContext) -> list:
    threshold = ctx.site_util_q[2]
    return sorted(
        (s for s in ctx.sites.values() if s.avg_utilization >= threshold),
        key=lambda s: -s.avg_utilization,
    )


def _forecast_corroboration(site) -> tuple[str, float | None]:
    """Demand trend is supporting evidence only — never a gate, and never quoted when weak."""
    fc = site.forecast
    if not fc or fc["delta_pct"] < 10 or fc["r_squared"] < 0.3:
        return "", None
    return (
        f" Its demand curve (R² {fc['r_squared']}) also points to a "
        f"{fc['delta_pct']}% rise next week."
    ), fc["r_squared"]


def _dedupe(values: list) -> list:
    seen, out = set(), []
    for v in values:
        if v and v not in seen:
            seen.add(v)
            out.append(v)
    return out


# ── R3: deploy_yard_stock ────────────────────────────────


def generate_deploy_yard_stock(ctx: FleetContext, covered_sites: set) -> list[dict]:
    """Send an owned, idle machine to a busy site instead of hiring one in."""
    available_by_type = defaultdict(list)
    for e in ctx.available_equipment:
        available_by_type[e.get("type")].append(e)
    if not available_by_type:
        return []

    last_site = _last_known_site(ctx)
    out = []

    for site in _hot_sites(ctx):
        if site.id in covered_sites:
            continue
        for etype, type_stats in site.by_type.items():
            if type_stats.avg_engine_hours < ctx.fleet["avg_engine_hours"] * 1.15:
                continue
            candidates = available_by_type.get(etype) or []
            if not candidates:
                continue

            best = None
            for unit in candidates:
                origin = last_site.get(unit["id"])
                distance = ctx.distance_km(origin, site.id) if origin else None
                # A unit with no known last site is still deployable; only its haul is unknown,
                # so price it at the fleet-median hop rather than assuming it is free.
                effective = distance if distance is not None else _median_hop(ctx)
                if effective is None or effective > MAX_TRANSFER_KM:
                    continue
                rate = type_stats.median_daily_rate_inr or _num(unit.get("daily_rate_inr"))
                avoided = avoided_hire_inr(rate, type_stats.median_rental_days)
                haulage = haulage_cost_inr(effective)
                net = avoided - haulage
                if net <= 0:
                    continue
                if best is None or net > best["net"]:
                    best = {
                        "unit": unit, "distance": effective, "origin": origin,
                        "avoided": avoided, "haulage": haulage, "net": net, "rate": rate,
                    }

            if best is None:
                continue

            unit = best["unit"]
            out.append(_recommendation(
                rec_id=f"deploy:{unit['id']}:{site.id}",
                rec_type="deploy_yard_stock",
                verb="deploy",
                title=f"Deploy idle {etype} {unit['id']} to {site.id} {site.city}",
                reason=(
                    f"{site.id} {site.city} is in the top utilization quartile at "
                    f"{site.avg_utilization}%, and its {type_stats.count} {etype}(s) are averaging "
                    f"{type_stats.avg_engine_hours} engine hours/day against a fleet average of "
                    f"{ctx.fleet['avg_engine_hours']}. {unit['id']} is sitting available in the "
                    f"yard — deploying it avoids hiring a {etype} in."
                ),
                breakdown=[
                    {"label": f"Avoided {type_stats.median_rental_days:g}-day {etype} hire",
                     "amountInr": best["avoided"]},
                    {"label": f"Haulage {best['distance']:g} km + mobilisation",
                     "amountInr": -best["haulage"]},
                ],
                metrics=[
                    _metric(f"{site.id} avg utilization", site.avg_utilization, "%",
                            f"/api/analytics/usage?siteId={site.id}"),
                    _metric(f"{site.id} {etype} engine hours", type_stats.avg_engine_hours,
                            "h/day", f"/api/analytics/usage?siteId={site.id}"),
                    _metric("Fleet avg engine hours", ctx.fleet["avg_engine_hours"], "h/day",
                            "/api/analytics/usage"),
                    _metric(f"{unit['id']} status", "available", "", f"/api/equipment/{unit['id']}"),
                    _metric("Haul distance", best["distance"], "km",
                            f"haversine({best['origin'] or 'last known site'}, {site.id})"),
                ],
                rental_ids=_dedupe(site.rental_ids),
                formula=(
                    "net = avoided_hire − haulage;  "
                    "avoided_hire = median_daily_rate_for_type × median_rental_days_for_type_at_site"
                ),
                sample_n=site.rental_count,
                ctx=ctx,
                equipment_id=unit["id"],
                equipment_type=etype,
                from_site_id=best["origin"],
                to_site_id=site.id,
                distance_km=best["distance"],
                utilization_delta_pct=max(0.0, site.avg_utilization - ctx.fleet["avg_utilization"]),
                co2_reduction_kg=-transport_co2_kg(best["distance"]),
            ))

    return out


def _last_known_site(ctx: FleetContext) -> dict:
    """Each machine's most recent site — the origin a yard transfer would depart from."""
    latest = {}
    for r in sorted(ctx.all_rentals, key=lambda r: _as_date(r["checkout_date"]) or date.min):
        if r.get("site_id"):
            latest[r["equipment_id"]] = r["site_id"]
    return latest


def _median_hop(ctx: FleetContext) -> float | None:
    ids = sorted(ctx.sites)
    if len(ids) < 2:
        return None
    hops = [
        d for i, a in enumerate(ids) for b in ids[i + 1:]
        if (d := ctx.distance_km(a, b)) is not None
    ]
    return median(hops) if hops else None


# ── R2: add_capacity ─────────────────────────────────────


def generate_add_capacity(ctx: FleetContext, covered_sites: set) -> list[dict]:
    """Nothing in the fleet can cover this site — it needs another machine.

    A rising demand forecast is the primary trigger. But a site can be demonstrably overloaded
    on observed engine hours while having too little history to fit a curve, and leaving it with
    no advice at all would be the wrong answer — so sustained workload at a top-quartile site is
    a second, independent path in. The reason text only claims a trend when one was actually
    fitted, per the evidence rule in the recommendation contract.
    """
    hot_ids = {s.id for s in _hot_sites(ctx)}
    out = []

    for site in ctx.sites.values():
        if site.id in covered_sites:
            continue

        fc = site.forecast
        forecast_driven = bool(fc and fc["delta_pct"] >= 10 and fc["r_squared"] >= 0.3)
        if not forecast_driven and site.id not in hot_ids:
            continue

        for etype, type_stats in site.by_type.items():
            if type_stats.count < 2 or type_stats.avg_engine_hours < HIGH_ENGINE_HOURS_PER_DAY:
                continue

            rate = type_stats.median_daily_rate_inr
            days = type_stats.median_rental_days
            avoided = avoided_hire_inr(rate, days, premium=EMERGENCY_HIRE_PREMIUM)
            workload_reduction = _round1(100.0 / (type_stats.count + 1))

            metrics = [
                _metric(f"{site.id} {etype} count", type_stats.count, "machines",
                        f"/api/analytics/usage?siteId={site.id}"),
                _metric(f"{site.id} {etype} engine hours", type_stats.avg_engine_hours,
                        "h/day", f"/api/analytics/usage?siteId={site.id}"),
                _metric(f"{site.id} avg utilization", site.avg_utilization, "%",
                        f"/api/analytics/usage?siteId={site.id}"),
            ]
            if forecast_driven:
                trend = (
                    f"the demand curve (R² {fc['r_squared']}) predicts a "
                    f"{fc['delta_pct']}% rise next week"
                )
                metrics += [
                    _metric(f"{site.id} forecast Δ next week", fc["delta_pct"], "%",
                            f"/api/forecast/{site.id}"),
                    _metric(f"{site.id} forecast fit R²", fc["r_squared"], "",
                            f"/api/forecast/{site.id}"),
                ]
            else:
                trend = (
                    f"the site sits in the fleet's top utilization quartile at "
                    f"{site.avg_utilization}% (too little history here to fit a demand trend)"
                )

            out.append(_recommendation(
                rec_id=f"add:{site.id}:{etype}",
                rec_type="add_capacity",
                verb="add",
                title=f"Allocate one additional {etype} to {site.id} {site.city}",
                reason=(
                    f"{type_stats.count} {etype}s at {site.id} {site.city} are averaging "
                    f"{type_stats.avg_engine_hours} engine hours/day and {trend}. "
                    f"No underused {etype} elsewhere in the fleet is close enough to transfer in."
                ),
                breakdown=[
                    {"label": f"Avoided short-notice {etype} hire ({days:g} days at "
                              f"{EMERGENCY_HIRE_PREMIUM:g}× rate)",
                     "amountInr": avoided},
                ],
                metrics=metrics,
                rental_ids=_dedupe(site.rental_ids),
                formula=(
                    "avoided_hire = median_daily_rate_for_type × median_rental_days "
                    "× emergencyHirePremium"
                ),
                sample_n=site.rental_count,
                ctx=ctx,
                equipment_type=etype,
                site_id=site.id,
                to_site_id=site.id,
                utilization_delta_pct=0.0,
                extra_impact={"workloadReductionPct": workload_reduction},
                forecast_r2=fc["r_squared"] if forecast_driven else None,
            ))

    return out


# ── R4: recall_idle ──────────────────────────────────────


def generate_recall_idle(ctx: FleetContext, transferred: set) -> list[dict]:
    """No site wants it and it is not working — stop paying for it."""
    out = []
    for r in ctx.active_rentals:
        eid = r["equipment_id"]
        if eid in transferred:
            continue
        util = _num(r.get("utilization_pct"))
        engine = _num(r.get("engine_hours_per_day"))
        idle = _num(r.get("idle_hours_per_day"))
        if not (util <= LOW_UTIL_RECALL_PCT or (engine < 1.5 and idle > 8)):
            continue

        remaining = _remaining_days(r, ctx.as_of)
        if remaining <= 0:
            continue
        rate = _num(r.get("daily_rate_inr"))
        saving = idle_cost_inr(rate, remaining, util)
        if saving <= 0:
            continue

        site_label = f"{r.get('site_id')} {r.get('site_city') or ''}".strip() or "an unassigned site"
        out.append(_recommendation(
            rec_id=f"recall:{eid}",
            rec_type="recall_idle",
            verb="recall",
            title=f"Recall {r.get('equipment_type') or 'machine'} {eid} from {site_label}",
            reason=(
                f"{eid} is running {engine} engine hours/day against {idle} idle hours/day "
                f"({_round1(util)}% utilization) at {rate:,.0f}/day, with {remaining:g} rental "
                f"days still to run. No site in range has both the demand and the utilization "
                f"gap to justify transferring it instead."
            ),
            breakdown=[
                {"label": f"Idle rental avoided over {remaining:g} remaining days",
                 "amountInr": saving},
            ],
            metrics=[
                _metric(f"{eid} utilization", _round1(util), "%", f"/api/equipment/{eid}"),
                _metric(f"{eid} engine hours", engine, "h/day", f"/api/equipment/{eid}"),
                _metric(f"{eid} idle hours", idle, "h/day", f"/api/equipment/{eid}"),
                _metric("Remaining rental days", remaining, "days", f"/api/equipment/{eid}"),
                _metric("Daily rate", rate, "₹/day", f"/api/equipment/{eid}"),
            ],
            rental_ids=_dedupe([r.get("id")]),
            formula="saving = daily_rate × remaining_days × (1 − utilization/100)",
            sample_n=1,
            ctx=ctx,
            equipment_id=eid,
            equipment_type=r.get("equipment_type"),
            from_site_id=r.get("site_id"),
            site_id=r.get("site_id"),
            co2_reduction_kg=idle_co2_kg(_num(r.get("co2_emission_kg")), util),
            idle_hours_recovered=idle,
        ))
    return out


def _remaining_days(rental: dict, as_of: date) -> float:
    """Days of exposure still to run. An overdue machine is accruing now, so use its lateness."""
    expected = _as_date(rental.get("expected_return_date"))
    if expected is None:
        return _num(rental.get("rental_days"), 0)
    remaining = (expected - as_of).days
    if remaining > 0:
        return float(remaining)
    return float(max(_num(rental.get("overdue_days")), 1))


# ── R5: reduce_idle ──────────────────────────────────────


def generate_reduce_idle(ctx: FleetContext) -> list[dict]:
    """The machines are working; the shifts around them are not."""
    baseline = ctx.fleet["avg_idle_hours"]
    if baseline <= 0:
        return []

    # Fleet-relative, per §3.3: the worst-idling quarter of sites, and only those far enough
    # above the fleet mean to be a real scheduling gap. A flat multiplier would either fire on
    # every site or (as an arbitrary round number) on none.
    idle_p75 = _quartiles([s.avg_idle_hours for s in ctx.sites.values()])[2]
    floor = max(idle_p75, baseline * IDLE_EXCESS_RATIO)

    by_site = defaultdict(list)
    for r in ctx.rentals:
        if r.get("site_id"):
            by_site[r["site_id"]].append(r)

    out = []
    for site_id, rows in by_site.items():
        site = ctx.sites.get(site_id)
        if site is None:
            continue
        if site.avg_idle_hours < floor or site.avg_engine_hours < 5:
            continue

        litres = sum(
            excess_idle_litres(
                _num(r.get("idle_hours_per_day")), baseline,
                _num(r.get("fuel_rate_lph_actual")), _num(r.get("rental_days"), 0),
            )
            for r in rows
        )
        saving = fuel_cost_inr(litres)
        if saving <= 0:
            continue

        out.append(_recommendation(
            rec_id=f"idle:{site_id}",
            rec_type="reduce_idle",
            verb="schedule",
            title=f"Cut idle time at {site_id} {site.city}",
            reason=(
                f"{site_id} {site.city} averages {site.avg_idle_hours} idle hours/day against a "
                f"fleet average of {baseline}, while still logging {site.avg_engine_hours} engine "
                f"hours/day. The machines are busy — the gaps between shifts are not being closed. "
                f"An engine-off policy and shift re-sequencing recovers the excess."
            ),
            breakdown=[
                {"label": f"Diesel recovered ({litres:,.0f} L of excess idle burn)",
                 "amountInr": saving},
            ],
            metrics=[
                _metric(f"{site_id} avg idle hours", site.avg_idle_hours, "h/day",
                        f"/api/analytics/usage?siteId={site_id}"),
                _metric("Fleet avg idle hours", baseline, "h/day", "/api/analytics/usage"),
                _metric(f"{site_id} avg engine hours", site.avg_engine_hours, "h/day",
                        f"/api/analytics/usage?siteId={site_id}"),
                _metric("Excess idle fuel", round(litres, 1), "L",
                        f"/api/carbon/by-site (siteId={site_id})"),
            ],
            rental_ids=_dedupe(site.rental_ids),
            formula=(
                "litres = Σ max(0, idle_h/day − fleet_avg_idle) × rental_days × "
                "fuel_rate_lph × idleFuelFraction;  saving = litres × dieselPriceInrPerLitre"
            ),
            sample_n=site.rental_count,
            ctx=ctx,
            site_id=site_id,
            from_site_id=site_id,
            co2_reduction_kg=fuel_co2_kg(litres),
            idle_hours_recovered=site.avg_idle_hours - baseline,
        ))
    return out


# ── R6: service_inefficient_unit ─────────────────────────


def generate_service_inefficient_unit(ctx: FleetContext) -> list[dict]:
    """Burning materially more diesel than the OEM rating — worth a service visit."""
    worst = {}
    for r in ctx.rentals:
        ratio = _num(r.get("fuel_efficiency_ratio"))
        if ratio <= FUEL_RATIO_FLAG:
            continue
        eid = r["equipment_id"]
        if eid not in worst or ratio > _num(worst[eid].get("fuel_efficiency_ratio")):
            worst[eid] = r

    out = []
    for eid, r in worst.items():
        etype = r.get("equipment_type")
        # Servicing cannot recover diesel already burned, so the saving is the excess burn rate
        # projected over the machine's next typical rental — not its historical total.
        horizon_days = (ctx.type_medians.get(etype) or {}).get("median_rental_days") or _num(
            r.get("rental_days"), 0
        )
        litres = excess_fuel_litres(
            _num(r.get("fuel_rate_lph_actual")),
            _num(r.get("oem_fuel_rate_lph")),
            _num(r.get("engine_hours_per_day")),
            horizon_days,
        )
        net = service_net_saving_inr(litres)
        if net <= 0:
            continue

        ratio = _num(r.get("fuel_efficiency_ratio"))
        out.append(_recommendation(
            rec_id=f"service:{eid}",
            rec_type="service_inefficient_unit",
            verb="service",
            title=f"Service {etype or 'machine'} {eid} — fuel burn {ratio}× OEM",
            reason=(
                f"{eid} is consuming {r.get('fuel_rate_lph_actual')} L/h against an OEM rating of "
                f"{r.get('oem_fuel_rate_lph')} L/h — {ratio}× spec. Left uncorrected, that gap "
                f"burns {litres:,.0f} extra litres over a typical {horizon_days:g}-day "
                f"{etype or 'machine'} rental."
            ),
            breakdown=[
                {"label": f"Diesel saved over next {horizon_days:g}-day rental ({litres:,.0f} L)",
                 "amountInr": fuel_cost_inr(litres)},
                {"label": "Field service call", "amountInr": -SERVICE_COST_INR},
            ],
            metrics=[
                _metric(f"{eid} actual fuel rate", r.get("fuel_rate_lph_actual"), "L/h",
                        f"/api/analytics/fuel?equipmentId={eid}"),
                _metric(f"{eid} OEM fuel rate", r.get("oem_fuel_rate_lph"), "L/h",
                        f"/api/equipment/{eid}"),
                _metric(f"{eid} efficiency ratio", ratio, "× OEM",
                        f"/api/analytics/fuel?equipmentId={eid}"),
                _metric(f"Typical {etype or 'machine'} rental", horizon_days, "days",
                        "/api/analytics/usage"),
                _metric("Excess fuel over that horizon", round(litres, 1), "L",
                        f"/api/analytics/fuel?equipmentId={eid}"),
            ],
            rental_ids=_dedupe([r.get("id")]),
            formula=(
                "litres = (actual_lph − oem_lph) × engine_h/day × median_rental_days_for_type;  "
                "net = litres × dieselPriceInrPerLitre − serviceCostInr"
            ),
            sample_n=1,
            ctx=ctx,
            equipment_id=eid,
            equipment_type=r.get("equipment_type"),
            from_site_id=r.get("site_id"),
            site_id=r.get("site_id"),
            co2_reduction_kg=fuel_co2_kg(litres),
        ))
    return out


# ── R7: prevent_overdue_penalty ──────────────────────────


def generate_prevent_overdue_penalty(ctx: FleetContext) -> list[dict]:
    """The model says this one comes back late — a call now is cheaper than the penalty."""
    fallback_days = median(list(ctx.overdue_days_by_type.values())) if ctx.overdue_days_by_type else 0
    out = []

    for r in ctx.active_rentals:
        risk = r.get("_risk") or {}
        risk_pct = _num(risk.get("risk_pct"))
        if risk_pct < OVERDUE_RISK_FLAG_PCT:
            continue

        etype = r.get("equipment_type")
        expected_days = ctx.overdue_days_by_type.get(etype, fallback_days)
        if expected_days <= 0:
            continue

        rate = _num(r.get("daily_rate_inr"))
        exposure = expected_penalty_inr(risk_pct, expected_days, rate)
        if exposure <= 0:
            continue

        eid = r["equipment_id"]
        factors = risk.get("contributing_factors") or []
        factor_text = " ".join(f"{f}." for f in factors) or "Multiple risk factors are elevated."

        out.append(_recommendation(
            rec_id=f"overdue:{eid}:{r.get('id')}",
            rec_type="prevent_overdue_penalty",
            verb="escalate",
            title=f"Chase return of {etype or 'machine'} {eid} — {risk_pct}% overdue risk",
            reason=(
                f"{eid} is due back on {r.get('expected_return_date')} and scores {risk_pct}% "
                f"overdue risk. {factor_text} {etype or 'This type'}s that return late run "
                f"{expected_days:g} days over on average, which at {rate:,.0f}/day and a "
                f"{OVERDUE_PENALTY_MULTIPLIER:g}× penalty is what a call now avoids."
            ),
            breakdown=[
                {"label": f"Risk-weighted overdue penalty ({risk_pct}% × {expected_days:g} days)",
                 "amountInr": exposure},
            ],
            metrics=[
                _metric(f"{eid} overdue risk", risk_pct, "%", "/api/analytics/overdue-risk"),
                _metric("Risk level", risk.get("risk_level"), "", "/api/analytics/overdue-risk"),
                _metric(f"Median lateness for {etype or 'type'}", expected_days, "days",
                        "/api/analytics/overdue-risk"),
                _metric("Daily rate", rate, "₹/day", f"/api/equipment/{eid}"),
            ],
            rental_ids=_dedupe([r.get("id")]),
            formula=(
                "exposure = (risk_pct/100) × median_overdue_days_for_type × daily_rate "
                "× overduePenaltyMultiplier"
            ),
            sample_n=max(1, len(ctx.overdue_days_by_type)),
            ctx=ctx,
            equipment_id=eid,
            equipment_type=etype,
            from_site_id=r.get("site_id"),
            site_id=r.get("site_id"),
        ))
    return out


# ── R8: investigate_deviation ────────────────────────────


def generate_investigate_deviation(ctx: FleetContext) -> list[dict]:
    """Machine is a long way from where it is supposed to be — verify before it becomes a loss."""
    out = []
    for r in ctx.active_rentals:
        deviation = r.get("gps_deviation_km")
        if deviation in (None, ""):
            continue  # ghost machines have no assigned site to deviate from
        deviation = _num(deviation)
        if deviation <= GPS_DEVIATION_FLAG_KM:
            continue

        remaining = _remaining_days(r, ctx.as_of)
        rate = _num(r.get("daily_rate_inr"))
        exposure = round(rate * max(remaining, 0) * 0.5)
        if exposure <= 0:
            continue

        eid = r["equipment_id"]
        site_label = f"{r.get('site_id')} {r.get('site_city') or ''}".strip()
        out.append(_recommendation(
            rec_id=f"deviation:{eid}:{r.get('id')}",
            rec_type="investigate_deviation",
            verb="escalate",
            title=f"Verify location of {r.get('equipment_type') or 'machine'} {eid} — "
                  f"{deviation:g} km off site",
            reason=(
                f"{eid} is reporting {deviation:g} km from its assigned site {site_label}. "
                f"With {remaining:g} rental days still running at {rate:,.0f}/day, confirm "
                f"whether this is a redeployment that was never recorded or a machine that has "
                f"gone missing."
            ),
            breakdown=[
                {"label": f"Rental exposure at risk over {remaining:g} days (50% provision)",
                 "amountInr": exposure},
            ],
            metrics=[
                _metric(f"{eid} GPS deviation", deviation, "km", "/api/dashboard/map"),
                _metric("Assigned site", r.get("site_id"), "", "/api/dashboard/map"),
                _metric("Remaining rental days", remaining, "days", f"/api/equipment/{eid}"),
                _metric("Daily rate", rate, "₹/day", f"/api/equipment/{eid}"),
            ],
            rental_ids=_dedupe([r.get("id")]),
            formula="exposure = daily_rate × remaining_days × 0.5 (deliberately conservative)",
            sample_n=1,
            ctx=ctx,
            equipment_id=eid,
            equipment_type=r.get("equipment_type"),
            from_site_id=r.get("site_id"),
            site_id=r.get("site_id"),
            confidence_cap=0.4,
        ))
    return out


# ── scoring, ranking, deduplication ──────────────────────


def _confidence(meta: dict, ctx: FleetContext) -> float:
    sample_factor = min(1.0, meta.get("sample_n", 0) / 15.0)
    r2 = meta.get("forecast_r2")
    forecast_factor = r2 if r2 is not None else 0.5
    recency_factor = {0: 1.0, 1: 0.6}.get(ctx.widened_steps, 0.3)

    raw = 0.4 * sample_factor + 0.3 * forecast_factor + 0.3 * recency_factor
    confidence = min(0.95, max(0.2, raw))
    cap = meta.get("confidence_cap")
    if cap is not None:
        confidence = min(confidence, cap)
    return round(confidence, 2)


def _confidence_basis(meta: dict, ctx: FleetContext) -> str:
    parts = [f"{meta.get('sample_n', 0)} rental(s) behind the evidence"]
    if meta.get("sample_n", 0) < 5:
        parts[0] += " — thin sample"
    r2 = meta.get("forecast_r2")
    parts.append(
        f"demand fit R² {r2}" if r2 is not None else "forecast not used for this recommendation"
    )
    parts.append(
        "window not widened" if not ctx.widened
        else f"window widened {ctx.widened_steps}× to {ctx.window_label()}"
    )
    if meta.get("confidence_cap") is not None:
        parts.append(f"capped at {meta['confidence_cap']} — signal to verify, not a proven loss")
    return "; ".join(parts)


def score_and_rank(recommendations: list[dict], ctx: FleetContext) -> list[dict]:
    """Attach confidence/score/priority, then collapse competing advice about one asset."""
    scored = []
    for rec in recommendations:
        meta = rec.pop("_meta", {})
        confidence = _confidence(meta, ctx)
        impact_score = min(100.0, rec["impact"]["netSavingsInr"] / TARGET_SAVINGS_INR * 100.0)
        urgency = URGENCY.get(rec["type"], 0.5)
        score = round(0.55 * impact_score + 0.25 * urgency * 100 + 0.20 * confidence * 100, 1)

        rec["confidence"] = confidence
        rec["confidenceBasis"] = _confidence_basis(meta, ctx)
        rec["score"] = score
        rec["priority"] = "high" if score >= 70 else "medium" if score >= 45 else "low"
        rec["alsoFlagged"] = []
        scored.append(rec)

    scored.sort(key=lambda r: (-r["score"], -r["impact"]["netSavingsInr"], r["id"]))

    # Collapse advice that *competes* — several verbs aimed at one machine — while leaving
    # genuinely separate advice standing. Two equipment types short at the same site are two
    # different problems, so site-scoped items key on type as well as site rather than letting
    # the first one swallow the rest.
    kept, seen = [], {}
    for rec in scored:
        action = rec["action"]
        key = action.get("equipmentId") or (
            f"site:{action.get('siteId')}:{action.get('equipmentType') or rec['type']}"
        )
        if key in seen:
            label = TYPE_LABELS.get(rec["type"], rec["type"])
            winner = seen[key]
            if label not in winner["alsoFlagged"]:
                winner["alsoFlagged"].append(label)
            continue
        seen[key] = rec
        kept.append(rec)

    return kept


# ── orchestration ────────────────────────────────────────


def generate_recommendations(ctx: FleetContext) -> list[dict]:
    """Run every family, then rank. Order matters: R1/R3 claim sites before R2 offers to buy."""
    transfers = generate_rebalance_transfer(ctx)
    covered_sites = {r["action"]["toSiteId"] for r in transfers if r["action"].get("toSiteId")}
    transferred_units = {r["action"]["equipmentId"] for r in transfers}

    deployments = generate_deploy_yard_stock(ctx, covered_sites)
    covered_sites |= {r["action"]["toSiteId"] for r in deployments if r["action"].get("toSiteId")}

    recommendations = (
        transfers
        + deployments
        + generate_add_capacity(ctx, covered_sites)
        + generate_recall_idle(ctx, transferred_units)
        + generate_reduce_idle(ctx)
        + generate_service_inefficient_unit(ctx)
        + generate_prevent_overdue_penalty(ctx)
        + generate_investigate_deviation(ctx)
    )
    return score_and_rank(recommendations, ctx)


def advise(
    rentals: list[dict],
    equipment: list[dict],
    sites: list[dict],
    requested_days: int | None = 90,
) -> tuple[list[dict], FleetContext | None]:
    """Entry point: raw dicts in, ranked recommendations + the context that produced them out."""
    ctx = build_context(rentals, equipment, sites, requested_days)
    if ctx is None:
        return [], None
    return generate_recommendations(ctx), ctx


def summarise(recommendations: list[dict]) -> dict:
    by_priority = {"high": 0, "medium": 0, "low": 0}
    for rec in recommendations:
        by_priority[rec["priority"]] = by_priority.get(rec["priority"], 0) + 1
    return {
        "netSavingsInr": sum(r["impact"]["netSavingsInr"] for r in recommendations),
        "co2ReductionKg": _round1(sum(r["impact"]["co2ReductionKg"] for r in recommendations)),
        "recommendationCount": len(recommendations),
        "byPriority": by_priority,
    }
