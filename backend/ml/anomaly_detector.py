"""Multi-method anomaly detection for rental equipment (SciPy)."""

from typing import Dict, List

import numpy as np
from scipy import stats
from scipy.spatial.distance import mahalanobis


class AnomalyDetector:
    """
    Method 1: Multivariate z-score (statistical outliers)
    Method 2: Rule-based domain detection (business logic)
    Method 3: Mahalanobis distance (correlated feature outliers)

    Results are merged and deduplicated by (equipment_id, anomaly_type).
    """

    FEATURES = [
        "utilization_pct",
        "fuel_efficiency_ratio",
        "idle_hours_per_day",
        "engine_hours_per_day",
        "vibration_avg_mms",
        "gps_deviation_km",
    ]

    Z_THRESHOLD = 2.5
    MAHAL_THRESHOLD = 3.0

    def __init__(self):
        self.feature_matrix = None
        self.mean = None
        self.cov_inv = None
        self.fitted = False
        self.rental_ids: List[str] = []

    # ── fitting ──────────────────────────────────────────────

    def fit(self, rentals: List[Dict]):
        """Establish fleet baselines from historical rentals (ghost machines excluded)."""
        rows = []
        self.rental_ids = []

        for r in rentals:
            if not r.get("operator_assigned", True):
                continue
            row = self._feature_row(r)
            if row is None:
                continue
            rows.append(row)
            self.rental_ids.append(r.get("id") or r.get("equipment_id"))

        if len(rows) < 3:
            self.fitted = False
            return

        self.feature_matrix = np.array(rows)
        self.mean = np.mean(self.feature_matrix, axis=0)

        cov = np.cov(self.feature_matrix.T)
        try:
            self.cov_inv = np.linalg.inv(cov)
        except np.linalg.LinAlgError:
            self.cov_inv = np.linalg.pinv(cov)

        self.fitted = True

    def _feature_row(self, r: Dict):
        try:
            gps_dev = r.get("gps_deviation_km")
            if gps_dev is None or gps_dev == "":
                gps_dev = 0.0
            return [
                float(r["utilization_pct"]),
                float(r["fuel_efficiency_ratio"]),
                float(r["idle_hours_per_day"]),
                float(r["engine_hours_per_day"]),
                float(r["vibration_avg_mms"]),
                float(gps_dev),
            ]
        except (KeyError, TypeError, ValueError):
            return None

    # ── detection ────────────────────────────────────────────

    def detect(self, rentals: List[Dict]) -> List[Dict]:
        """Run all detection methods and return a merged, severity-sorted anomaly list."""
        anomalies = []
        anomalies.extend(self._zscore_detection(rentals))
        anomalies.extend(self._rule_based_detection(rentals))
        if self.fitted:
            anomalies.extend(self._mahalanobis_detection(rentals))

        seen = {}
        for a in anomalies:
            key = (a["equipment_id"], a["anomaly_type"])
            if key not in seen or a["severity"] > seen[key]["severity"]:
                seen[key] = a

        return sorted(seen.values(), key=lambda x: -x["severity"])

    def _zscore_detection(self, rentals):
        anomalies = []
        matrix, valid_rentals = [], []
        for r in rentals:
            row = self._feature_row(r)
            if row is not None:
                matrix.append(row)
                valid_rentals.append(r)

        if len(matrix) < 3:
            return anomalies

        matrix = np.array(matrix)
        z_scores = np.abs(stats.zscore(matrix, axis=0))
        z_scores = np.nan_to_num(z_scores)

        for i, r in enumerate(valid_rentals):
            flagged = []
            max_z = 0.0
            for j, f in enumerate(self.FEATURES):
                if z_scores[i][j] > self.Z_THRESHOLD:
                    flagged.append((f, float(z_scores[i][j]), float(matrix[i][j])))
                    max_z = max(max_z, float(z_scores[i][j]))

            if flagged:
                anomalies.append({
                    "equipment_id": r["equipment_id"],
                    "anomaly_type": self._classify_anomaly(flagged),
                    "severity": round(max_z, 2),
                    "features": {f: {"z_score": round(z, 2), "value": v} for f, z, v in flagged},
                    "reason": f"Statistical outlier: {len(flagged)} features exceed {self.Z_THRESHOLD}σ threshold",
                })

        return anomalies

    def _rule_based_detection(self, rentals):
        anomalies = []

        for r in rentals:
            # Rule 1: Ghost machine (no operator, no site)
            if not r.get("operator_assigned", True):
                anomalies.append({
                    "equipment_id": r["equipment_id"],
                    "anomaly_type": "ghost_machine",
                    "severity": 5.0,
                    "features": {"operator_assigned": False, "site_id": r.get("site_id") or ""},
                    "reason": "Machine deployed with no operator and no assigned site",
                })

            engine = float(r.get("engine_hours_per_day") or 0)
            idle = float(r.get("idle_hours_per_day") or 0)

            # Rule 2: Chronic idle
            if engine < 1.5 and idle > 8:
                anomalies.append({
                    "equipment_id": r["equipment_id"],
                    "anomaly_type": "chronic_idle",
                    "severity": round(idle / engine if engine > 0 else 10.0, 2),
                    "features": {"engine_hours": engine, "idle_hours": idle},
                    "reason": (
                        f"Engine runs {engine}h/day but idles {idle}h/day — "
                        f"{round((1 - engine / (engine + idle)) * 100)}% idle time"
                    ),
                })

            # Rule 3: Fuel theft / rough usage
            ratio = float(r.get("fuel_efficiency_ratio") or 1.0)
            if ratio > 2.0 and engine < 1.0:
                anomalies.append({
                    "equipment_id": r["equipment_id"],
                    "anomaly_type": "fuel_theft",
                    "severity": round(ratio * 2, 2),
                    "features": {"fuel_efficiency_ratio": ratio, "engine_hours": engine},
                    "reason": (
                        f"Fuel consumption {ratio}x above OEM spec with only {engine}h "
                        "engine time — possible fuel siphoning"
                    ),
                })
            elif ratio > 1.8:
                anomalies.append({
                    "equipment_id": r["equipment_id"],
                    "anomaly_type": "rough_usage",
                    "severity": round(ratio, 2),
                    "features": {
                        "fuel_efficiency_ratio": ratio,
                        "vibration": float(r.get("vibration_avg_mms") or 0),
                    },
                    "reason": f"Fuel consumption {ratio}x above OEM spec — machine being overloaded or misused",
                })

            # Rule 4: GPS mismatch
            gps_dev = r.get("gps_deviation_km")
            if gps_dev not in (None, "") and float(gps_dev) > 50:
                anomalies.append({
                    "equipment_id": r["equipment_id"],
                    "anomaly_type": "gps_mismatch",
                    "severity": round(float(gps_dev) / 100, 2),
                    "features": {
                        "gps_deviation_km": float(gps_dev),
                        "site_city": r.get("site_city") or "",
                    },
                    "reason": (
                        f"Machine is {float(gps_dev):.0f}km from its assigned site "
                        f"in {r.get('site_city') or 'unknown'}"
                    ),
                })

            # Rule 5: Never returned
            if r.get("status") == "overdue":
                overdue = int(r.get("overdue_days") or 0)
                penalty = int(r.get("overdue_penalty_inr") or 0)
                anomalies.append({
                    "equipment_id": r["equipment_id"],
                    "anomaly_type": "never_returned",
                    "severity": min(overdue / 5, 10.0),
                    "features": {"overdue_days": overdue, "penalty_inr": penalty},
                    "reason": f"Machine is {overdue} days overdue with ₹{penalty:,} in accumulated penalties",
                })

        return anomalies

    def _mahalanobis_detection(self, rentals):
        anomalies = []

        for r in rentals:
            row = self._feature_row(r)
            if row is None:
                continue
            point = np.array(row)
            try:
                dist = mahalanobis(point, self.mean, self.cov_inv)
            except ValueError:
                continue

            if dist > self.MAHAL_THRESHOLD:
                anomalies.append({
                    "equipment_id": r["equipment_id"],
                    "anomaly_type": "multivariate_outlier",
                    "severity": round(float(dist), 2),
                    "features": dict(zip(self.FEATURES, point.tolist())),
                    "reason": (
                        f"Mahalanobis distance {dist:.1f} — unusual combination of features "
                        "even though individual values may seem normal"
                    ),
                })

        return anomalies

    def _classify_anomaly(self, flagged_features):
        names = {f for f, _, _ in flagged_features}
        if "fuel_efficiency_ratio" in names and "engine_hours_per_day" in names:
            return "fuel_theft"
        if "idle_hours_per_day" in names:
            return "chronic_idle"
        if "fuel_efficiency_ratio" in names:
            return "rough_usage"
        if "gps_deviation_km" in names:
            return "gps_mismatch"
        if "vibration_avg_mms" in names:
            return "rough_usage"
        return "statistical_outlier"
