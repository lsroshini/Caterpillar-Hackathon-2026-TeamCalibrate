from datetime import date
from typing import Optional

from sqlmodel import Field, SQLModel


class SimState(SQLModel, table=True):
    __tablename__ = "sim_state"

    id: Optional[int] = Field(default=1, primary_key=True)
    sim_date: date
    speed: int = 30
    running: bool = False
