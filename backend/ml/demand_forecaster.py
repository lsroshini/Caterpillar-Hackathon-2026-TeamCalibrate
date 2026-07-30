"""Demand forecasting per site using SciPy curve fitting + cross-site pattern transfer."""

from collections import defaultdict
from datetime import datetime

import numpy as np
from scipy.optimize import curve_fit
from scipy.stats import linregress, pearsonr


class DemandForecaster:
    """
    1. Historical rental frequency fitted to a seasonal curve
    2. Cross-site pattern transfer (sites with similar project types)
    """

    def _seasonal_model(self, t, a, b, c, d):
        """y = a*sin(2π t/30 + b) + c*t + d — monthly seasonality + linear trend."""
        return a * np.sin(2 * np.pi * t / 30 + b) + c * t + d

    def fit_site(self, rentals_at_site: list, equipment_type: str = None):
        """Fit a weekly demand curve for one site. Returns params + R², or None."""
        if equipment_type:
            rentals_at_site = [
                r for r in rentals_at_site if r.get("equipment_type") == equipment_type
            ]

        if len(rentals_at_site) < 5:
            return None

        min_date = min(self._date(r["checkout_date"]) for r in rentals_at_site)
        weekly_counts = defaultdict(int)
        for r in rentals_at_site:
            week_num = (self._date(r["checkout_date"]) - min_date).days // 7
            weekly_counts[week_num] += 1

        max_week = max(weekly_counts.keys())
        t = np.arange(0, max_week + 1)
        y = np.array([weekly_counts.get(int(w), 0) for w in t], dtype=float)

        if len(y) >= 4:
            kernel = np.ones(4) / 4
            y_smooth = np.convolve(y, kernel, mode="same")
        else:
            y_smooth = y

        avg = float(np.mean(y_smooth))

        # An unconstrained linear trend fit to a short, noisy weekly-count
        # series (often averaging ~1 rental/week) is barely identifiable —
        # a single quiet or busy month at the tail of the window can swing
        # the slope enough that extrapolating it a few weeks forward drives
        # demand to zero (or to an implausible multiple of the historical
        # average). Bounding the trend's total swing across the *observed*
        # window to at most half the average level keeps the fitted
        # seasonality — not curve-fit noise — in control of the forecast.
        max_trend_swing = max(0.5 * avg, 0.1)
        c_bound = max_trend_swing / max(int(max_week), 1)

        try:
            popt, _ = curve_fit(
                self._seasonal_model, t, y_smooth,
                p0=[1, 0, 0.0, avg],
                bounds=(
                    [-np.inf, -np.inf, -c_bound, -np.inf],
                    [np.inf, np.inf, c_bound, np.inf],
                ),
                maxfev=5000,
            )
            y_pred = self._seasonal_model(t, *popt)
            ss_res = np.sum((y_smooth - y_pred) ** 2)
            ss_tot = np.sum((y_smooth - np.mean(y_smooth)) ** 2)
            r_squared = 1 - (ss_res / ss_tot) if ss_tot > 0 else 0

            return {
                "params": popt.tolist(),
                "r_squared": round(float(r_squared), 3),
                "weeks_of_data": int(max_week + 1),
                "avg_weekly_demand": round(float(np.mean(y)), 2),
                "model": "seasonal",
            }
        except RuntimeError:
            slope, intercept, r, _, _ = linregress(t, y_smooth)
            return {
                "params": [0, 0, float(slope), float(intercept)],
                "r_squared": round(float(r) ** 2, 3),
                "weeks_of_data": int(max_week + 1),
                "avg_weekly_demand": round(float(np.mean(y)), 2),
                "model": "linear_fallback",
            }

    def predict(self, fit_result: dict, horizon_weeks: int = 8):
        """Generate predictions for the next N weeks."""
        if fit_result is None:
            return []

        params = fit_result["params"]
        start_week = fit_result["weeks_of_data"]

        predictions = []
        for w in range(horizon_weeks):
            t = start_week + w
            demand = max(0, self._seasonal_model(t, *params))
            confidence = max(0.3, fit_result["r_squared"] * (1 - w * 0.05))
            predictions.append({
                "week_offset": w + 1,
                "predicted_demand": round(float(demand), 1),
                "confidence": round(float(confidence), 2),
            })

        return predictions

    def find_similar_sites(self, target_site_id: str, all_rentals: list, top_n: int = 3):
        """Rank other sites by weekly-demand correlation with the target site."""
        site_rentals = defaultdict(list)
        for r in all_rentals:
            if r.get("site_id"):
                site_rentals[r["site_id"]].append(r)

        if target_site_id not in site_rentals:
            return []

        target = site_rentals[target_site_id]
        target_type = target[0].get("project_type", "")

        similarities = []
        for site_id, rentals in site_rentals.items():
            if site_id == target_site_id or len(rentals) < 3:
                continue

            type_match = rentals[0].get("project_type", "") == target_type

            t_counts = self._weekly_vector(target)
            s_counts = self._weekly_vector(rentals)
            min_len = min(len(t_counts), len(s_counts))
            if min_len < 3:
                continue

            try:
                corr, _ = pearsonr(t_counts[:min_len], s_counts[:min_len])
            except ValueError:
                continue
            if np.isnan(corr):
                corr = 0.0

            score = (corr + 1) / 2
            if type_match:
                score = min(1.0, score + 0.2)

            similarities.append({
                "site_id": site_id,
                "city": rentals[0].get("site_city", ""),
                "project_type": rentals[0].get("project_type", ""),
                "correlation": round(float(corr), 3),
                "similarity_score": round(float(score), 3),
                "rental_count": len(rentals),
            })

        return sorted(similarities, key=lambda x: -x["similarity_score"])[:top_n]

    def _weekly_vector(self, rentals):
        min_date = min(self._date(r["checkout_date"]) for r in rentals)
        counts = defaultdict(int)
        for r in rentals:
            week = (self._date(r["checkout_date"]) - min_date).days // 7
            counts[week] += 1
        max_week = max(counts.keys()) if counts else 0
        return [counts.get(w, 0) for w in range(max_week + 1)]

    @staticmethod
    def _date(value) -> datetime:
        if isinstance(value, datetime):
            return value.replace(tzinfo=None)
        return datetime.strptime(str(value)[:10], "%Y-%m-%d")
