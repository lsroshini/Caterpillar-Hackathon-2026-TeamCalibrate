"""
Smart Rental Tracking System — Hybrid Anomaly Detection Pipeline
================================================================

Caterpillar Hackathon | Asset misuse, underutilization, rough-usage and
operational-anomaly detection for rented heavy equipment.

Target dataset: rental_tracking_dataset.csv (one row per rental, rich telemetry
— fuel efficiency, GPS deviation, vibration, overdue days, CO2, ...).

Design goals
------------
* HYBRID detection: deterministic business rules + unsupervised Isolation Forest.
* Modular, documented, production-style — every stage is an isolated, testable
  function so the same code path serves a batch CSV job *and* a live API request.
* Serializable model artifact (StandardScaler + IsolationForest inside a single
  sklearn Pipeline) so a Flask/FastAPI service can `joblib.load()` it and score
  one record at a time without re-fitting.
* Schema-robust: optional telemetry features are used only if present, so the
  same code runs on richer or leaner exports without edits.

Public entry points
--------------------
    run_batch(input_csv, output_csv)  -> pandas.DataFrame   # CSV in, CSV out
    train(df)                         -> sklearn.Pipeline    # fit + persist model
    score_records(records, model)     -> list[dict]          # API-friendly scoring

CLI
---
    python pipeline.py --input rental_tracking_dataset.csv \
                       --output rental_tracking_results.csv
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from typing import Iterable

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler


# =====================================================================
# CONFIGURATION
# ---------------------------------------------------------------------
# Centralised, self-documenting knobs. Kept in one dataclass so the API
# layer, tests and the CLI share a single source of truth and so column
# mappings / thresholds can be tuned without hunting through the code.
# =====================================================================
@dataclass(frozen=True)
class Config:
    # --- Raw column names in the input CSV (edit here if the schema changes) ---
    id_col: str = "equipment_id"
    type_col: str = "equipment_type"
    site_col: str = "site_id"
    operator_col: str = "operator_id"
    operator_flag_col: str = "operator_assigned"   # existing bool column (if present)
    engine_col: str = "engine_hours_per_day"
    idle_col: str = "idle_hours_per_day"
    rental_col: str = "rental_days"
    gps_dev_col: str = "gps_deviation_km"

    # --- Rule thresholds (deterministic business logic) ---
    rough_usage_hours: float = 22.0        # engine hours/day above this = abuse
    low_engine_hours: float = 2.0          # engine hours/day below this = idle-heavy
    high_idle_hours: float = 8.0           # idle hours/day above this = underused
    max_hours_per_day: float = 24.0        # physical sanity ceiling
    # Equipment this far from its assigned site = geofence breach / theft. The
    # data is bimodal: normal jitter <3 km, then a cluster at 200-1774 km, so
    # any threshold in between cleanly isolates the breaches.
    gps_breach_km: float = 50.0

    # --- Isolation Forest hyper-parameters (see plan.md for justification) ---
    n_estimators: int = 200
    # Rules deterministically own ~9-10% of this data; contamination is scoped
    # LOWER so the forest surfaces *novel* telemetry outliers (GPS deviation,
    # vibration, fuel-efficiency drift) rather than relearning the rules.
    contamination: float = 0.05
    max_samples: str | int = "auto"
    random_state: int = 42

    # Required engineered/core features (always used — NO identifiers).
    core_features: tuple[str, ...] = (
        "engine_hours_per_day",
        "idle_hours_per_day",
        "rental_days",
        "utilization",          # derived: engine / (engine + idle)
        "site_assigned",        # derived 0/1
        "operator_assigned",    # derived 0/1
    )
    # Optional telemetry — included ONLY if present in the CSV. These give the
    # Isolation Forest its real power to flag "unusual operational patterns".
    optional_features: tuple[str, ...] = (
        "fuel_efficiency_ratio",
        "gps_deviation_km",
        "vibration_avg_mms",
        "overdue_days",
        "co2_per_engine_hour_kg",
    )

    model_path: str = "anomaly_model.joblib"


CFG = Config()


def resolve_features(df: pd.DataFrame, cfg: Config = CFG) -> list[str]:
    """Model feature list = core features + whichever optional ones exist."""
    return list(cfg.core_features) + [c for c in cfg.optional_features if c in df.columns]


# =====================================================================
# 1. DATA LOADING & CLEANING
# =====================================================================
def load_data(path: str) -> pd.DataFrame:
    """Read the raw rental CSV and normalise 'empty-ish' values to NaN."""
    df = pd.read_csv(path)
    df = df.replace(r"^\s*$", np.nan, regex=True)
    df = df.replace(["NA", "N/A", "null", "None", "-"], np.nan)
    return df


def _to_numeric(df: pd.DataFrame, cols: Iterable[str]) -> pd.DataFrame:
    """Coerce columns to numeric (bad strings -> NaN)."""
    for col in cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def _truthy(series: pd.Series) -> pd.Series:
    """Interpret a bool / 'True'/'False' string / 1/0 column as boolean."""
    if series.dtype == bool:
        return series
    return series.astype(str).str.strip().str.lower().isin({"true", "1", "yes"})


# =====================================================================
# 2. FEATURE ENGINEERING
# ---------------------------------------------------------------------
# Derived features chosen to make anomalies statistically separable
# without leaking identifiers. See plan.md "Feature Engineering".
# =====================================================================
def engineer_features(df: pd.DataFrame, cfg: Config = CFG) -> pd.DataFrame:
    """Add derived, model-ready features. Pure function — returns a copy."""
    df = df.copy()

    numeric_cols = [cfg.engine_col, cfg.idle_col, cfg.rental_col, *cfg.optional_features]
    df = _to_numeric(df, numeric_cols)

    # --- Site assigned flag (missing identifier -> 0) ---
    if cfg.site_col in df.columns:
        df["site_assigned"] = df[cfg.site_col].notna().astype(int)
    else:
        df["site_assigned"] = 0

    # --- Operator assigned flag: combine explicit bool column (if any) with
    #     presence of the operator id. Either signalling "no operator" -> 0. ---
    has_id = df[cfg.operator_col].notna() if cfg.operator_col in df.columns else True
    if cfg.operator_flag_col in df.columns:
        flag = _truthy(df[cfg.operator_flag_col])
        df["operator_assigned"] = (flag & has_id).astype(int)
    else:
        df["operator_assigned"] = pd.Series(has_id, index=df.index).astype(int)

    # --- Median imputation for numeric operational columns (robust to outliers,
    #     keeps every row scorable instead of dropping possible anomalies) ---
    for col in numeric_cols:
        if col in df.columns:
            df[col] = df[col].fillna(df[col].median())

    # --- Utilization = engine / (engine + idle) in [0, 1]. Low utilization +
    #     high idle = underutilization; 0 with rental_days > 0 = ghost rental.
    #     Computed per the required formula (independent of any pre-existing
    #     utilization_pct column). Epsilon guards divide-by-zero. ---
    total_hours = df[cfg.engine_col] + df[cfg.idle_col]
    df["utilization"] = df[cfg.engine_col] / (total_hours + 1e-6)

    return df


# =====================================================================
# 3. RULE-BASED DETECTION (deterministic, explainable)
# =====================================================================
def rule_based_detection(df: pd.DataFrame, cfg: Config = CFG) -> pd.Series:
    """Return a Series of rule reasons ('Normal' when no rule fires)."""
    e, i, r = df[cfg.engine_col], df[cfg.idle_col], df[cfg.rental_col]

    rules = {
        "Rough Usage": e > cfg.rough_usage_hours,
        "Underutilized": (e < cfg.low_engine_hours) & (i > cfg.high_idle_hours),
        "No Site Assigned": df["site_assigned"].eq(0),
        "No Operator Assigned": df["operator_assigned"].eq(0),
        "Ghost Rental": (r > 0) & (e == 0) & (i == 0),
        "Impossible Hours (>24/day)": (e + i) > cfg.max_hours_per_day,
    }

    # Geofence breach — only if the telemetry column is present. Catches the
    # far-from-site cases that Isolation Forest dilutes across many features.
    if cfg.gps_dev_col in df.columns:
        rules["Geofence Breach"] = df[cfg.gps_dev_col] > cfg.gps_breach_km

    reasons = pd.Series("", index=df.index)
    for label, mask in rules.items():
        reasons = reasons.where(~mask, reasons + label + "; ")

    return reasons.str.rstrip("; ").replace("", "Normal")


# =====================================================================
# 4. ISOLATION FOREST (unsupervised, catches the "unknown unknowns")
# ---------------------------------------------------------------------
# Scaler + model live in ONE sklearn Pipeline so persistence and inference
# are atomic — the API never has to remember to scale before predicting.
# =====================================================================
def build_model(cfg: Config = CFG) -> Pipeline:
    """Construct the (unfitted) StandardScaler -> IsolationForest pipeline."""
    return Pipeline(
        steps=[
            ("scaler", StandardScaler()),
            (
                "iforest",
                IsolationForest(
                    n_estimators=cfg.n_estimators,
                    contamination=cfg.contamination,
                    max_samples=cfg.max_samples,
                    random_state=cfg.random_state,
                    n_jobs=-1,
                ),
            ),
        ]
    )


def train(df: pd.DataFrame, cfg: Config = CFG, persist: bool = True) -> Pipeline:
    """Fit the pipeline on engineered features and (optionally) persist it.

    The chosen feature list is stashed on the fitted estimator so inference
    always uses the exact same columns in the same order.
    """
    features = resolve_features(df, cfg)
    model = build_model(cfg)
    model.fit(df[features])
    model.feature_names_ = features        # remember what we trained on
    if persist:
        joblib.dump(model, cfg.model_path)
    return model


def _predict_frame(df: pd.DataFrame, model: Pipeline, cfg: Config = CFG) -> pd.DataFrame:
    """Attach Isolation Forest label + anomaly score to the frame."""
    features = getattr(model, "feature_names_", resolve_features(df, cfg))
    X = df[features]
    raw = model.predict(X)                       # -1 = anomaly, 1 = normal
    # decision_function: higher = more normal. Negate for an intuitive
    # "anomaly score" where higher = more anomalous (handy for ranking/UI).
    score = -model.decision_function(X)

    df = df.copy()
    df["iforest_prediction"] = np.where(raw == -1, "Anomaly", "Normal")
    df["anomaly_score"] = np.round(score, 4)
    return df


# =====================================================================
# 5. HYBRID FUSION
# =====================================================================
def fuse(row: pd.Series) -> str:
    if row["rule_based_detection"] != "Normal":
        return row["rule_based_detection"]        # deterministic wins
    if row["iforest_prediction"] == "Anomaly":
        return "ML Detected Anomaly"              # novel / statistical outlier
    return "Normal"


def combine_predictions(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["final_prediction"] = df.apply(fuse, axis=1)
    df["is_anomaly"] = (df["final_prediction"] != "Normal").astype(int)
    return df


# =====================================================================
# 6. ORCHESTRATION — batch (CSV) and single-record (API) paths
# =====================================================================
def run_batch(input_csv: str, output_csv: str | None = None, cfg: Config = CFG) -> pd.DataFrame:
    """End-to-end batch job: CSV in -> enriched CSV out. Returns the DataFrame."""
    raw = load_data(input_csv)
    feat = engineer_features(raw, cfg)

    model = train(feat, cfg, persist=True)
    scored = _predict_frame(feat, model, cfg)

    scored["rule_based_detection"] = rule_based_detection(scored, cfg)
    result = combine_predictions(scored)

    if output_csv:
        result.to_csv(output_csv, index=False)
    return result


def score_records(records: list[dict], model: Pipeline | None = None, cfg: Config = CFG) -> list[dict]:
    """
    Score one or more raw records (list of dicts) — the function a FastAPI/Flask
    endpoint calls. Loads the persisted model if one isn't supplied.

    Example (FastAPI):
        from pipeline import score_records
        @app.post("/score")
        def score(records: list[dict]): return score_records(records)
    """
    if model is None:
        model = joblib.load(cfg.model_path)

    df = pd.DataFrame(records).replace(r"^\s*$", np.nan, regex=True)
    feat = engineer_features(df, cfg)
    scored = _predict_frame(feat, model, cfg)
    scored["rule_based_detection"] = rule_based_detection(scored, cfg)
    result = combine_predictions(scored)

    cols = [
        cfg.id_col, "iforest_prediction", "anomaly_score",
        "rule_based_detection", "final_prediction", "is_anomaly",
    ]
    cols = [c for c in cols if c in result.columns]
    return result[cols].to_dict(orient="records")


# =====================================================================
# 7. CLI + lightweight reporting
# =====================================================================
def _report(df: pd.DataFrame, features: list[str]) -> None:
    print("=" * 60)
    print("SMART RENTAL TRACKING - HYBRID ANOMALY DETECTION")
    print("=" * 60)
    print(f"Records scored : {len(df)}")
    print(f"Model features : {', '.join(features)}")
    print(f"Anomalies      : {int(df['is_anomaly'].sum())} "
          f"({100 * df['is_anomaly'].mean():.1f}%)")
    print("\nFinal classification breakdown:")
    print(df["final_prediction"].value_counts().to_string())
    print("\nIsolation Forest raw split:")
    print(df["iforest_prediction"].value_counts().to_string())
    print("\nTop 10 by anomaly score (novel-pattern candidates):")
    show = [CFG.id_col, CFG.engine_col, CFG.idle_col]
    for c in ("gps_deviation_km", "vibration_avg_mms", "fuel_efficiency_ratio"):
        if c in df.columns:
            show.append(c)
    show += ["final_prediction", "anomaly_score"]
    top = df.sort_values("anomaly_score", ascending=False).head(10)
    print(top[show].to_string(index=False))


def main() -> None:
    parser = argparse.ArgumentParser(description="Hybrid rental anomaly detection")
    parser.add_argument("--input", default="rental_tracking_dataset.csv")
    parser.add_argument("--output", default="rental_tracking_results.csv")
    args = parser.parse_args()

    result = run_batch(args.input, args.output)
    _report(result, resolve_features(result))
    print(f"\nResults saved to  : {args.output}")
    print(f"Model persisted to: {CFG.model_path}")


if __name__ == "__main__":
    main()
