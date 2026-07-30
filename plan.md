# Business Advisor — Implementation Plan

**Module:** `advisor` · **Status:** proposed · **Author:** TeamCalibrate
**Scope:** Backend rules engine + REST API + Next.js page, built entirely on data already in the database.

---

## 1. Objective

Turn the metrics the platform already computes — utilization, engine/idle hours, fuel efficiency, demand forecasts, overdue risk, GPS positions, CO₂ — into a ranked list of **actions a fleet manager can take this week**, each carrying:

1. **A recommendation** — a specific verb on a specific asset (e.g. "Move `{equipmentType}` `{equipmentId}` from `{fromSiteId}` `{fromCity}` to `{toSiteId}` `{toCity}`", with every field filled from the database at request time).
2. **A reason** — the metrics that triggered it, quoted with their real values.
3. **An estimated business impact** — ₹ net savings, utilization delta, CO₂ delta, idle hours recovered.
4. **The supporting data** — the exact rentals, windows, formulas, and constants used, so any number on screen can be traced back to rows in the `rentals` table.

**Hard constraint:** no new data sources. Every input comes from `equipment`, `sites`, `operators`, `rentals`, `alerts`, `anomalies`, or from the existing SciPy engines in `backend/ml/`.

> **How to read the numbers in this plan.** A few sections (§3.3–3.4, §15) quote specific figures — e.g. "site utilization ranges 59.0–84.7%", "4 of 7 transfer candidates clear the distance/net filter" — computed by running the design's formulas once against the current `rental_tracking_dataset.csv`. Their only job is to justify *why* a threshold or design choice was made (why P75-relative rather than `> 90%`, why a distance cap exists at all). **None of these figures, equipment IDs, or site names are to be hardcoded into the implementation.** The engine takes no fixture data and recognizes no specific machine or site — every number it produces must come from a live query against whatever rentals exist in the database at request time, computed through the formulas in §7–§8. The only literal constants that belong in code are the tunable assumptions in Phase 0 of §11 (cost-per-km, diesel price, percentile cutoffs, etc.) — never a specific outcome like "EQX0028 → S002" or "₹2,57,885". Sections §5 and §10 use symbolic placeholders (`EQX0xxx`, `S0xx`, `X%`, `₹Y`) rather than real figures for exactly this reason.

---

## 2. What already exists (inventory)

Everything the advisor needs is already in the codebase. Nothing below has to be built.

| Capability | Where | What the advisor takes from it |
|---|---|---|
| Per-rental usage, cost, fuel, CO₂, GPS | [schema.prisma](backend/prisma/schema.prisma) `Rental` (473 rows, 150 machines, 21 sites) | The single source of truth for every metric |
| Site coordinates, project type/phase | `Site` model | Transfer distance, project-context grouping |
| Idle-cost formula | [analytics.py:70-72](backend/routers/analytics.py#L70-L72) | `dailyRate × rentalDays × (1 − util/100)` — reused verbatim so the advisor's ₹ agrees with the Analytics page |
| Demand forecast per site | [demand_forecaster.py](backend/ml/demand_forecaster.py) `fit_site` / `predict` / `find_similar_sites` | Next-week demand vs. historical average → the "demand is rising" trigger |
| Overdue risk per active rental | [overdue_predictor.py](backend/ml/overdue_predictor.py) `predict_risk` | Expected-penalty recommendations |
| Anomaly severity + features | [anomaly_detector.py](backend/ml/anomaly_detector.py) | Chronic idle, fuel theft, rough usage as recommendation triggers |
| Fleet CO₂ + idle waste | [carbon.py](backend/routers/carbon.py) | CO₂ impact estimates, consistent with the Carbon page |
| Haversine distance | [geo.py:6](backend/utils/geo.py#L6) | Transfer distance between sites |
| Business constants | [config.py:23-25](backend/config.py#L23-L25) | `CO2_FACTOR`, `OVERDUE_PENALTY_MULTIPLIER`, `CAR_TRIP_CO2_KG` |
| Graceful-degradation AI pattern | [gemini_client.py](backend/ai/gemini_client.py) | Optional prose polish, never the source of a number |

---

## 3. Design decisions

These are the choices that shape the module. Each one is a decision a reviewer could reasonably challenge, so the rationale is stated.

### 3.1 Numbers come from deterministic rules; the LLM only rewrites prose

Every ₹, %, and kg is computed in Python from database rows. Gemini is offered as an **optional** `?explain=true` pass that rewrites an already-computed recommendation into friendlier prose, capped and with a deterministic fallback — exactly the pattern [anomaly.py:69-71](backend/routers/anomaly.py#L69-L71) already uses. A recommendation must never contain a number the LLM invented.

**Why:** the deliverable is "fully explainable." An LLM-authored figure cannot be traced to a row.

### 3.2 The window is anchored to a data clock, not `datetime.now()`

The dataset's checkouts run **2025-01-16 → 2025-07-14**, and expected returns extend to 2025-09-03. A naive `datetime.now() - timedelta(days=90)` filter returns **zero rows** and the whole module renders empty.

The advisor therefore computes `as_of = max(checkoutDate)` across all rentals and windows backwards from there. Every response echoes the window it used.

**Adaptive widening:** live checkouts created through `POST /api/checkout` use the real wall clock, which would yank `as_of` forward to today and leave a 90-day window containing one rental. So the window widens stepwise — `90d → 180d → 365d → all` — until it holds at least `MIN_WINDOW_RENTALS = 40` rentals. The chosen window and its rental count ship in `evidence.window`, so a thin sample is visible rather than silent.

### 3.3 Thresholds are relative to the fleet, with absolute floors

The worked example in the brief describes a site at 94% utilization. **No site in this dataset is at 94%** — over a 90-day window, site utilization ranges from 59.0% (S014 Indore) to 84.7% (S006 Pune), with quartiles P25 = 65.4%, P50 = 72.9%, P75 = 76.9%. Hard-coding `utilization > 90` produces a permanently empty page.

Triggers therefore use **fleet percentiles** (a site is "hot" at ≥ P75 of site utilizations; a unit is "underused" at ≤ P25 of unit utilizations) **plus** an absolute gap requirement (`receiver_util − donor_util ≥ MIN_UTIL_GAP_PCT`, default 12) so nothing fires on a fleet that is already balanced. Percentiles adapt as the fleet changes; the gap floor prevents noise.

### 3.4 Transfers are costed against distance, and most fail that test

Sites in this dataset are **120–2,506 km apart (median 1,086 km)**. A recommendation to truck an excavator 1,900 km to save ₹66,000 of rental is worse than doing nothing. The transfer generator therefore deducts a low-bed haulage cost and rejects any transfer whose **net** is not positive.

Validated against the real data — every donor unit below unit-P25 utilization paired with every "hot" (≥ site-P75) receiver that already runs its equipment type, 7 candidate pairs in total — this is what separates good advice from noise:

```
EQX0028 Crane      S003 Bengaluru    (61.3%) → S002 Chennai      (77.4%)    290 km  net +₹2,57,885  ✓ clears
EQX0107 Excavator  S013 Nagpur        (1.9%) → S012 Lucknow      (81.6%)    661 km  net +₹1,45,975  ✓ clears
EQX0047 Bulldozer  S019 Chandigarh   (57.8%) → S013 Nagpur       (77.2%)  1,091 km  net +₹1,03,832  ✓ clears
EQX0107 Excavator  S013 Nagpur        (1.9%) → S019 Chandigarh   (78.2%)  1,091 km  net    +₹33,832  ✓ clears
EQX0047 Bulldozer  S019 Chandigarh   (57.8%) → S002 Chennai      (77.4%)  1,995 km  net     −₹8,558  ✗ rejected (cap)
EQX0028 Crane      S003 Bengaluru    (61.3%) → S012 Lucknow      (81.6%)  1,582 km  net    −₹19,368  ✗ rejected (cap + net)
EQX0087 Compactor  S015 Kochi        (64.5%) → S012 Lucknow      (81.6%)  1,944 km  net   −₹1,23,957  ✗ rejected (cap + net)
```

Four of the seven candidate pairs clear (net positive **and** within the 1,200 km cap); the other three fail on distance, on net cost, or both — the 1,200 km `MAX_TRANSFER_KM` cap and the net-positive requirement are two independent filters, and either one alone would have let through at least one bad recommendation here.

When no transfer clears the bar for a hot site, the engine emits an **add-capacity** recommendation for that site instead. The two rules are complements, not duplicates.

### 3.5 No schema change; recommendations are computed per request

The advisor writes nothing. It mirrors `/api/analytics/overdue-risk` and `/api/carbon/*`, which recompute on every call. With 473 rentals the full pass is a single `find_many` plus in-memory aggregation — a few milliseconds.

**Why not persist:** persisting means a Prisma migration, a `deployed` production database, and staleness handling, all for a v1 whose output changes the moment a machine is checked in. Accept/dismiss tracking (mirroring `Anomaly.isAcknowledged`) is listed in §12 as the natural follow-up when it is actually needed.

### 3.6 The engine is a pure function of dicts

`ml/business_advisor.py` accepts `list[dict]` in `rental_to_dict` shape and returns plain dicts, with no Prisma or FastAPI import — identical to the other three `ml/` modules. The router does all I/O.

**Why:** it makes the entire engine unit-testable without a database, which is the only way the ₹ formulas get real test coverage.

---

## 4. Files

```
backend/
├── config.py                        MODIFY  + advisor business constants
├── main.py                          MODIFY  + include advisor router
├── ml/
│   └── business_advisor.py          NEW     engine: context, generators, scoring
├── utils/
│   └── economics.py                 NEW     ₹ / CO₂ / utilization impact helpers
├── routers/
│   └── advisor.py                   NEW     GET /api/advisor/*
├── ai/
│   └── gemini_client.py             MODIFY  + narrate_recommendation()
└── tests/
    ├── conftest.py                  NEW     synthetic fleet fixtures
    ├── test_economics.py            NEW     formula unit tests
    └── test_business_advisor.py     NEW     generator + ranking tests

frontend/
├── app/advisor/page.tsx             NEW     Business Advisor page
├── components/advisor/
│   ├── recommendation-card.tsx      NEW     one recommendation
│   ├── impact-summary.tsx           NEW     KPI row
│   └── evidence-panel.tsx           NEW     collapsible "show the data"
├── components/layout/sidebar.tsx    MODIFY  + nav entry
└── lib/api.ts                       MODIFY  + Recommendation / AdvisorSummary types

openapi.yaml                         MODIFY  + 3 paths, 4 schemas
README.md                            MODIFY  + feature section
SYSTEM_DESIGN.md                     MODIFY  + module section
```

---

## 5. The recommendation contract

One shape for all recommendation types. The frontend renders any recommendation without knowing its family. Every field below is symbolic (`EQX0xxx`, `S0xx`, `X%`, `₹Y`) — the point of this section is the **shape** every generator must produce, computed fresh from live data on every request; it is not a value to reproduce.

```jsonc
{
  "id": "rebalance:EQX0xxx:S0aa:S0bb",           // stable, derived from content — safe as a React key
  "type": "rebalance_transfer",                  // see §7 for the eight families
  "priority": "high",                            // high | medium | low
  "score": 84.2,                                 // 0-100 ranking score, §8

  "title": "Move <EquipmentType> <equipmentId> from <fromSiteId> <fromCity> to <toSiteId> <toCity>",
  "reason": "<toSiteId> <toCity> is running at X% average utilization — in the top quartile of all sites — while <equipmentId> has averaged only Y% at <fromSiteId> <fromCity> over the last <windowDays> days.",

  "action": {
    "verb": "transfer",                          // transfer | add | recall | deploy | service | schedule | escalate
    "equipmentId": "EQX0xxx",
    "equipmentType": "<EquipmentType>",
    "fromSiteId": "S0aa",
    "toSiteId": "S0bb",
    "distanceKm": 0.0                            // haversine(fromSite, toSite), computed at request time
  },

  "impact": {
    "netSavingsInr": 0,                          // = sum(savingsBreakdown[].amountInr)
    "savingsBreakdown": [                        // always sums to netSavingsInr
      { "label": "Avoided <N>-day <type> hire at <toSiteId>", "amountInr":  0 },
      { "label": "Haulage <distanceKm> km + mobilisation",    "amountInr":  0 }
    ],
    "utilizationDeltaPct": 0.0,
    "co2ReductionKg": 0.0,
    "idleHoursRecoveredPerDay": 0.0
  },

  "evidence": {
    "window": { "asOf": "<max checkoutDate in DB>", "days": 90, "rentalCount": 0, "widened": false },
    "metrics": [
      { "label": "<toSiteId> avg utilization (all types)", "value": 0.0, "unit": "%",     "source": "/api/analytics/usage?siteId=S0bb&period=90d" },
      { "label": "<toSiteId> <type> rentals in window",    "value": 0,   "unit": "count", "source": "/api/analytics/usage?siteId=S0bb&period=90d" },
      { "label": "<equipmentId> avg utilization",          "value": 0.0, "unit": "%",     "source": "/api/equipment/EQX0xxx" },
      { "label": "Site separation",                        "value": 0.0, "unit": "km",    "source": "haversine(S0aa, S0bb)" }
    ],
    "rentalIds": ["<every rental id behind the aggregates above>"],
    "formula": "net = avoided_hire − haulage;  avoided_hire = daily_rate × median_rental_days_for_type_at_site",
    "assumptions": ["transferCostPerKmInr: <config>", "transferMobilisationInr: <config>", "truckCo2KgPerKm: <config>"]
  },

  "confidence": 0.0,
  "confidenceBasis": "<plain-language note on sample size / forecast availability / window widening>",
  "generatedBy": "rule:rebalance_transfer@v1"
}
```

One rule this shape must satisfy, proven on real data during design (see §3.4, §15): the `reason` text must never assert a figure that the evidence doesn't support. When a candidate's demand forecast is thin or contradicts the utilization-based trigger, the honest move is to omit it from `reason` — not to smooth it over — and to let `confidence`/`confidenceBasis` reflect the thin sample instead. §3.4 documents a concrete case that surfaced this exact failure mode during design; it is why the forecast is corroborating evidence in R1, never a gate (§7).

**Contract rules, enforced by tests:**
- `savingsBreakdown` amounts sum to `netSavingsInr` (positive = saving, negative = cost).
- Every value quoted in `reason` also appears in `evidence.metrics`.
- `evidence.rentalIds` is never empty.
- A recommendation with `netSavingsInr <= 0` is never returned.

---

## 6. Fleet context (built once per request)

`FleetContext` is assembled once and shared by every generator, so all recommendations in a response agree on the same window and the same fleet averages.

```
as_of                    max(checkoutDate) over all rentals
window_days              requested, then widened until rentalCount >= 40
rentals_in_window        list[dict]  (rental_to_dict shape)
fleet                    avg/median utilization, engine h/day, idle h/day, fuel ratio, CO₂ per engine hour
unit_util_quartiles      P25 / P50 / P75 across rentals in window
site_util_quartiles      P25 / P50 / P75 across site averages
sites[site_id]           city, projectType, projectPhase, lat/lng,
                         rentalCount, avgUtilization, avgEngineHours, avgIdleHours,
                         machineCount, byType{type: {count, medianRentalDays, avgUtilization}},
                         totalCo2Kg, forecast{avgWeeklyDemand, nextWeekDemand, deltaPct, rSquared}
active_rentals           status in (rented, overdue), with overdue risk attached
available_equipment      equipment.currentStatus == "available"  (≈125 machines in the seeded data)
distance_km(a, b)        memoised haversine over the 21 sites (210 pairs, computed once)
```

Forecast integration: `DemandForecaster().fit_site(site_rentals)` then `.predict(fit, horizon_weeks=2)`.
`deltaPct = (nextWeekDemand − avgWeeklyDemand) / avgWeeklyDemand × 100`, and `rSquared` flows straight into the confidence score. Sites with `fit is None` (fewer than 5 rentals) get `forecast: None` and are excluded from demand-driven triggers rather than being given a fabricated trend.

---

## 7. The eight recommendation families

Each generator is a pure function `generate_x(ctx) -> list[dict]`.

### R1 · `rebalance_transfer` — move an underused machine to a busy site

- **Trigger:** receiver site utilization ≥ site-P75; donor unit utilization ≤ unit-P25; `receiver_util − donor_util ≥ MIN_UTIL_GAP_PCT`; receiver already runs that equipment type; `distance ≤ MAX_TRANSFER_KM`; net savings > 0.
  Current site utilization is the load-bearing signal — it is directly observed, not modeled. A rising `forecast.deltaPct` (when the site has enough rentals to fit one) is appended to `reason` and folded into `confidence` as *corroborating* evidence, never as a gate: a site can legitimately be hot on utilization while its short-history forecast is flat or even declining, and gating on both would silently drop every genuinely overloaded site that lacks enough history for a trend. (§3.4 records a real case from the seed data where exactly this happened — one input to this design decision, not a rule the engine special-cases.)
- **₹:** `avoided_hire = donor.dailyRateInr × median_rental_days_for_that_type_at_receiver`
  `haulage = distance_km × TRANSFER_COST_PER_KM_INR + TRANSFER_MOBILISATION_INR`
  `net = avoided_hire − haulage`
- **Utilization Δ:** `receiver_avg_util − donor_util` (the uplift the machine itself experiences).
- **CO₂:** `donor_idle_co2 − distance_km × TRUCK_CO2_KG_PER_KM`, where `donor_idle_co2 = co2EmissionKg × (1 − util/100)` — the same idle-waste definition as [carbon.py:98-100](backend/routers/carbon.py#L98-L100).
- **Design validation:** §3.4 reruns this exact trigger and cost model against the seed dataset and reports how many of the candidate pairs it finds actually clear the net-positive and distance-cap filters — evidence that the two filters are both load-bearing, not a spec for the engine to reproduce.

### R2 · `add_capacity` — allocate another machine to an overloaded site

- **Trigger:** `forecast.deltaPct ≥ 10` with `r_squared ≥ 0.3` (a genuine, reasonably-fit rising trend — the primary signal here, unlike R1) **and** `avgEngineHours ≥ 8.0` across ≥ 2 machines of that type at the site **and** no R1 transfer cleared for it.
- **Reason template:** *"`{n}` `{equipmentType}`s at `{siteId}` `{city}` are averaging `{avgEngineHours}` engine hours/day; the demand curve (R² `{rSquared}`) predicts a `{deltaPct}`% rise next week."* — every `{}` filled from `ctx` at request time, never from a stored example.
- **₹:** avoided delay cost + avoided emergency-hire premium: `median_daily_rate_for_type × forecast_shortfall_days × EMERGENCY_HIRE_PREMIUM`.
- **Impact:** `workloadReductionPct = 1/(n+1)` expressed as a percentage — with 3 machines sharing the load, a fourth cuts per-machine hours ~25%.
- Emitted as a **procurement/allocation** action with no `equipmentId`, since the machine does not exist in the fleet yet.

### R3 · `deploy_yard_stock` — use an owned idle machine instead of renting

- **Trigger:** hot site needs type T; `available_equipment` contains a unit of type T (≈125 machines sit at `currentStatus == "available"` after seeding); distance-costed net > 0.
- **This is the "prevent unnecessary rental" rule** and it outranks R2 whenever a yard unit exists — owning beats hiring.
- **₹:** `market_daily_rate_for_type × expected_days − haulage`.
- Ranked above R2 for the same site; R2 only fires when R3 finds nothing.

### R4 · `recall_idle` — end a rental that is burning money

- **Trigger:** active rental with utilization ≤ 25% **or** (`engineHours < 1.5` **and** `idleHours > 8`) — the `chronic_idle` rule from [anomaly_detector.py:156](backend/ml/anomaly_detector.py#L156) — **and** no receiver site found by R1.
- **₹:** `dailyRateInr × remaining_days × (1 − util/100)` — the existing idle-cost formula, projected over `expected_return − as_of`.
- **CO₂:** `co2EmissionKg × (1 − util/100)`.
- **Design validation:** §15 records the single worst utilization figure found in the seed dataset at design time — a real rental at ~2% utilization while overdue — as evidence this trigger threshold is reachable, not idealized. The engine has no knowledge of which machine that was; it recomputes the same comparison against whatever is in the database.

### R5 · `reduce_idle` — operational fix, machine stays put

- **Trigger:** site `avgIdleHours ≥ fleet_avg_idle × 1.4` while `avgEngineHours ≥ 5` (working hard *and* idling — a scheduling problem, not a deployment problem).
- **Action:** engine-off policy / shift re-sequencing at that site.
- **₹:** `excess_idle_hours × fuel_rate_at_idle × DIESEL_PRICE_INR_PER_LITRE`, where idle burn is taken as 30% of `fuelRateLphActual`.
- **CO₂:** `litres_saved × CO2_FACTOR` (already in config, §2).

### R6 · `service_inefficient_unit` — fuel burn well above OEM

- **Trigger:** `fuelEfficiencyRatio > 1.8` — the same threshold as [analytics.py:105](backend/routers/analytics.py#L105) and the `rough_usage` anomaly rule, so the Advisor, Analytics, and Anomalies pages flag the identical set of machines.
- **₹:** `(actual_lph − oem_lph) × engineHours × rentalDays × DIESEL_PRICE_INR_PER_LITRE − SERVICE_COST_INR`.
- **CO₂:** `excess_litres × 2.68`.

### R7 · `prevent_overdue_penalty` — chase a return before it costs money

- **Trigger:** `OverduePredictor.predict_risk()` returns `risk_pct ≥ 60` for an active rental (reused directly, not reimplemented).
- **₹:** `risk_pct/100 × expected_overdue_days × dailyRateInr × OVERDUE_PENALTY_MULTIPLIER`, where `expected_overdue_days` is the median `overdueDays` among historical `returned_late` rentals of that equipment type.
- **Reason:** passes through the predictor's own `contributing_factors`, so the explanation is the model's, not a paraphrase.

### R8 · `investigate_deviation` — machine is not where it should be

- **Trigger:** active rental with `gpsDeviationKm > 50` (the `gps_mismatch` threshold from [anomaly_detector.py:195](backend/ml/anomaly_detector.py#L195)).
- **₹:** conservative — recovery/idle exposure only, `dailyRateInr × remaining_days × 0.5`, flagged `confidence ≤ 0.4` because a deviation is a signal to check, not a proven loss.

---

## 8. Scoring, ranking, deduplication

```
impact_score      = min(100, net_savings_inr / TARGET_SAVINGS_INR × 100)   # TARGET = 200_000
urgency           = { rebalance_transfer 0.9, deploy_yard_stock 0.9, recall_idle 1.0,
                      prevent_overdue_penalty 0.95, add_capacity 0.7,
                      service_inefficient_unit 0.6, reduce_idle 0.5, investigate_deviation 0.8 }

confidence        = clamp(0.2, 0.95,
                      0.4 × sample_factor      # min(1, n_rentals_behind_evidence / 15)
                    + 0.3 × forecast_factor    # fit.r_squared, or 0.5 when no forecast is used
                    + 0.3 × recency_factor)    # 1.0 unwidened window, 0.6 widened once, 0.3 twice+

score             = round(0.55 × impact_score + 0.25 × urgency × 100 + 0.20 × confidence × 100, 1)
priority          = high if score >= 70 else medium if score >= 45 else low
```

**Deduplication.** One machine can trigger R1, R4, and R8 at once. After scoring, group by `equipmentId` and keep the highest-scoring recommendation, listing the suppressed ones under `alsoFlagged: ["chronic idle", "GPS deviation"]` — the manager sees one action, not three competing ones, but no signal is hidden. Site-scoped recommendations (R2, R5) are deduplicated on `siteId` instead.

**Ordering:** score descending, then `netSavingsInr` descending as the tie-break.

---

## 9. API

All three endpoints follow the existing router conventions — `APIRouter(prefix=..., tags=...)`, `Query(...)` validation, `HTTPException` with a human-readable `detail`, plain-dict responses.

```
GET /api/advisor/recommendations
    ?siteId=S0xx            optional — recommendations touching this site (as source or target)
    &type=rebalance_transfer optional — one of the eight families
    &period=90d             default 90d, same grammar as /api/analytics/usage (30d | 12w | all)
    &minImpactInr=0         default 0
    &limit=20               1..50, default 20
    &explain=false          true → Gemini rewrites `reason` for the top 5, with fallback

    422  unknown `type` or malformed `period`
    200  {
           "asOf": "<max checkoutDate in DB, ISO date>",
           "window": { "days": 90, "rentalCount": "<int>", "widened": false },
           "totals": { "netSavingsInr": "<sum over recommendations>", "co2ReductionKg": "<sum>",
                       "recommendationCount": "<int>", "byPriority": {"high":"<int>","medium":"<int>","low":"<int>"} },
           "assumptions": { "transferCostPerKmInr": "<config>", "dieselPriceInrPerLitre": "<config>", ... },
           "recommendations": [ /* §5 objects, computed live */ ]
         }

GET /api/advisor/summary
    → headline figures + the top 3 recommendations, for the dashboard strip.
      Cheap enough to call alongside /api/dashboard/summary.

GET /api/advisor/recommendations/{recommendation_id}
    → one recommendation with full evidence (recomputes the set and selects by id).
    404 if the id no longer resolves — ids are content-derived, so a returned machine
        legitimately makes its recommendation disappear. The 404 detail says so.
```

Wire into [main.py:47-56](backend/main.py#L47-L56) with `app.include_router(advisor.router)`.

---

## 10. Frontend

**Route:** `/advisor`, added to `NAV_ITEMS` in [sidebar.tsx:7-16](frontend/components/layout/sidebar.tsx#L7-L16) after Forecast, icon `lightbulb`. Note that the mobile bottom bar renders `NAV_ITEMS.slice(0, 5)` — Advisor will not appear there unless the slice is widened or the item is promoted; promoting it above Alerts is the recommended call, since it is the module judges are asked to look at.

**Page layout** (matches the existing terminal-industrial styling — `bg-card border border-border`, `label-caps`, `data-mono`, `PanelHeader`, `formatINR`). Every value below is a placeholder bound to a live API field, not a fixed figure to render:

```
Business Advisor                                    [All Sites ▾] [All Types ▾]
Data-driven actions ranked by business impact.        as of {asOf} · {window.days}d · {window.rentalCount} rentals

┌ TOTAL OPPORTUNITY ┐ ┌ CO₂ AVOIDABLE  ┐ ┌ HIGH PRIORITY  ┐ ┌ ACTIONS        ┐
│ {formatINR(totals.  │ │ {totals.       │ │ {totals.by     │ │ {totals.       │
│  netSavingsInr)}    │ │  co2ReductionKg}│ │  Priority.high}│ │  recommendation│
│                     │ │  kg            │ │                │ │  Count}        │
└───────────────────┘ └────────────────┘ └────────────────┘ └────────────────┘

┌───────────────────────────────────────────────────────────────────┐
│ {priority}   {type label}                    {impact.netSavingsInr│
│                                                        formatted} │
│ {title}                                                          │
│                                                                   │
│ {reason}                                                          │
│                                                                   │
│ {impact.utilizationDeltaPct}   {impact.co2ReductionKg}            │
│ {impact.idleHoursRecoveredPerDay}                                 │
│ ▸ Supporting data ({evidence.metrics.length} metrics ·            │
│   {evidence.rentalIds.length} rentals · confidence {confidence})  │
└───────────────────────────────────────────────────────────────────┘
```

This card renders identically for any of the eight recommendation families — the layout binds to the §5 contract fields, not to any specific recommendation's content.

**Components**

- `recommendation-card.tsx` — priority chip (reuse `SEVERITY_STYLES` mapping: high→`sev-high`, medium→`sev-medium`, low→`sev-low`), title, reason, impact strip, evidence disclosure. Type-agnostic: renders whatever `action.verb` and `impact` keys are present.
- `impact-summary.tsx` — the KPI row, built on the existing `KpiTile` from [shared.tsx:6](frontend/components/shared.tsx#L6).
- `evidence-panel.tsx` — native `<details>`; a metrics table, the formula, the assumptions, and the rental ids linked to `/equipment/{id}`. This is the component that proves explainability, so it renders every field rather than a curated subset.

**Data fetching:** client component with `useState`/`useEffect`, `get<AdvisorResponse>("/api/advisor/recommendations?...")`, `LoadingPanel` while pending and `ErrorPanel` on failure — the same shape as [analytics/page.tsx:45-65](frontend/app/analytics/page.tsx#L45-L65).

**Note on Next.js:** this repo runs **Next 16.2.12 / React 19.2.4**, and [AGENTS.md](frontend/AGENTS.md) warns that its conventions differ from older releases. Check `node_modules/next/dist/docs/` before writing the page rather than relying on Next 14 App Router habits.

**`lib/api.ts` additions:** `RecommendationAction`, `RecommendationImpact`, `RecommendationEvidence`, `Recommendation`, `AdvisorResponse`, `AdvisorSummary` — interfaces mirroring §5 exactly, placed alongside the existing response types.

---

## 11. Implementation phases

Ordered so each phase ends at a verifiable checkpoint.

| # | Phase | Work | Done when |
|---|---|---|---|
| 0 | Constants | `config.py`: `TRANSFER_COST_PER_KM_INR=90`, `TRANSFER_MOBILISATION_INR=15000`, `TRUCK_CO2_KG_PER_KM=0.9`, `DIESEL_PRICE_INR_PER_LITRE=95`, `SERVICE_COST_INR=25000`, `EMERGENCY_HIRE_PREMIUM=1.35`, `MAX_TRANSFER_KM=1200`, `MIN_UTIL_GAP_PCT=12`, `MIN_WINDOW_RENTALS=40`, `TARGET_SAVINGS_INR=200000` — each with a one-line comment on where the figure comes from | Constants land next to the existing `CO2_FACTOR` block with sourced comments |
| 1 | Economics | `utils/economics.py`: `idle_cost_inr`, `avoided_hire_inr`, `haulage_cost_inr`, `idle_co2_kg`, `transport_co2_kg`, `excess_fuel_litres`, `expected_penalty_inr`. Pure, typed, no imports beyond `config` | `pytest tests/test_economics.py` green |
| 2 | Context | `ml/business_advisor.py`: `build_context(rentals, equipment, sites)` incl. adaptive window, quartiles, per-site aggregates, memoised distances, forecast wiring | Context over the seeded 473 rows reproduces the site table in §3.3 |
| 3 | Generators R1–R4 | The four highest-value families | Running the engine against the seeded database reproduces the same clear/reject split documented in §3.4 (same candidate count, same pass/fail per candidate — the ₹ figures will match to the rupee since the formulas are identical, but nothing in the engine should reference §3.4's numbers directly) |
| 4 | Generators R5–R8 | Remaining four | Every family emits at least one recommendation on the seeded data |
| 5 | Score + dedupe | `score_and_rank()` | No duplicate `equipmentId` in output; `alsoFlagged` populated |
| 6 | Router | `routers/advisor.py`, three endpoints, register in `main.py` | `curl localhost:8000/api/advisor/recommendations` returns ranked JSON; `/docs` shows the routes |
| 7 | AI polish | `narrate_recommendation()` in `gemini_client.py`, `?explain=true`, cap at 5, deterministic fallback | Works identically with and without `GEMINI_API_KEY` |
| 8 | Frontend | Page, three components, sidebar entry, api types | `npm run build` clean; page renders against the deployed backend |
| 9 | Docs | `openapi.yaml` (3 paths + 4 schemas), `README.md`, `SYSTEM_DESIGN.md` | `openapi.yaml` matches the live `/openapi.json` for the new routes |

Phases 0–5 are backend-only and testable without a database. Phase 6 is the first that needs Neon.

---

## 12. Testing

There is no `backend/tests/` directory today; this module introduces one. Add `pytest>=8` and `pytest-asyncio>=0.24` to `requirements.txt`.

**`tests/conftest.py`** — hand-built fleet fixtures in `rental_to_dict` shape:
- `balanced_fleet` — every site near 72% utilization. **Must produce zero recommendations.** This is the most important test in the suite: an advisor that always finds something to say is not measuring anything.
- `imbalanced_fleet` — one hot site, one cold donor, 300 km apart.
- `distant_fleet` — same imbalance at 2,000 km. **Must reject the transfer and emit `add_capacity` instead.**
- `thin_fleet` — 6 rentals. **Must widen the window and mark `widened: true` with reduced confidence.**

**`tests/test_economics.py`** — each formula against hand-computed values; sign conventions (costs negative in `savingsBreakdown`); zero/None guards (`gpsDeviationKm` is nullable, `site` is nullable for ghost machines, `utilizationPct` can be 0).

**`tests/test_business_advisor.py`**
- Per generator: fires on its trigger fixture, stays silent on `balanced_fleet`.
- Contract invariants across all output: breakdown sums to net; every `reason` number appears in `evidence.metrics`; `rentalIds` non-empty; no `netSavingsInr <= 0`; ids unique and stable across two identical runs.
- Ranking: known-impact fixtures come back in the expected order.
- Dedupe: a machine triggering three families yields one recommendation with two entries in `alsoFlagged`.
- Determinism: two calls on the same input produce byte-identical JSON (no `datetime.now()` leaking into the engine — a regression guard for §3.2).

**Manual verification against the seeded database** (record in the PR):
1. `GET /api/advisor/recommendations` — spot-check that the transfer and recall_idle recommendations it returns match the clear/reject split and the worst-case utilization figure independently derived in §3.4 and §15 (same source data, same formulas, so the numbers should agree — this is a cross-check, not a fixture to code against).
2. Cross-check every ₹ on the page against `/api/analytics/usage`, `/api/carbon/wastage`, and `/api/analytics/overdue-risk` — the shared formulas must agree to the rupee.
3. `?explain=true` with and without `GEMINI_API_KEY`; confirm the numbers are byte-identical in both runs and only prose differs.

---

## 13. Edge cases

| Case | Confirmed present in current seed data | Handling |
|---|---|---|
| Rentals with no site (ghost machines) | yes — a handful of rows have an empty `site_id`, including some active rentals | Excluded from site aggregates and from transfers; still eligible for R4/R8. Must not crash the site lookup when `siteId` is `None` |
| Site with too few rentals to fit a trend | yes — several sites have only 1 rental in a 90d window | `fit_site` returns `None`; site is excluded from demand-driven triggers, never given a fabricated trend |
| `gpsDeviationKm` null | Ghost machines | Treated as absent, not 0 — R8 skips rather than reporting "0 km deviation" |
| No recommendations at all | Balanced fleet | `200` with an empty list and a totals block of zeros; the UI shows "Fleet is well balanced — no actions above the impact threshold", not an error |
| All transfers fail on distance | Plausible given this fleet's site spread | R2 `add_capacity` covers the hot site so it is never left without advice |
| Live checkout drags `as_of` to today | After any `POST /api/checkout` | Adaptive widening (§3.2); `widened: true` surfaces in the UI |
| Zero/near-zero utilization or engine hours | yes — at least one active rental sits near 0% utilization | `max(x, epsilon)` guards throughout `economics.py`, mirroring the `max(len(...), 1)` idiom already used in [carbon.py](backend/routers/carbon.py) |
| Duplicate rentals per machine | yes — machines can appear in many rentals over time | Aggregate per machine before comparing; never treat two rentals of one machine as two machines |

---

## 14. Out of scope for v1

- **Persisting recommendations** with accept/dismiss/snooze state (would mirror `Anomaly.isAcknowledged`, needs a Prisma migration).
- **Multi-machine transfer plans** — v1 recommends one move at a time; a global assignment optimiser (Hungarian / min-cost flow over sites × machines) is the natural v2.
- **Operator-level recommendations** (reassignment by operator performance) — the data supports it, but it is a people-management decision rather than a fleet one.
- **Writing back to `alerts`** — an advisor recommendation is not an alert; conflating them would pollute the alert digest.
- **Real transport quotes / actual diesel price feeds** — these would be new data sources, which the brief excludes. Constants are declared in every response's `assumptions` block so a reviewer can see exactly what was assumed and swap the figure.

---

## 15. Verified data facts underpinning this plan

> These facts are a **design log**, not a spec — they explain why §3–§8 made the choices they did (window size, percentile thresholds, the distance cap). The values will drift the moment the dataset changes (new seed, new checkouts, a reset database), so none of them should end up as a literal in `ml/business_advisor.py`, `utils/economics.py`, or the frontend. If a fact below is needed at runtime, it must be recomputed from live data, not copied from here.

Established by direct inspection of `rental_tracking_dataset.csv` (473 rows) while writing this plan:

- **Date range:** checkouts 2025-01-16 → 2025-07-14; expected returns to 2025-09-03. The system clock is more than a year ahead of the data — hence §3.2.
- **Window sizes from `as_of`:** 14d → 17 rentals / 12 sites; 30d → 28 / 15; 60d → 78 / 18; **90d → 135 / 20**. 90 days is the smallest window with usable per-site coverage, so it is the default.
- **Site utilization (90d):** 59.0% (S014 Indore) → 84.7% (S006 Pune); quartiles 65.4 / 72.9 / 76.9. No site approaches 90% — hence §3.3.
- **Unit utilization (90d):** quartiles 66.0 / 74.4 / 82.4.
- **Active rentals:** 25 (21 `rented`, 4 `overdue`). Lowest is EQX0107 at **1.9%** utilization while overdue at ₹10,500/day.
- **Fleet status after seeding:** ~125 machines `available`, 21 `rented`, 4 `overdue` — a deep yard pool, which makes R3 `deploy_yard_stock` a high-yield rule.
- **Site separation:** 120 km min, 1,086 km median, 2,506 km max across 21 sites — transfers must be distance-costed, hence §3.4.
- **Equipment mix:** Excavator 111, Loader 80, Bulldozer 76, Backhoe Loader 62, Compactor 50, Crane 39, Grader 33, Dump Truck 22.
- **Project types:** 11 distinct across 21 sites (Highway Construction ×3, Metro Rail ×2, …); phases Earthwork 9, Structural 5, Foundation 5, Finishing 1.
