"""Overdue-risk scoring for active rentals based on historical return behavior."""

from collections import defaultdict

import numpy as np


class OverduePredictor:
    """
    Predicts overdue probability for active rentals based on:
    - Operator's historical on-time return rate
    - Equipment type average overdue rate
    - Rental duration (longer = higher risk)
    - Whether an operator is assigned at all
    """

    def __init__(self):
        self.operator_rates = {}
        self.type_rates = {}
        self.duration_risk_factor = 0.0
        self.fitted = False

    def fit(self, historical_rentals: list):
        """Learn overdue patterns from completed rentals."""
        op_stats = defaultdict(lambda: {"total": 0, "overdue": 0})
        type_stats = defaultdict(lambda: {"total": 0, "overdue": 0})
        durations, overdue_flags = [], []

        for r in historical_rentals:
            if r.get("status") not in ("returned", "returned_late"):
                continue

            is_late = r["status"] == "returned_late"

            if r.get("operator_id"):
                op_stats[r["operator_id"]]["total"] += 1
                if is_late:
                    op_stats[r["operator_id"]]["overdue"] += 1

            etype = r.get("equipment_type", "Unknown")
            type_stats[etype]["total"] += 1
            if is_late:
                type_stats[etype]["overdue"] += 1

            durations.append(r.get("rental_days", 0))
            overdue_flags.append(1 if is_late else 0)

        self.operator_rates = {
            op: s["overdue"] / max(s["total"], 1) for op, s in op_stats.items()
        }
        self.type_rates = {
            t: s["overdue"] / max(s["total"], 1) for t, s in type_stats.items()
        }

        if durations and len(set(durations)) > 1 and len(set(overdue_flags)) > 1:
            self.duration_risk_factor = float(np.corrcoef(durations, overdue_flags)[0, 1])

        self.fitted = True

    def predict_risk(self, rental: dict) -> dict:
        """Returns { risk_pct, risk_level, contributing_factors } for an active rental."""
        factors, scores = [], []

        op_rate = self.operator_rates.get(rental.get("operator_id"), 0.25)
        scores.append(op_rate)
        if op_rate > 0.4:
            factors.append(f"Operator returns late {op_rate * 100:.0f}% of the time")

        type_rate = self.type_rates.get(rental.get("equipment_type"), 0.25)
        scores.append(type_rate)
        if type_rate > 0.3:
            factors.append(
                f"{rental.get('equipment_type', 'This type')}s are returned late "
                f"{type_rate * 100:.0f}% of the time"
            )

        duration = rental.get("rental_days", 14)
        duration_score = min(1.0, duration / 45)
        scores.append(duration_score * 0.5)
        if duration > 30:
            factors.append(f"Long rental ({duration} days) — higher overdue risk")

        if not rental.get("operator_assigned", True):
            scores.append(0.8)
            factors.append("No operator assigned — no accountability")

        risk_pct = round(float(np.mean(scores)) * 100, 1)
        level = "high" if risk_pct > 60 else "medium" if risk_pct > 35 else "low"

        return {
            "risk_pct": risk_pct,
            "risk_level": level,
            "contributing_factors": factors,
        }
