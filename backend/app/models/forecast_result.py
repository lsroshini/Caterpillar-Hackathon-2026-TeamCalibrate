from datetime import date, datetime
from typing import Optional

from sqlmodel import Field, SQLModel

from app.models.enums import DemandPattern, ForecastModel


class ForecastResult(SQLModel, table=True):
    __tablename__ = "forecast_result"

    id: Optional[int] = Field(default=None, primary_key=True)
    site_id: int = Field(foreign_key="site.id", index=True)
    equipment_type: str
    forecast_date: date
    predicted_demand: float
    lower_bound: float
    upper_bound: float
    model_used: ForecastModel
    pattern_detected: DemandPattern
    generated_at: datetime = Field(default_factory=datetime.utcnow, index=True)
