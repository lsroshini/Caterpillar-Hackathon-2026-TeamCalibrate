from datetime import date, timedelta
import random
import sys
from pathlib import Path

import pandas as pd
from sqlmodel import Session, select

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import settings
from app.core.database import engine, init_db
from app.models.enums import (
    CheckoutMethod,
    DemandPattern,
    EquipmentCondition,
    EquipmentStatus,
    RentalStatus,
)
from app.models.equipment import Equipment
from app.models.operator import Operator
from app.models.rental import Rental
from app.models.sim_state import SimState
from app.models.site import Site
from app.models.usage_log import UsageLog

RANDOM = random.Random(42)


def _parse_date(value: str) -> date | None:
    if pd.isna(value) or not str(value).strip():
        return None
    return pd.to_datetime(value).date()


def _empty(value) -> bool:
    return pd.isna(value) or str(value).strip() == ""


def _map_rental_status(raw: str) -> RentalStatus:
    mapping = {
        "rented": RentalStatus.active,
        "overdue": RentalStatus.overdue,
        "returned": RentalStatus.returned,
        "returned_late": RentalStatus.returned,
    }
    return mapping.get(raw, RentalStatus.returned)


def _map_equipment_status(raw: str) -> EquipmentStatus:
    mapping = {
        "rented": EquipmentStatus.rented,
        "overdue": EquipmentStatus.overdue,
    }
    return mapping.get(raw, EquipmentStatus.available)


def _map_checkout_method(raw: str) -> CheckoutMethod | None:
    if _empty(raw):
        return None
    try:
        return CheckoutMethod(raw)
    except ValueError:
        return CheckoutMethod.Manual_Entry


def _infer_condition(row) -> EquipmentCondition:
    vibration = float(row.get("vibration_avg_mms") or 0)
    fuel_ratio = float(row.get("fuel_efficiency_ratio") or 1)
    if vibration >= 4.7 or fuel_ratio >= 1.12:
        return EquipmentCondition.damaged
    if vibration >= 4.3 or fuel_ratio >= 1.06:
        return EquipmentCondition.needs_service
    return EquipmentCondition.good


def _infer_demand_pattern(site_code: str, rentals_by_site: dict[str, list[date]]) -> DemandPattern:
    dates = sorted(rentals_by_site.get(site_code, []))
    if len(dates) < 6:
        return DemandPattern.stable
    mid = len(dates) // 2
    first_half = len([d for d in dates if d <= dates[mid]])
    second_half = len(dates) - first_half
    if second_half > first_half * 1.4:
        return DemandPattern.gradual_growth
    if second_half > first_half * 2:
        return DemandPattern.spiky
    return DemandPattern.stable


def seed() -> None:
    data_dir = BACKEND_ROOT / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    if engine.url.database and Path(engine.url.database).exists():
        Path(engine.url.database).unlink()

    init_db()
    df = pd.read_csv(settings.dataset_path)
    df = df.where(pd.notna(df), None)

    site_map: dict[str, int] = {}
    operator_map: dict[str, int] = {}
    equipment_map: dict[str, int] = {}

    rentals_by_site: dict[str, list[date]] = {}

    with Session(engine) as session:
        for _, row in df.iterrows():
            site_id_raw = row["site_id"]
            if not _empty(site_id_raw):
                code = str(site_id_raw)
                if code not in site_map:
                    site = Site(
                        code=code,
                        name=str(row["site_city"]),
                        lat=float(row["site_latitude"]),
                        lng=float(row["site_longitude"]),
                        project_type=str(row.get("project_type") or ""),
                        project_phase=str(row.get("project_phase") or ""),
                    )
                    session.add(site)
                    session.flush()
                    site_map[code] = site.id

            op_raw = row["operator_id"]
            if not _empty(op_raw):
                op_code = str(op_raw)
                if op_code not in operator_map:
                    operator = Operator(code=op_code, name=f"Operator {op_code}")
                    session.add(operator)
                    session.flush()
                    operator_map[op_code] = operator.id

            eq_code = str(row["equipment_id"])
            if eq_code not in equipment_map:
                equipment = Equipment(
                    code=eq_code,
                    type=str(row["equipment_type"]),
                    model=str(row.get("model") or ""),
                    fuel_burn_rate_lph=float(row.get("oem_fuel_rate_lph") or 10),
                    status=EquipmentStatus.available,
                )
                session.add(equipment)
                session.flush()
                equipment_map[eq_code] = equipment.id

        session.commit()

        latest_active: dict[str, tuple[Rental, EquipmentStatus]] = {}
        max_date = date.min

        for _, row in df.iterrows():
            eq_code = str(row["equipment_id"])
            equipment_id = equipment_map[eq_code]
            site_fk = site_map.get(str(row["site_id"])) if not _empty(row["site_id"]) else None
            operator_fk = operator_map.get(str(row["operator_id"])) if not _empty(row["operator_id"]) else None

            checkout = _parse_date(row["checkout_date"])
            expected = _parse_date(row["expected_return_date"])
            actual = _parse_date(row["actual_return_date"])
            rental_status = _map_rental_status(str(row["status"]))

            rental = Rental(
                equipment_id=equipment_id,
                site_id=site_fk,
                operator_id=operator_fk,
                check_out_date=checkout,
                expected_return_date=expected,
                actual_return_date=actual,
                rental_rate_per_day=float(row.get("daily_rate_inr") or 0),
                status=rental_status,
                checkout_method=_map_checkout_method(str(row.get("checkout_method") or "")),
                gps_deviation_km=float(row["gps_deviation_km"]) if not _empty(row.get("gps_deviation_km")) else None,
                overdue_days=int(row.get("overdue_days") or 0),
                overdue_penalty_inr=float(row.get("overdue_penalty_inr") or 0),
            )
            session.add(rental)
            session.flush()

            if site_fk and checkout:
                site_code = str(row["site_id"])
                rentals_by_site.setdefault(site_code, []).append(checkout)

            rental_days = int(row.get("rental_days") or 1)
            rental_days = max(rental_days, 1)
            end_date = actual or expected or checkout
            condition = _infer_condition(row)
            base_engine = float(row.get("engine_hours_per_day") or 0)
            base_idle = float(row.get("idle_hours_per_day") or 0)
            base_fuel = float(row.get("fuel_consumed_per_day_liters") or 0)

            for day_offset in range(rental_days):
                log_date = checkout + timedelta(days=day_offset)
                if end_date and log_date > end_date:
                    break
                noise = RANDOM.uniform(0.85, 1.15)
                session.add(
                    UsageLog(
                        equipment_id=equipment_id,
                        rental_id=rental.id,
                        log_date=log_date,
                        engine_hours=round(base_engine * noise, 2),
                        idle_hours=round(base_idle * noise, 2),
                        fuel_used_liters=round(base_fuel * noise, 2),
                        operator_id=operator_fk,
                        site_id=site_fk,
                        condition=condition if day_offset == rental_days - 1 else EquipmentCondition.good,
                    )
                )
                if log_date > max_date:
                    max_date = log_date

            if rental_status in (RentalStatus.active, RentalStatus.overdue):
                eq_status = _map_equipment_status(str(row["status"]))
                latest_active[eq_code] = (rental, eq_status)

        for site in session.exec(select(Site)).all():
            site.demand_pattern = _infer_demand_pattern(site.code, rentals_by_site)

        for eq_code, (rental, eq_status) in latest_active.items():
            equipment = session.get(Equipment, equipment_map[eq_code])
            equipment.status = eq_status
            equipment.current_site_id = rental.site_id
            equipment.current_rental_id = rental.id

        sim_start = max_date + timedelta(days=1) if max_date != date.min else date.today()
        session.add(SimState(id=1, sim_date=sim_start, speed=30, running=False))
        session.commit()

    print(f"Seeded database at {settings.database_url}")
    print(f"Equipment: {len(equipment_map)}, Sites: {len(site_map)}, Operators: {len(operator_map)}")


if __name__ == "__main__":
    seed()
