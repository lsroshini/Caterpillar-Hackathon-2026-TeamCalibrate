# Smart Rental Tracking System — Anomaly Detection Plan

**Caterpillar Hackathon** · Detecting asset misuse, underutilization, rough usage and operational anomalies in rented heavy equipment using a hybrid ML + business-rules pipeline.

**Target dataset:** `rental_tracking_dataset.csv` — realistic, telemetry-rich rental log.

---

## 1. Problem Statement

Rented construction equipment (excavators, cranes, loaders, dozers, dump trucks…) generates operational telemetry per rental. We need to automatically flag records that indicate:

| Anomaly | Business meaning |
|---|---|
| **Rough usage** | Machine run > 22 h/day → mechanical abuse, warranty/safety risk |
| **Underutilization** | Very low engine hours + high idle → capital sitting idle, wrong-sized fleet |
| **No operator assigned** | Accountability / compliance gap, possible theft |
| **No site assigned** | Asset unaccounted for / off-book usage |
| **Ghost rental** | Billed rental days but zero usage → billing fraud or logging failure |
| **Unknown patterns** | Statistically unusual combinations no hand-written rule anticipated (abnormal vibration, fuel-efficiency drift, …) |

Some anomalies are **deterministic** (a clear threshold defines them); others are **latent** (only visible as an unusual *combination* of features). A single technique can't cover both well — hence a **hybrid** design.

---

## 2. Data Understanding

**File:** `rental_tracking_dataset.csv` — **473 records × 35 columns**, one row per rental (equipment recurs across rentals).

**Schema (grouped):**

| Group | Columns | Role |
|---|---|---|
| Identity | `equipment_id`, `equipment_type`, `model` | ids/labels — **not** ML features |
| Site | `site_id`, `site_city`, `project_type`, `project_phase`, `site_latitude/longitude` | `site_id` presence → feature; rest contextual |
| Operator | `operator_id`, `operator_assigned` (bool) | presence → feature |
| Rental | `checkout_date`, `expected_return_date`, `actual_return_date`, `rental_days`, `status`, `checkout_method` | `rental_days` used; dates contextual |
| Cost | `daily_rate_inr`, `total_cost_inr`, `overdue_days`, `overdue_penalty_inr` | `overdue_days` → feature |
| **Usage** | `engine_hours_per_day`, `idle_hours_per_day`, `utilization_pct` | **core signals** |
| **Fuel** | `fuel_consumed_*`, `fuel_rate_lph_actual`, `oem_fuel_rate_lph`, `fuel_efficiency_ratio` | `fuel_efficiency_ratio` → feature |
| Emissions | `co2_emission_kg`, `co2_per_engine_hour_kg` | `co2_per_engine_hour_kg` → feature |
| **Location/Health** | `gps_latitude/longitude`, `gps_deviation_km`, `vibration_avg_mms` | **strong anomaly signals** |

**Profiling results (measured — these drive thresholds & contamination):**

- **Missing:** `site_id`, `operator_id`, site fields — **6 each** (same rows: unassigned rentals); `gps_deviation_km` — 6; `actual_return_date` — 25 (still-rented/overdue).
- `operator_assigned`: True 467 / False 6.
- `engine_hours_per_day`: 0–13.7, mean 6.6 → **rough usage (>22h) never occurs naturally here.**
- `idle_hours_per_day`: 0.1–13.6, mean 2.9.
- `rental_days`: 1–165, mean 22.9.
- `fuel_efficiency_ratio`: 0.85–3.49 (actual/OEM; >1 = burning more than spec).
- `vibration_avg_mms`: 2.0–16.5, mean 4.1 (ISO 10816: high = mechanical distress).
- `gps_deviation_km`: **bimodal** — 98% under 3 km (jitter), then a cluster of **14 records at 200–1774 km** (geofence breach / theft).
- Rule-hit counts on this data — underutilized: 36 · no-site: 6 · no-operator: 6 · rough/ghost: **0** (don't occur naturally). Geofence breaches: 14.

> **Key insight:** this realistic dataset has *no* >22h or ghost records, but it does have abnormal **vibration**, **fuel efficiency**, and **GPS** patterns. That is exactly why the pipeline can't rely on the five basic rules alone — the Isolation Forest and a geofence guard carry the load here.

---

## 3. Solution Architecture (Hybrid)

```
 raw CSV ─▶ load & clean ─▶ feature engineering ─┬─▶ RULE ENGINE ─────────────┐
                                                 │  (deterministic reasons)   │
                                                 └─▶ ISOLATION FOREST ─────────┼─▶ FUSION ─▶ final label + score ─▶ CSV / API
                                                    (scaler+model pipeline)    │
```

Two complementary detectors, then a fusion step:

1. **Rule engine** — fast, transparent, 100 % precise on patterns the business already understands. Produces a *human-readable reason*.
2. **Isolation Forest** — unsupervised; catches the "unknown unknowns" that don't trip any rule (e.g. a machine at max hours with vibration 16 mm/s and fuel ratio 2.4).
3. **Fusion** — rules take priority (explainable & trusted); the forest only speaks up when no rule fired, surfacing novel outliers as `ML Detected Anomaly`.

**Why hybrid rather than pure ML or pure rules?**
- Pure rules can't find patterns nobody encoded, and go stale as edge cases grow (note: 3 of the 5 basic rules find *nothing* on this data).
- Pure ML is opaque — a fleet manager won't act on "the model said so." It also *dilutes* single-feature extremes (see §6, GPS) and can't guarantee the obvious cases are caught.
- Hybrid gives **guaranteed coverage + explainability on known cases** and **discovery on unknown ones** — exactly what a real ops team needs.

---

## 4. Feature Engineering

> **Principle:** never feed identifiers (`equipment_id`, `site_id`, `operator_id`) to the model — high-cardinality labels with no ordinal meaning would let the model *memorize/leak* rather than generalize. We derive semantic features instead.

**Required derived features**

| Feature | Formula | Why it exposes anomalies |
|---|---|---|
| `utilization` | `engine / (engine + idle + 1e-6)` | Normalized [0,1] efficiency. Near 0 → powered but not working (underutilization/ghost); near 1 with high hours → heavy use. Computed per the required formula, independent of the dataset's own `utilization_pct`. `1e-6` guards ÷0. |
| `site_assigned` | `1 if site_id present else 0` | Turns a missing identifier into a clean binary signal instead of dropping the row. |
| `operator_assigned` | `1 if operator_assigned flag AND operator_id present else 0` | Combines the dataset's bool with id-presence for a robust 0/1. |

**Telemetry features added for the Isolation Forest** (present in this dataset; the code includes each *only if the column exists*, so it degrades gracefully on leaner exports):

| Feature | Why |
|---|---|
| `engine_hours_per_day`, `idle_hours_per_day`, `rental_days` | primary usage/context axes |
| `fuel_efficiency_ratio` | actual÷OEM fuel burn; drift → mechanical fault, fuel theft, or overload |
| `gps_deviation_km` | distance from assigned site; large → misuse/theft |
| `vibration_avg_mms` | mechanical-health proxy; high → rough usage / impending failure |
| `overdue_days` | contractual anomaly / hoarding |
| `co2_per_engine_hour_kg` | efficiency/emissions outlier |

This 11-feature space is what lets the forest flag *operational* anomalies (e.g. abnormal vibration + fuel) that **no basic rule describes** — the core objective.

**Why exclude `equipment_type` and dates?** An anomaly is defined by *behavior*, not machine class (a crane at 3 h isn't "more anomalous" than an excavator at 3 h). Dates matter only as `rental_days`, already derived.

**Missing-value handling**
- Numeric columns → **median imputation** (robust to the extreme outliers; mean would be dragged by 1774 km GPS / 165-day rentals). Keeps every row scorable.
- Missing `site_id` / `operator_id` → captured by the binary flags (→ 0), *not* filled — their absence is the signal.

**Scaling** — `StandardScaler` (zero mean, unit variance) on all model features. Isolation Forest is tree-based and largely scale-insensitive, but standardizing keeps mixed units (hours vs 0/1 flags vs km vs days) comparable for the `contamination` cut and makes the score reusable if we swap in a distance-based model later. Scaler + model are wrapped in **one `sklearn.Pipeline`** so scaling can never be skipped at inference.

---

## 5. Rule-Based Layer

Vectorized boolean masks (fast, whole-frame), each emitting a reason string:

| Rule | Condition | Fires here? |
|---|---|---|
| Rough Usage | `engine > 22` | no (max 13.7) — kept for other fleets |
| Underutilized | `engine < 2` **and** `idle > 8` | 36 |
| No Site Assigned | `site_assigned == 0` | 6 |
| No Operator Assigned | `operator_assigned == 0` | 6 |
| Ghost Rental | `rental_days > 0` **and** `engine == 0` **and** `idle == 0` | 0 — kept |
| Impossible Hours (>24/day) | `engine + idle > 24` *(data-quality/tampering guard)* | 0 |
| **Geofence Breach** | `gps_deviation_km > 50` *(added)* | **14** |

Multiple reasons concatenate. All thresholds live in one `Config` dataclass for tuning without touching logic.

**Why Geofence Breach is a rule, not left to the ML** — see §6. It is deterministic (far from site = misuse/theft), high-value, and the data has a clean gap (3 km → 200 km) so the threshold is unambiguous. Making it a rule also gives it an actionable, explainable label instead of a generic "ML anomaly."

---

## 6. Isolation Forest — Why & How

### Why Isolation Forest (vs alternatives)?

| Candidate | Verdict |
|---|---|
| **Isolation Forest** ✅ | **Chosen.** Isolates points by random axis-aligned splits; anomalies need *fewer* splits → short path length → high score. Purpose-built for unsupervised anomaly detection, near-linear O(n·t·log ψ), scales to fleet data, robust in modest dimensions, **no labels required** (our data has none), returns a continuous score for ranking/UI. |
| One-Class SVM | O(n²–n³), kernel/ν sensitive — impractical to retrain on streaming fleet data. |
| Local Outlier Factor | Density-based, no natural inductive step to score a *new* single record without refit → bad API fit. |
| DBSCAN | Clustering, not scoring; `eps` extremely sensitive; no per-record score. |
| Autoencoder / deep | Overkill for 11 features / 473 rows; needs more data + tuning; less explainable; heavier to serve. |
| Supervised classifier | No trustworthy labels — discovery is the whole point. |

Isolation Forest is the standard, production-proven choice for this shape: **unlabeled, tabular, low-dimensional, needs a rankable score and cheap single-record inference.**

### Parameter justification

| Param | Value | Justification |
|---|---|---|
| `n_estimators` | **200** | Enough trees for a stable score; still sub-second on 473×11. |
| `contamination` | **0.05** | Key precision lever. Rules already own ~9–10 % (underutilized + unassigned + geofence); the forest is scoped *lower* to surface a **small set of genuinely novel** telemetry outliers, not to relearn the rules. Exposed in `Config`. |
| `max_samples` | **"auto"** (256) | Sub-sampling is core to the algorithm — sharpens isolation of anomalies and speeds training. |
| `random_state` | **42** | Reproducible for demo/grading. |
| `n_jobs` | **-1** | Trees are embarrassingly parallel. |

### A real limitation we engineered around

With 11 features, Isolation Forest **dilutes single-feature extremes**: the 1774 km GPS record scored as *Normal* because its other 10 features sit in dense regions and the forest averages across trees/features. Two responses, both applied:
1. **Deterministic geofence rule** owns the far-from-site cases (clean, explainable) — the primary fix.
2. The forest still independently flags **multi-feature** oddities it's good at — e.g. **EQX0036/EQX0040**: max engine hours (13.7) *plus* vibration ~16 mm/s *plus* fuel ratio ~2.4 → surfaced as `ML Detected Anomaly`, which no rule describes.

This division of labour is the whole point of the hybrid: rules for sharp single-signal thresholds, forest for subtle multi-signal combinations.

We expose `anomaly_score = -decision_function(X)` (higher = more anomalous) so the UI can **rank** by severity.

---

## 7. Fusion Logic

```
if rule fired            -> use the rule reason      (deterministic, explainable — wins)
elif iforest == Anomaly  -> "ML Detected Anomaly"    (novel / statistical outlier)
else                     -> "Normal"
```

Rules win ties (actionable reason + trusted); the forest is the safety net. Also emits `is_anomaly` (0/1) for filtering/metrics.

---

## 8. Output

`rental_tracking_results.csv` = **original dataset** + appended columns:

| Column | Meaning |
|---|---|
| `site_assigned`, `operator_assigned`, `utilization` | engineered features (kept for transparency) |
| `iforest_prediction` | `Anomaly` / `Normal` (ML view) |
| `anomaly_score` | continuous severity (higher = worse) — for ranking |
| `rule_based_detection` | human-readable rule reason, or `Normal` |
| `final_prediction` | fused label (rule reason, `ML Detected Anomaly`, or `Normal`) |
| `is_anomaly` | 1/0 convenience flag |

**Measured result:** 66 / 473 anomalies (14.0 %) — Underutilized 35 · **Geofence Breach 14** · **ML Detected Anomaly 11** · No-Site+No-Operator 6.

---

## 9. Validation Approach (no ground-truth labels)

1. **Rule ↔ ML agreement** — overlap confirms the forest learned a sensible notion of "unusual."
2. **Manual review of top-`anomaly_score`** records — the ML-only flags (high vibration + fuel drift) are inspected and make physical sense.
3. **Synthetic edge cases** (API smoke test) — rough-usage, underutilized+unassigned, high-telemetry, and clean-normal inputs each produce the expected label.
4. **Threshold sensitivity** — sweep `contamination` / rule thresholds; all centralized in `Config`.

---

## 10. Backend Integration (Flask / FastAPI)

API-ready by construction:

- Scaler + model persisted as **one artifact** (`anomaly_model.joblib`); the fitted feature list is stored on the estimator so inference always uses the exact same columns in order.
- `score_records(records: list[dict])` takes raw records and returns JSON-ready dicts.

```python
# app.py (FastAPI)
from fastapi import FastAPI
from pipeline import score_records

app = FastAPI()

@app.post("/score")
def score(records: list[dict]):
    return score_records(records)   # -> [{equipment_id, final_prediction, anomaly_score, ...}]
```

Retraining is a scheduled batch job (`run_batch`) that re-persists the artifact; the API always loads the latest.

---

## 11. Project Structure & How to Run

```
Caterpillar Hackathon/
├── plan.md                          ← this document
├── pipeline.py                      ← modular production pipeline (main deliverable)
├── requirements.txt
├── rental_tracking_dataset.csv      ← input (global dataset)
├── rental_tracking_results.csv      ← generated output
└── anomaly_model.joblib             ← persisted scaler+model artifact
```

```bash
pip install -r requirements.txt
python pipeline.py --input rental_tracking_dataset.csv --output rental_tracking_results.csv
```

`pipeline.py` modules: `load_data` · `engineer_features` · `rule_based_detection` · `build_model`/`train` · `_predict_frame` · `combine_predictions` · `run_batch` (batch) · `score_records` (API). Every stage is a pure, testable function; all thresholds/hyper-parameters/column names live in the `Config` dataclass, and telemetry features are auto-detected so the same code runs on other exports.

---

## 12. Future Enhancements

- **Per-type / per-phase baselines** — model utilization & fuel norms per equipment class and project phase for finer anomalies.
- **Temporal drift** — trend vibration / fuel efficiency across a machine's rentals to catch degradation early (predictive maintenance).
- **Feedback loop** — capture ops confirmations to graduate toward semi-supervised detection.
- **Dashboard** — rank by `anomaly_score`, map GPS breaches, drill into reasons, export work orders.
- **Real-time alerting** — push high-score anomalies and geofence breaches to the fleet team live.
