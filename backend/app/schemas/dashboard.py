from pydantic import BaseModel, Field


class DashboardSummaryOut(BaseModel):
    total_equipment: int
    rented: int
    available: int
    overdue: int
    maintenance: int
    needs_maintenance: int
    open_alerts: int
    fleet_utilization_pct: float
    active_rentals: int
    active_rentals_by_site: dict[str, int]


class DashboardActionOut(BaseModel):
    priority: int = Field(description="Lower number = higher priority")
    action_type: str
    title: str
    description: str
    equipment_code: str | None = None
    site_code: str | None = None
    severity: str = "warning"
