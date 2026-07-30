from datetime import date

from fastapi import APIRouter, Depends
from sqlmodel import Session, func, select

from app.core.database import get_session
from app.models.alert import Alert
from app.models.enums import EquipmentCondition, EquipmentStatus, RentalStatus
from app.models.equipment import Equipment
from app.models.rental import Rental
from app.models.sim_state import SimState
from app.models.site import Site
from app.models.usage_log import UsageLog
from app.schemas.dashboard import DashboardActionOut, DashboardSummaryOut
from app.services.action_service import build_dashboard_actions

router = APIRouter(tags=["reports"])


def _reference_date(session: Session) -> date:
    sim = session.get(SimState, 1)
    return sim.sim_date if sim else date.today()


@router.get("/dashboard/summary", response_model=DashboardSummaryOut)
def dashboard_summary(session: Session = Depends(get_session)) -> DashboardSummaryOut:
    ref = _reference_date(session)
    total = session.exec(select(func.count(Equipment.id))).one()
    rented = session.exec(
        select(func.count(Equipment.id)).where(Equipment.status == EquipmentStatus.rented)
    ).one()
    available = session.exec(
        select(func.count(Equipment.id)).where(Equipment.status == EquipmentStatus.available)
    ).one()
    overdue = session.exec(
        select(func.count(Equipment.id)).where(Equipment.status == EquipmentStatus.overdue)
    ).one()
    maintenance = session.exec(
        select(func.count(Equipment.id)).where(Equipment.status == EquipmentStatus.maintenance)
    ).one()

    needs_maintenance = 0
    seen_eq: set[int] = set()
    latest_conditions = session.exec(
        select(UsageLog.equipment_id, UsageLog.condition)
        .order_by(UsageLog.equipment_id, UsageLog.log_date.desc())
    ).all()
    for eq_id, condition in latest_conditions:
        if eq_id in seen_eq:
            continue
        seen_eq.add(eq_id)
        if condition in (EquipmentCondition.needs_service, EquipmentCondition.damaged):
            needs_maintenance += 1

    open_alerts = session.exec(
        select(func.count(Alert.id)).where(Alert.acknowledged.is_(False))
    ).one()

    avg_util = session.exec(
        select(
            func.avg(
                UsageLog.engine_hours
                / func.nullif(UsageLog.engine_hours + UsageLog.idle_hours, 0)
                * 100
            )
        )
    ).one()
    fleet_utilization_pct = round(float(avg_util or 0), 1)

    active_rentals = session.exec(
        select(func.count(Rental.id)).where(
            Rental.status.in_([RentalStatus.active, RentalStatus.overdue])
        )
    ).one()

    site_rows = session.exec(
        select(Site.code, func.count(Rental.id))
        .join(Rental, Rental.site_id == Site.id)
        .where(Rental.status.in_([RentalStatus.active, RentalStatus.overdue]))
        .group_by(Site.code)
    ).all()
    active_rentals_by_site = {code: count for code, count in site_rows}

    return DashboardSummaryOut(
        total_equipment=total,
        rented=rented,
        available=available,
        overdue=overdue,
        maintenance=maintenance,
        needs_maintenance=needs_maintenance,
        open_alerts=open_alerts,
        fleet_utilization_pct=fleet_utilization_pct,
        active_rentals=active_rentals,
        active_rentals_by_site=active_rentals_by_site,
    )


@router.get("/dashboard/actions", response_model=list[DashboardActionOut])
def dashboard_actions(session: Session = Depends(get_session)) -> list[DashboardActionOut]:
    return build_dashboard_actions(session, _reference_date(session))
