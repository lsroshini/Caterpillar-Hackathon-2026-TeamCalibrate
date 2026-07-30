from datetime import datetime
from typing import Optional

from sqlmodel import Field, SQLModel


class AnomalyScore(SQLModel, table=True):
    __tablename__ = "anomaly_score"

    id: Optional[int] = Field(default=None, primary_key=True)
    equipment_id: int = Field(foreign_key="equipment.id", index=True)
    scored_at: datetime = Field(default_factory=datetime.utcnow)
    score: float
    is_anomaly: bool = False
    top_features: Optional[str] = None
    alert_id: Optional[int] = Field(default=None, foreign_key="alert.id")
