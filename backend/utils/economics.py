"""Business-impact formulas for the Advisor.

Pure functions over plain numbers — no database, no framework. Every ₹ and kg the
Advisor reports comes from one of these, so they are the single place where the
money model can be reviewed or corrected.

Where a formula is shared with an existing endpoint (idle cost, idle CO₂) the
definition is kept identical so the Advisor's figures reconcile with the
Analytics and Carbon pages rather than quietly disagreeing with them.
"""

from config import (
    CO2_FACTOR,
    DIESEL_PRICE_INR_PER_LITRE,
    IDLE_FUEL_FRACTION,
    OVERDUE_PENALTY_MULTIPLIER,
    SERVICE_COST_INR,
    TRANSFER_COST_PER_KM_INR,
    TRANSFER_MOBILISATION_INR,
    TRUCK_CO2_KG_PER_KM,
)


def idle_fraction(utilization_pct: float) -> float:
    """Share of a rental that is being paid for but not worked, clamped to [0, 1]."""
    return min(1.0, max(0.0, 1.0 - (utilization_pct or 0.0) / 100.0))


def idle_cost_inr(daily_rate_inr: float, days: float, utilization_pct: float) -> int:
    """Rental spend attributable to idle time — same definition as /api/analytics/usage."""
    return round((daily_rate_inr or 0) * max(days or 0, 0) * idle_fraction(utilization_pct))


def idle_co2_kg(co2_emission_kg: float, utilization_pct: float) -> float:
    """Emissions attributable to idle time — same definition as /api/carbon/wastage."""
    return round((co2_emission_kg or 0.0) * idle_fraction(utilization_pct), 1)


def avoided_hire_inr(daily_rate_inr: float, days: float, premium: float = 1.0) -> int:
    """Cost of a hire that no longer has to happen. `premium` > 1 for short-notice hires."""
    return round((daily_rate_inr or 0) * max(days or 0, 0) * premium)


def haulage_cost_inr(distance_km: float) -> int:
    """Cost of moving one machine between sites: distance-proportional haul + fixed mobilisation."""
    return round(max(distance_km or 0.0, 0.0) * TRANSFER_COST_PER_KM_INR + TRANSFER_MOBILISATION_INR)


def transport_co2_kg(distance_km: float) -> float:
    """Emissions incurred by the transfer itself — deducted from any CO₂ saving it claims."""
    return round(max(distance_km or 0.0, 0.0) * TRUCK_CO2_KG_PER_KM, 1)


def excess_fuel_litres(
    actual_lph: float, oem_lph: float, engine_hours_per_day: float, days: float
) -> float:
    """Litres burned above the machine's OEM rating over the rental."""
    over_rate = max((actual_lph or 0.0) - (oem_lph or 0.0), 0.0)
    return round(over_rate * max(engine_hours_per_day or 0.0, 0.0) * max(days or 0, 0), 1)


def fuel_cost_inr(litres: float) -> int:
    return round(max(litres or 0.0, 0.0) * DIESEL_PRICE_INR_PER_LITRE)


def fuel_co2_kg(litres: float) -> float:
    return round(max(litres or 0.0, 0.0) * CO2_FACTOR, 1)


def service_net_saving_inr(excess_litres: float) -> int:
    """Fuel recovered by servicing the machine, less what the service costs."""
    return fuel_cost_inr(excess_litres) - SERVICE_COST_INR


def excess_idle_litres(
    idle_hours_per_day: float, baseline_idle_hours: float, fuel_rate_lph: float, days: float
) -> float:
    """Fuel burned idling above the fleet's normal idle level.

    An idling engine draws a fraction of its rated hourly consumption, not the full rate —
    hence IDLE_FUEL_FRACTION rather than fuel_rate_lph outright.
    """
    excess_hours = max((idle_hours_per_day or 0.0) - (baseline_idle_hours or 0.0), 0.0)
    return round(
        excess_hours * max(days or 0, 0) * max(fuel_rate_lph or 0.0, 0.0) * IDLE_FUEL_FRACTION, 1
    )


def expected_penalty_inr(
    risk_pct: float, expected_overdue_days: float, daily_rate_inr: float
) -> int:
    """Probability-weighted overdue penalty an on-time return would avoid."""
    probability = min(1.0, max(0.0, (risk_pct or 0.0) / 100.0))
    return round(
        probability
        * max(expected_overdue_days or 0.0, 0.0)
        * (daily_rate_inr or 0)
        * OVERDUE_PENALTY_MULTIPLIER
    )
