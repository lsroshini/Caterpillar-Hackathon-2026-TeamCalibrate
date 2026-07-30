from collections.abc import Generator

from sqlmodel import Session, SQLModel, create_engine

from app.core.config import settings

connect_args = {"check_same_thread": False}
engine = create_engine(settings.database_url, connect_args=connect_args)


def init_db() -> None:
    from app.models import (  # noqa: F401
        Alert,
        AnomalyScore,
        Equipment,
        ForecastResult,
        Operator,
        Rental,
        SimState,
        Site,
        UsageLog,
    )

    SQLModel.metadata.create_all(engine)
    with engine.connect() as conn:
        conn.exec_driver_sql("PRAGMA journal_mode=WAL")
        conn.commit()


def get_session() -> Generator[Session, None, None]:
    with Session(engine) as session:
        yield session
