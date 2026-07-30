from typing import Optional

from sqlmodel import Field, Relationship, SQLModel


class Operator(SQLModel, table=True):
    __tablename__ = "operator"

    id: Optional[int] = Field(default=None, primary_key=True)
    code: str = Field(index=True, unique=True)
    name: str
    phone: Optional[str] = None

    rentals: list["Rental"] = Relationship(back_populates="operator")
