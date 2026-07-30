"""CO2 calculation helpers."""

from config import CO2_FACTOR, CAR_TRIP_CO2_KG


def co2_from_fuel(fuel_liters: float) -> float:
    """kg CO2 emitted for a given diesel consumption."""
    return fuel_liters * CO2_FACTOR


def co2_per_engine_hour(total_co2_kg: float, engine_hours_per_day: float, rental_days: int) -> float:
    total_hours = engine_hours_per_day * max(rental_days, 1)
    return total_co2_kg / total_hours if total_hours > 0 else 0.0


def car_trip_equivalent(total_co2_kg: float) -> int:
    """Number of Mumbai-Delhi car trips with the same emissions."""
    return round(total_co2_kg / CAR_TRIP_CO2_KG)
