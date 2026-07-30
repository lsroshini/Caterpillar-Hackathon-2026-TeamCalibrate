from datetime import date
from typing import Optional

from sqlmodel import Field, Relationship, SQLModel

from app.models.enums import DemandPattern


class Site(SQLModel, table=True):
    __tablename__ = "site"

    id: Optional[int] = Field(default=None, primary_key=True)
    code: str = Field(index=True, unique=True)
    name: str
    lat: float
    lng: float
    project_type: Optional[str] = None
    project_phase: Optional[str] = None
    demand_pattern: DemandPattern = DemandPattern.stable

    equipment: list["Equipment"] = Relationship(back_populates="current_site")
    rentals: list["Rental"] = Relationship(back_populates="site")
