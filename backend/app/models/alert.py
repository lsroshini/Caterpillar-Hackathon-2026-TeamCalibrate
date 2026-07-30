from datetime import datetime
from typing import Optional

from sqlmodel import Field, SQLModel

from app.models.enums import AlertSeverity, AlertType


class Alert(SQLModel, table=True):
    __tablename__ = "alert"

    id: Optional[int] = Field(default=None, primary_key=True)
    type: AlertType
    severity: AlertSeverity
    equipment_id: Optional[int] = Field(default=None, foreign_key="equipment.id")
    site_id: Optional[int] = Field(default=None, foreign_key="site.id")
    title: str
    message: str
    explanation: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow, index=True)
    acknowledged: bool = False
