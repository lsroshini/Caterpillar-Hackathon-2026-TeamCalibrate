from datetime import date
from typing import Optional

from sqlmodel import Field, Relationship, SQLModel

from app.models.enums import CheckoutMethod, RentalStatus


class Rental(SQLModel, table=True):
    __tablename__ = "rental"

    id: Optional[int] = Field(default=None, primary_key=True)
    equipment_id: int = Field(foreign_key="equipment.id", index=True)
    site_id: Optional[int] = Field(default=None, foreign_key="site.id", index=True)
    operator_id: Optional[int] = Field(default=None, foreign_key="operator.id")
    check_out_date: date = Field(index=True)
    expected_return_date: date
    actual_return_date: Optional[date] = None
    rental_rate_per_day: float = 0.0
    status: RentalStatus = Field(default=RentalStatus.active, index=True)
    checkout_method: Optional[CheckoutMethod] = None
    gps_deviation_km: Optional[float] = None
    overdue_days: int = 0
    overdue_penalty_inr: float = 0.0

    equipment: "Equipment" = Relationship(
        back_populates="rentals",
        sa_relationship_kwargs={"foreign_keys": "[Rental.equipment_id]"},
    )
    site: Optional["Site"] = Relationship(back_populates="rentals")
    operator: Optional["Operator"] = Relationship(back_populates="rentals")
    usage_logs: list["UsageLog"] = Relationship(back_populates="rental")
