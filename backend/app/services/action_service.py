from datetime import date

from sqlmodel import Session, select

from app.models.enums import EquipmentCondition, EquipmentStatus, RentalStatus
from app.models.equipment import Equipment
from app.models.rental import Rental
from app.models.site import Site
from app.models.usage_log import UsageLog
from app.schemas.dashboard import DashboardActionOut


def build_dashboard_actions(session: Session, reference_date: date | None = None) -> list[DashboardActionOut]:
    ref = reference_date or date.today()
    actions: list[DashboardActionOut] = []
    priority = 1

    overdue_rentals = session.exec(
        select(Rental, Equipment, Site)
        .join(Equipment, Rental.equipment_id == Equipment.id)
        .outerjoin(Site, Rental.site_id == Site.id)
        .where(Rental.status == RentalStatus.overdue)
    ).all()
    for rental, equipment, site in overdue_rentals:
        days_overdue = (ref - rental.expected_return_date).days
        site_label = site.code if site else "unassigned"
        actions.append(
            DashboardActionOut(
                priority=priority,
                action_type="overdue_return",
                title=f"Collect overdue {equipment.code}",
                description=(
                    f"{equipment.type} is {days_overdue} day(s) overdue at {site_label}. "
                    f"Estimated penalty: ₹{rental.overdue_penalty_inr:,.0f}."
                ),
                equipment_code=equipment.code,
                site_code=site.code if site else None,
                severity="critical",
            )
        )
        priority += 1

    approaching_rentals = session.exec(
        select(Rental, Equipment, Site)
        .join(Equipment, Rental.equipment_id == Equipment.id)
        .outerjoin(Site, Rental.site_id == Site.id)
        .where(
            Rental.status == RentalStatus.active,
            Rental.expected_return_date >= ref,
            Rental.expected_return_date <= date.fromordinal(ref.toordinal() + 3),
        )
    ).all()
    for rental, equipment, site in approaching_rentals:
        days_left = (rental.expected_return_date - ref).days
        actions.append(
            DashboardActionOut(
                priority=priority,
                action_type="return_approaching",
                title=f"Return due soon: {equipment.code}",
                description=(
                    f"{equipment.type} at {site.code if site else 'unassigned'} "
                    f"is due in {days_left} day(s)."
                ),
                equipment_code=equipment.code,
                site_code=site.code if site else None,
                severity="warning",
            )
        )
        priority += 1

    unassigned = session.exec(
        select(Rental, Equipment)
        .join(Equipment, Rental.equipment_id == Equipment.id)
        .where(
            Rental.status.in_([RentalStatus.active, RentalStatus.overdue]),
            Rental.site_id.is_(None),
        )
    ).all()
    seen: set[str] = set()
    for rental, equipment in unassigned:
        actions.append(
            DashboardActionOut(
                priority=priority,
                action_type="unassigned_equipment",
                title=f"Assign {equipment.code} to a site",
                description=f"{equipment.type} is on rent but has no site assignment.",
                equipment_code=equipment.code,
                severity="warning",
            )
        )
        priority += 1

    maintenance_equipment = session.exec(
        select(Equipment)
        .where(Equipment.status == EquipmentStatus.maintenance)
    ).all()
    for equipment in maintenance_equipment:
        actions.append(
            DashboardActionOut(
                priority=priority,
                action_type="maintenance",
                title=f"Schedule service for {equipment.code}",
                description=f"{equipment.type} flagged for maintenance before next deployment.",
                equipment_code=equipment.code,
                severity="info",
            )
        )
        priority += 1

    damaged_active = session.exec(
        select(Equipment)
        .where(
            Equipment.current_rental_id.is_not(None),
            Equipment.status.in_([EquipmentStatus.rented, EquipmentStatus.overdue]),
        )
    ).all()
    for equipment in damaged_active:
        condition = session.exec(
            select(UsageLog.condition)
            .where(UsageLog.equipment_id == equipment.id)
            .order_by(UsageLog.log_date.desc())
            .limit(1)
        ).first()
        if condition != EquipmentCondition.damaged:
            continue
        if equipment.code in seen:
            continue
        seen.add(equipment.code)
        actions.append(
            DashboardActionOut(
                priority=priority,
                action_type="damaged_active",
                title=f"Recall damaged {equipment.code}",
                description="Equipment marked damaged but still on active rental.",
                equipment_code=equipment.code,
                severity="critical",
            )
        )
        priority += 1

    if not actions:
        actions.append(
            DashboardActionOut(
                priority=1,
                action_type="all_clear",
                title="Fleet looks healthy",
                description="No urgent actions right now. Review forecast and utilization reports.",
                severity="info",
            )
        )

    return sorted(actions, key=lambda a: (0 if a.severity == "critical" else 1 if a.severity == "warning" else 2, a.priority))
