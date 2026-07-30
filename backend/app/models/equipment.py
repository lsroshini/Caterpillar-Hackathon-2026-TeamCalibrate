from datetime import date
from typing import Optional

from sqlmodel import Field, Relationship, SQLModel

from app.models.enums import EquipmentStatus


class Equipment(SQLModel, table=True):
    __tablename__ = "equipment"

    id: Optional[int] = Field(default=None, primary_key=True)
    code: str = Field(index=True, unique=True)
    type: str = Field(index=True)
    model: Optional[str] = None
    status: EquipmentStatus = Field(default=EquipmentStatus.available, index=True)
    current_site_id: Optional[int] = Field(default=None, foreign_key="site.id")
    current_rental_id: Optional[int] = Field(default=None, index=True)
    fuel_burn_rate_lph: float = 10.0

    current_site: Optional["Site"] = Relationship(back_populates="equipment")
    rentals: list["Rental"] = Relationship(
        back_populates="equipment",
        sa_relationship_kwargs={"foreign_keys": "[Rental.equipment_id]"},
    )
    usage_logs: list["UsageLog"] = Relationship(back_populates="equipment")
