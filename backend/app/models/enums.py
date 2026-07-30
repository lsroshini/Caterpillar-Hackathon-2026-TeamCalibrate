from enum import Enum


class DemandPattern(str, Enum):
    stable = "stable"
    gradual_growth = "gradual_growth"
    spiky = "spiky"


class EquipmentStatus(str, Enum):
    available = "available"
    rented = "rented"
    overdue = "overdue"
    maintenance = "maintenance"


class RentalStatus(str, Enum):
    active = "active"
    returned = "returned"
    overdue = "overdue"


class CheckoutMethod(str, Enum):
    QR_Scan = "QR_Scan"
    RFID = "RFID"
    Manual_Entry = "Manual_Entry"


class EquipmentCondition(str, Enum):
    good = "good"
    needs_service = "needs_service"
    damaged = "damaged"


class AlertType(str, Enum):
    return_approaching = "return_approaching"
    overdue = "overdue"
    anomaly_idle = "anomaly_idle"
    anomaly_unassigned = "anomaly_unassigned"
    anomaly_no_operator = "anomaly_no_operator"
    anomaly_damaged_active = "anomaly_damaged_active"
    forecast_shortage = "forecast_shortage"
    reassignment_suggestion = "reassignment_suggestion"


class AlertSeverity(str, Enum):
    info = "info"
    warning = "warning"
    critical = "critical"


class ForecastModel(str, Enum):
    prophet = "prophet"
    arima = "arima"
    moving_avg = "moving_avg"
