from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlmodel import Session, func, select

from app.core.database import get_session
from app.models.alert import Alert
from app.models.enums import EquipmentCondition, EquipmentStatus, RentalStatus
from app.models.equipment import Equipment
from app.models.rental import Rental
from app.models.site import Site
from app.models.usage_log import UsageLog
from app.models.operator import Operator
from app.schemas.common import Page
from app.schemas.equipment import EquipmentOut, OperatorOut, RentalSummaryOut, SiteOut

router = APIRouter(tags=["assets"])


def _latest_condition(session: Session, equipment_id: int) -> EquipmentCondition:
    log = session.exec(
        select(UsageLog)
        .where(UsageLog.equipment_id == equipment_id)
        .order_by(UsageLog.log_date.desc())
        .limit(1)
    ).first()
    return log.condition if log else EquipmentCondition.good


def _usage_stats(session: Session, equipment_id: int) -> tuple[float | None, float | None, float | None]:
    row = session.exec(
        select(
            func.avg(UsageLog.engine_hours),
            func.avg(UsageLog.idle_hours),
        ).where(UsageLog.equipment_id == equipment_id)
    ).one()
    avg_engine, avg_idle = row
    if avg_engine is None:
        return None, None, None
    total = (avg_engine or 0) + (avg_idle or 0)
    utilization = round((avg_engine / total) * 100, 1) if total > 0 else 0.0
    return round(avg_engine, 2), round(avg_idle or 0, 2), utilization


def _equipment_to_out(session: Session, equipment: Equipment, ref_date: date) -> EquipmentOut:
    site = session.get(Site, equipment.current_site_id) if equipment.current_site_id else None
    active_rental = None
    if equipment.current_rental_id:
        rental = session.get(Rental, equipment.current_rental_id)
        if rental:
            operator = session.get(Operator, rental.operator_id) if rental.operator_id else None
            rental_site = session.get(Site, rental.site_id) if rental.site_id else None
            days_to_return = None
            if rental.status in (RentalStatus.active, RentalStatus.overdue):
                days_to_return = (rental.expected_return_date - ref_date).days
            active_rental = RentalSummaryOut(
                id=rental.id,
                site_code=rental_site.code if rental_site else None,
                site_name=rental_site.name if rental_site else None,
                operator_code=operator.code if operator else None,
                check_out_date=rental.check_out_date,
                expected_return_date=rental.expected_return_date,
                days_to_return=days_to_return,
                status=rental.status.value,
            )
    avg_engine, avg_idle, utilization = _usage_stats(session, equipment.id)
    return EquipmentOut(
        id=equipment.id,
        code=equipment.code,
        type=equipment.type,
        model=equipment.model,
        status=equipment.status,
        current_site_code=site.code if site else None,
        current_site_name=site.name if site else None,
        current_condition=_latest_condition(session, equipment.id),
        avg_engine_hours=avg_engine,
        avg_idle_hours=avg_idle,
        utilization_pct=utilization,
        active_rental=active_rental,
    )


@router.get("/equipment", response_model=Page[EquipmentOut])
def list_equipment(
    session: Session = Depends(get_session),
    status: EquipmentStatus | None = None,
    type: str | None = Query(default=None, alias="type"),
    site_id: int | None = None,
    search: str | None = None,
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
) -> Page[EquipmentOut]:
    query = select(Equipment)
    if status:
        query = query.where(Equipment.status == status)
    if type:
        query = query.where(Equipment.type == type)
    if site_id:
        query = query.where(Equipment.current_site_id == site_id)
    if search:
        like = f"%{search}%"
        query = query.where((Equipment.code.ilike(like)) | (Equipment.type.ilike(like)))
    count_query = select(func.count()).select_from(Equipment)
    if status:
        count_query = count_query.where(Equipment.status == status)
    if type:
        count_query = count_query.where(Equipment.type == type)
    if site_id:
        count_query = count_query.where(Equipment.current_site_id == site_id)
    if search:
        like = f"%{search}%"
        count_query = count_query.where((Equipment.code.ilike(like)) | (Equipment.type.ilike(like)))
    total = session.exec(count_query).one()
    items = session.exec(query.order_by(Equipment.code).offset((page - 1) * size).limit(size)).all()
    ref_date = date.today()
    return Page(
        items=[_equipment_to_out(session, eq, ref_date) for eq in items],
        total=total,
        page=page,
        size=size,
    )


@router.get("/equipment/{code}", response_model=EquipmentOut)
def get_equipment(code: str, session: Session = Depends(get_session)) -> EquipmentOut:
    equipment = session.exec(select(Equipment).where(Equipment.code == code)).first()
    if not equipment:
        from fastapi import HTTPException

        raise HTTPException(status_code=404, detail="Equipment not found")
    return _equipment_to_out(session, equipment, date.today())


@router.get("/equipment/{code}/qr")
def get_equipment_qr(code: str, session: Session = Depends(get_session)) -> dict[str, str]:
    equipment = session.exec(select(Equipment).where(Equipment.code == code)).first()
    if not equipment:
        from fastapi import HTTPException

        raise HTTPException(status_code=404, detail="Equipment not found")
    return {"code": equipment.code, "payload": equipment.code}


@router.get("/sites", response_model=list[SiteOut])
def list_sites(session: Session = Depends(get_session)) -> list[SiteOut]:
    return session.exec(select(Site).order_by(Site.code)).all()


@router.get("/operators", response_model=list[OperatorOut])
def list_operators(session: Session = Depends(get_session)) -> list[OperatorOut]:
    return session.exec(select(Operator).order_by(Operator.code)).all()
