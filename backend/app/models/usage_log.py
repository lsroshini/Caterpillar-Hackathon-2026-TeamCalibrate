from datetime import date
from typing import Optional

from sqlmodel import Field, Relationship, SQLModel, UniqueConstraint

from app.models.enums import EquipmentCondition


class UsageLog(SQLModel, table=True):
    __tablename__ = "usage_log"
    __table_args__ = (UniqueConstraint("equipment_id", "log_date", name="uq_usage_equipment_date"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    equipment_id: int = Field(foreign_key="equipment.id", index=True)
    rental_id: Optional[int] = Field(default=None, foreign_key="rental.id")
    log_date: date = Field(index=True)
    engine_hours: float = 0.0
    idle_hours: float = 0.0
    fuel_used_liters: float = 0.0
    operator_id: Optional[int] = Field(default=None, foreign_key="operator.id")
    site_id: Optional[int] = Field(default=None, foreign_key="site.id")
    downtime_hours: float = 0.0
    condition: EquipmentCondition = Field(default=EquipmentCondition.good)

    equipment: "Equipment" = Relationship(back_populates="usage_logs")
    rental: Optional["Rental"] = Relationship(back_populates="usage_logs")
