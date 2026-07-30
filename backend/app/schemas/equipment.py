from datetime import date
from typing import Optional

from pydantic import BaseModel

from app.models.enums import EquipmentCondition, EquipmentStatus


class SiteOut(BaseModel):
    id: int
    code: str
    name: str
    lat: float
    lng: float
    project_type: Optional[str] = None
    project_phase: Optional[str] = None
    demand_pattern: str

    model_config = {"from_attributes": True}


class OperatorOut(BaseModel):
    id: int
    code: str
    name: str
    phone: Optional[str] = None

    model_config = {"from_attributes": True}


class RentalSummaryOut(BaseModel):
    id: int
    site_code: Optional[str] = None
    site_name: Optional[str] = None
    operator_code: Optional[str] = None
    check_out_date: date
    expected_return_date: date
    days_to_return: Optional[int] = None
    status: str


class EquipmentOut(BaseModel):
    id: int
    code: str
    type: str
    model: Optional[str] = None
    status: EquipmentStatus
    current_site_code: Optional[str] = None
    current_site_name: Optional[str] = None
    current_condition: EquipmentCondition = EquipmentCondition.good
    avg_engine_hours: Optional[float] = None
    avg_idle_hours: Optional[float] = None
    utilization_pct: Optional[float] = None
    active_rental: Optional[RentalSummaryOut] = None

    model_config = {"from_attributes": True}
