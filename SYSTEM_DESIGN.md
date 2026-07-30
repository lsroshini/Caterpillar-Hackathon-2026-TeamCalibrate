# Smart Rental Tracking System — System Design Document

**Team:** [Your Team Name]  
**Hackathon:** Smart Asset Rental Tracking  
**Tech Stack:** Python (FastAPI) · Next.js 14 · shadcn/ui · Neon PostgreSQL · Prisma ORM · SciPy  
**Dataset:** `rental_tracking_dataset.csv` — 473 rows × 35 columns  

---

## 1. Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────┐
│                        CLIENT (Browser)                            │
│                                                                    │
│  Next.js 14 (App Router) + shadcn/ui + Tailwind CSS + Recharts    │
│                                                                    │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌─────────┐ │
│  │Dashboard │ │Check-in/ │ │ Usage    │ │ Alerts   │ │ Carbon  │ │
│  │  + Map   │ │Check-out │ │Analytics │ │  Center  │ │ Tracker │ │
│  └────┬─────┘ └────┬─────┘ └────┬─────┘ └────┬─────┘ └────┬────┘ │
│       │             │            │             │            │      │
└───────┼─────────────┼────────────┼─────────────┼────────────┼──────┘
        │             │            │             │            │
        ▼             ▼            ▼             ▼            ▼
┌─────────────────────────────────────────────────────────────────────┐
│                     NEXT.JS API ROUTES (BFF)                       │
│                  /api/dashboard, /api/equipment, etc.              │
│              Proxies requests to Python backend                    │
└────────────────────────────┬────────────────────────────────────────┘
                             │ HTTP (JSON)
                             ▼
┌─────────────────────────────────────────────────────────────────────┐
│                     PYTHON BACKEND (FastAPI)                       │
│                                                                    │
│  ┌───────────────┐  ┌───────────────┐  ┌───────────────────────┐  │
│  │  REST API     │  │  ML Engine    │  │  AI Integration       │  │
│  │  /equipment   │  │  (SciPy)      │  │  (Claude API)         │  │
│  │  /assignments │  │               │  │                       │  │
│  │  /alerts      │  │  • Anomaly    │  │  • NL Search          │  │
│  │  /analytics   │  │    Detection  │  │  • Cost Explanation   │  │
│  │  /forecast    │  │  • Demand     │  │  • Anomaly Narration  │  │
│  │  /carbon      │  │    Forecast   │  │  • Alert Digest       │  │
│  │  /search      │  │  • Overdue    │  │                       │  │
│  │               │  │    Prediction │  │                       │  │
│  └───────┬───────┘  └───────┬───────┘  └───────────┬───────────┘  │
│          │                  │                       │              │
└──────────┼──────────────────┼───────────────────────┼──────────────┘
           │                  │                       │
           ▼                  ▼                       ▼
┌─────────────────────────┐         ┌────────────────────────────┐
│     NEON PostgreSQL     │         │      Claude API            │
│     (via Prisma ORM)    │         │  claude-sonnet-4-6         │
│                         │         │  Anthropic Messages API    │
│  Tables:                │         └────────────────────────────┘
│  • equipment            │
│  • sites                │
│  • operators            │
│  • rentals              │
│  • usage_logs           │
│  • alerts               │
│  • anomalies            │
│  • carbon_metrics       │
└─────────────────────────┘
```

### Request flow

1. User interacts with Next.js frontend (dashboard click, search query, checkout form)
2. Next.js API route forwards the request to the Python backend
3. FastAPI handles business logic, queries Neon via Prisma, runs ML models if needed
4. For AI features, FastAPI calls Claude API with structured prompts and data context
5. Response flows back through the same chain to the browser

### Why this split?

The Next.js API routes act as a Backend-for-Frontend (BFF) — they handle auth, session management, and response shaping for the UI. The Python backend owns all data logic and ML computation. This split means the frontend team and backend team can work in parallel during the hackathon, connected only by a REST contract.

---

## 2. Tech Stack Justification

| Layer | Choice | Why |
|-------|--------|-----|
| **Frontend** | Next.js 14 (App Router) | Server components for initial dashboard load speed; App Router for clean `/dashboard`, `/equipment/[id]`, `/checkout` routing; built-in API routes as BFF |
| **UI Library** | shadcn/ui + Tailwind | Pre-built, accessible components (DataTable, Card, Badge, Dialog, Sheet, Tabs, Toast) that look professional out of the box. Not a dependency — components are copied into the project, so full control |
| **Charts** | Recharts | React-native charting. AreaChart for time-series, BarChart for comparisons, PieChart for fleet composition, ScatterChart for anomaly plots. Works seamlessly with shadcn's color tokens |
| **Map** | Leaflet.js (react-leaflet) | Free, no API key needed. Marker clustering for 150+ machines. Custom markers for status colors. Polylines for GPS deviation visualization |
| **Backend** | FastAPI (Python) | Async by default, auto-generates OpenAPI docs, direct access to SciPy/NumPy ecosystem without IPC overhead. Fastest Python framework for REST APIs |
| **ORM** | Prisma | Type-safe queries, auto-generated client, visual schema editor. Neon has first-class Prisma support with connection pooling via `@prisma/adapter-neon` |
| **Database** | Neon PostgreSQL | Serverless Postgres — zero provisioning, auto-scaling, generous free tier (3GB). Branch-based dev workflow. Native connection pooling |
| **ML** | SciPy + NumPy | `scipy.stats.zscore` for multivariate anomaly detection, `scipy.optimize.curve_fit` for demand curve fitting, `scipy.signal.savgol_filter` for telemetry smoothing, `scipy.stats.linregress` for trend estimation. Lightweight — no heavy ML framework install needed |
| **AI** | Claude API (Sonnet 4.6) | Natural language search parsing, anomaly narration, cost explanation generation. One API, three features |

---

## 3. Database Schema (Prisma + Neon)

The single CSV is denormalized for portability. In Neon, we normalize it into proper relational tables. Prisma schema:

```prisma
// schema.prisma

generator client {
  provider = "prisma-client-py"
}

datasource db {
  provider  = "postgresql"
  url       = env("DATABASE_URL")
  directUrl = env("DIRECT_URL")
}

// ───────────────────────────────────────
// MASTER DATA
// ───────────────────────────────────────

model Equipment {
  id              String   @id                    // EQX0001
  type            String                          // Excavator, Crane, etc.
  model           String                          // CAT 320, Komatsu PC200
  dailyRateInr    Int      @map("daily_rate_inr")
  oemFuelRateLph  Float    @map("oem_fuel_rate_lph")
  currentStatus   String   @default("available") @map("current_status")
  
  rentals         Rental[]
  anomalies       Anomaly[]
  
  @@map("equipment")
}

model Site {
  id            String  @id                       // S001
  city          String
  projectType   String  @map("project_type")      // Highway Construction, Metro Rail
  projectPhase  String  @map("project_phase")     // Earthwork, Foundation, etc.
  latitude      Float
  longitude     Float
  
  rentals       Rental[]
  
  @@map("sites")
}

model Operator {
  id        String  @id                           // OP001
  name      String  @default("Unknown")
  isActive  Boolean @default(true) @map("is_active")
  
  rentals   Rental[]
  
  @@map("operators")
}

// ───────────────────────────────────────
// TRANSACTIONAL DATA
// ───────────────────────────────────────

model Rental {
  id                  String    @id @default(cuid())
  
  equipmentId         String    @map("equipment_id")
  equipment           Equipment @relation(fields: [equipmentId], references: [id])
  
  siteId              String?   @map("site_id")         // nullable for ghost machines
  site                Site?     @relation(fields: [siteId], references: [id])
  
  operatorId          String?   @map("operator_id")     // nullable for unassigned
  operator            Operator? @relation(fields: [operatorId], references: [id])
  
  operatorAssigned    Boolean   @default(true) @map("operator_assigned")
  checkoutDate        DateTime  @map("checkout_date")
  expectedReturnDate  DateTime  @map("expected_return_date")
  actualReturnDate    DateTime? @map("actual_return_date")   // null if still out
  rentalDays          Int       @map("rental_days")
  status              String                                  // returned, returned_late, rented, overdue
  checkoutMethod      String    @map("checkout_method")       // RFID, QR_Scan, Manual_Entry
  
  // Usage metrics (daily averages for this rental period)
  engineHoursPerDay         Float   @map("engine_hours_per_day")
  idleHoursPerDay           Float   @map("idle_hours_per_day")
  utilizationPct            Float   @map("utilization_pct")
  fuelConsumedPerDayLiters  Float   @map("fuel_consumed_per_day_liters")
  fuelConsumedTotalLiters   Float   @map("fuel_consumed_total_liters")
  fuelRateLphActual         Float   @map("fuel_rate_lph_actual")
  fuelEfficiencyRatio       Float   @map("fuel_efficiency_ratio")
  
  // Cost
  dailyRateInr        Int     @map("daily_rate_inr")
  totalCostInr        Int     @map("total_cost_inr")
  overdueDays         Int     @default(0) @map("overdue_days")
  overduePenaltyInr   Int     @default(0) @map("overdue_penalty_inr")
  
  // Carbon footprint
  co2EmissionKg       Float   @map("co2_emission_kg")
  co2PerEngineHourKg  Float   @map("co2_per_engine_hour_kg")
  
  // Geospatial
  gpsLatitude         Float   @map("gps_latitude")
  gpsLongitude        Float   @map("gps_longitude")
  gpsDeviationKm      Float?  @map("gps_deviation_km")       // null for ghost machines
  
  // Machine health
  vibrationAvgMms     Float   @map("vibration_avg_mms")
  
  alerts              Alert[]
  
  @@index([equipmentId])
  @@index([siteId])
  @@index([status])
  @@index([checkoutDate])
  @@map("rentals")
}

// ───────────────────────────────────────
// DERIVED / ANALYTICS
// ───────────────────────────────────────

model Alert {
  id            String   @id @default(cuid())
  
  rentalId      String   @map("rental_id")
  rental        Rental   @relation(fields: [rentalId], references: [id])
  
  alertType     String   @map("alert_type")       // return_reminder, return_due, overdue, anomaly
  severity      String                             // low, medium, high, critical
  message       String
  triggerDate   DateTime @map("trigger_date")
  isResolved    Boolean  @default(false) @map("is_resolved")
  resolvedDate  DateTime? @map("resolved_date")
  
  @@index([alertType])
  @@index([severity])
  @@index([isResolved])
  @@map("alerts")
}

model Anomaly {
  id              String   @id @default(cuid())
  
  equipmentId     String   @map("equipment_id")
  equipment       Equipment @relation(fields: [equipmentId], references: [id])
  
  anomalyType     String   @map("anomaly_type")    // chronic_idle, rough_usage, ghost_machine, fuel_theft, gps_mismatch
  severity        Float                              // z-score or composite severity
  description     String                             // AI-generated plain-English explanation
  detectedAt      DateTime @default(now()) @map("detected_at")
  isAcknowledged  Boolean  @default(false) @map("is_acknowledged")
  
  // Feature snapshot at detection time
  featuresJson    String   @map("features_json")    // JSON blob of the feature values that triggered detection
  
  @@index([anomalyType])
  @@index([equipmentId])
  @@map("anomalies")
}
```

### Seeding strategy

At application startup or via a seed script, the CSV is parsed and split into normalized tables:

```python
# seed.py — pseudocode
import csv
from prisma import Prisma

async def seed():
    db = Prisma()
    await db.connect()
    
    with open("rental_tracking_dataset.csv") as f:
        rows = list(csv.DictReader(f))
    
    # 1. Extract unique equipment
    equipment = {}
    for r in rows:
        eid = r["equipment_id"]
        if eid not in equipment:
            equipment[eid] = {
                "id": eid,
                "type": r["equipment_type"],
                "model": r["model"],
                "dailyRateInr": int(r["daily_rate_inr"]),
                "oemFuelRateLph": float(r["oem_fuel_rate_lph"]),
            }
    await db.equipment.create_many(data=list(equipment.values()))
    
    # 2. Extract unique sites (skip empty site_id)
    sites = {}
    for r in rows:
        sid = r["site_id"]
        if sid and sid not in sites:
            sites[sid] = {
                "id": sid,
                "city": r["site_city"],
                "projectType": r["project_type"],
                "projectPhase": r["project_phase"],
                "latitude": float(r["site_latitude"]),
                "longitude": float(r["site_longitude"]),
            }
    await db.site.create_many(data=list(sites.values()))
    
    # 3. Extract unique operators (skip empty)
    operators = set()
    for r in rows:
        if r["operator_id"]:
            operators.add(r["operator_id"])
    await db.operator.create_many(
        data=[{"id": oid} for oid in operators]
    )
    
    # 4. Insert rentals (every CSV row = one rental)
    for r in rows:
        await db.rental.create(data={
            "equipmentId": r["equipment_id"],
            "siteId": r["site_id"] or None,
            "operatorId": r["operator_id"] or None,
            "operatorAssigned": r["operator_assigned"] == "True",
            "checkoutDate": r["checkout_date"],
            "expectedReturnDate": r["expected_return_date"],
            "actualReturnDate": r["actual_return_date"] or None,
            "rentalDays": int(r["rental_days"]),
            "status": r["status"],
            "checkoutMethod": r["checkout_method"],
            "engineHoursPerDay": float(r["engine_hours_per_day"]),
            "idleHoursPerDay": float(r["idle_hours_per_day"]),
            "utilizationPct": float(r["utilization_pct"]),
            # ... all 35 columns mapped
        })
```

### Neon-specific optimizations

```sql
-- Compound index for the dashboard's primary query (active rentals)
CREATE INDEX idx_rentals_status_date ON rentals(status, checkout_date DESC);

-- For overdue alert scanning
CREATE INDEX idx_rentals_overdue ON rentals(expected_return_date)
  WHERE actual_return_date IS NULL AND status IN ('rented', 'overdue');

-- For demand forecasting grouping
CREATE INDEX idx_rentals_site_type ON rentals(site_id, equipment_id, checkout_date);

-- For geospatial anomaly queries
CREATE INDEX idx_rentals_gps_deviation ON rentals(gps_deviation_km DESC NULLS LAST)
  WHERE gps_deviation_km > 50;
```

---

## 4. Python Backend (FastAPI)

### Project structure

```
backend/
├── main.py                    # FastAPI app, CORS, startup events
├── config.py                  # Env vars, Neon connection string, Claude API key
├── db.py                      # Prisma client initialization
├── seed.py                    # CSV → Neon seeder
│
├── routers/
│   ├── dashboard.py           # GET /api/dashboard/summary, /api/dashboard/map
│   ├── equipment.py           # GET /api/equipment, GET /api/equipment/{id}
│   ├── checkout.py            # POST /api/checkout, POST /api/checkin
│   ├── analytics.py           # GET /api/analytics/usage, /api/analytics/fuel
│   ├── alerts.py              # GET /api/alerts, POST /api/alerts/{id}/resolve
│   ├── forecast.py            # GET /api/forecast/{site_id}
│   ├── anomaly.py             # GET /api/anomalies, POST /api/anomalies/detect
│   ├── carbon.py              # GET /api/carbon/summary, /api/carbon/by-site
│   └── search.py              # POST /api/search (NL query → SQL)
│
├── ml/
│   ├── anomaly_detector.py    # SciPy-based multivariate anomaly detection
│   ├── demand_forecaster.py   # SciPy curve fitting for demand prediction
│   └── overdue_predictor.py   # Logistic regression for overdue risk scoring
│
├── ai/
│   └── claude_client.py       # Claude API integration (search, explain, narrate)
│
└── utils/
    ├── carbon.py              # CO₂ calculation helpers
    └── geo.py                 # Haversine distance, GPS validation
```

### Key API endpoints

```
DASHBOARD
  GET  /api/dashboard/summary
       → { totalEquipment, activeRentals, overdueCount, totalCO2Tonnes,
           overduesPenaltyTotal, avgUtilization, alertsUnresolved }

  GET  /api/dashboard/map
       → [{ equipmentId, type, status, gpsLat, gpsLng, siteLat, siteLng,
            deviationKm, siteCity }]

EQUIPMENT
  GET  /api/equipment?status=rented&type=Excavator&page=1
       → Paginated equipment list with filters

  GET  /api/equipment/{id}
       → Full equipment detail + rental history + anomaly flags

CHECK-IN / CHECK-OUT
  POST /api/checkout
       Body: { equipmentId, siteId, operatorId, method: "RFID"|"QR"|"Manual",
               expectedReturnDate }
       → Creates rental record, updates equipment status, returns assignment

  POST /api/checkin
       Body: { rentalId, returnCondition, actualFuelLevel }
       → Closes rental, computes overdue if any, updates equipment status

USAGE ANALYTICS
  GET  /api/analytics/usage?siteId=S003&period=30d
       → { avgEngineHrs, avgIdleHrs, avgUtilization, fuelConsumedTotal,
           topIdlers: [...], topPerformers: [...] }

  GET  /api/analytics/fuel?equipmentId=EQX0001
       → { actualRate, oemRate, efficiencyRatio, anomalyFlag }

ALERTS
  GET  /api/alerts?severity=high&resolved=false&page=1
       → Paginated alert list

  GET  /api/alerts/digest
       → AI-generated grouped summary of today's alerts (via Claude)

  POST /api/alerts/{id}/resolve
       → Marks alert as resolved

DEMAND FORECASTING
  GET  /api/forecast/{site_id}?equipmentType=Excavator&horizon=30
       → { predictions: [{ date, predictedDemand, confidence }],
           similarSites: [...], seasonalPattern: [...] }

ANOMALY DETECTION
  POST /api/anomalies/detect
       → Runs SciPy detection across all active rentals, stores results
       → Returns [{ equipmentId, anomalyType, severity, description }]

  GET  /api/anomalies?type=chronic_idle&acknowledged=false
       → List of detected anomalies with AI-generated descriptions

CARBON FOOTPRINT
  GET  /api/carbon/summary
       → { totalCO2Tonnes, avgCO2PerRental, totalFuelLiters,
           co2ByType: [...], greenFleetScore }

  GET  /api/carbon/by-site
       → [{ siteId, city, totalCO2, avgIntensity, rentalCount }]

  GET  /api/carbon/wastage
       → { idleEmissionsKg, equivalentCarTrips, potentialSavingsKg }

NATURAL LANGUAGE SEARCH
  POST /api/search
       Body: { query: "excavators idle for more than 5 days" }
       → Claude parses into structured filter → SQL query → results
```

### Startup flow

```python
# main.py
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from db import prisma
from ml.anomaly_detector import AnomalyDetector

detector = AnomalyDetector()

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    await prisma.connect()
    
    # Pre-compute anomaly scores on startup
    rentals = await prisma.rental.find_many()
    detector.fit(rentals)
    
    yield
    
    # Shutdown
    await prisma.disconnect()

app = FastAPI(title="Smart Rental Tracker", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)
```

---

## 5. ML Engine (SciPy)

### 5.1 Anomaly Detection — `ml/anomaly_detector.py`

**Method:** Multivariate Z-score using `scipy.stats.zscore` across 6 feature dimensions, combined with rule-based detection for domain-specific anomalies.

**Why SciPy over sklearn Isolation Forest:** Z-score detection is interpretable — when a judge asks "why was this flagged?", we can say "its fuel efficiency ratio is 3.2 standard deviations above the fleet mean." Isolation Forest gives an opaque score. For a hackathon demo, interpretability wins.

```python
# ml/anomaly_detector.py

import numpy as np
from scipy import stats
from scipy.spatial.distance import mahalanobis
from typing import List, Dict

class AnomalyDetector:
    """
    Multi-method anomaly detection for rental equipment.
    
    Method 1: Multivariate z-score (statistical outliers)
    Method 2: Rule-based domain detection (business logic)
    Method 3: Mahalanobis distance (correlated feature outliers)
    
    Results are merged and deduplicated by equipment_id.
    """
    
    # Features used for statistical detection
    FEATURES = [
        "utilization_pct",
        "fuel_efficiency_ratio",
        "idle_hours_per_day",
        "engine_hours_per_day",
        "vibration_avg_mms",
        "gps_deviation_km",
    ]
    
    Z_THRESHOLD = 2.5          # Flag if any feature > 2.5 std devs from mean
    MAHAL_THRESHOLD = 3.0      # Mahalanobis distance threshold
    
    def __init__(self):
        self.feature_matrix = None
        self.mean = None
        self.cov_inv = None
        self.fitted = False
    
    def fit(self, rentals: List[Dict]):
        """
        Fit on historical rental data to establish baselines.
        Called once at startup with all rental records.
        """
        # Build feature matrix (N x 6)
        rows = []
        self.rental_ids = []
        
        for r in rentals:
            # Skip ghost machines for baseline (they are anomalies by definition)
            if not r.get("operator_assigned", True):
                continue
            
            gps_dev = r.get("gps_deviation_km")
            if gps_dev is None or gps_dev == "":
                gps_dev = 0.0
            
            rows.append([
                float(r["utilization_pct"]),
                float(r["fuel_efficiency_ratio"]),
                float(r["idle_hours_per_day"]),
                float(r["engine_hours_per_day"]),
                float(r["vibration_avg_mms"]),
                float(gps_dev),
            ])
            self.rental_ids.append(r.get("id") or r.get("equipment_id"))
        
        self.feature_matrix = np.array(rows)
        self.mean = np.mean(self.feature_matrix, axis=0)
        
        # Covariance matrix for Mahalanobis distance
        cov = np.cov(self.feature_matrix.T)
        try:
            self.cov_inv = np.linalg.inv(cov)
        except np.linalg.LinAlgError:
            self.cov_inv = np.linalg.pinv(cov)  # fallback for singular matrix
        
        self.fitted = True
    
    def detect(self, rentals: List[Dict]) -> List[Dict]:
        """
        Run all detection methods and return merged anomaly list.
        Each anomaly: { equipment_id, anomaly_type, severity, features, reason }
        """
        anomalies = []
        
        # Method 1: Z-score outliers
        anomalies.extend(self._zscore_detection(rentals))
        
        # Method 2: Rule-based domain checks
        anomalies.extend(self._rule_based_detection(rentals))
        
        # Method 3: Mahalanobis distance (catches correlated outliers)
        if self.fitted:
            anomalies.extend(self._mahalanobis_detection(rentals))
        
        # Deduplicate — keep highest severity per equipment
        seen = {}
        for a in anomalies:
            key = (a["equipment_id"], a["anomaly_type"])
            if key not in seen or a["severity"] > seen[key]["severity"]:
                seen[key] = a
        
        return sorted(seen.values(), key=lambda x: -x["severity"])
    
    def _zscore_detection(self, rentals):
        """Flag rentals where any feature is > Z_THRESHOLD std devs from mean."""
        anomalies = []
        
        feature_values = {f: [] for f in self.FEATURES}
        for r in rentals:
            for f in self.FEATURES:
                val = r.get(f.replace("_", ""))  # handle naming
                if val is not None and val != "":
                    feature_values[f].append(float(val))
        
        # Build matrix for z-score computation
        matrix = []
        valid_rentals = []
        for r in rentals:
            row = []
            skip = False
            for f in self.FEATURES:
                val = r.get(f)
                if val is None or val == "":
                    skip = True
                    break
                row.append(float(val))
            if not skip:
                matrix.append(row)
                valid_rentals.append(r)
        
        if len(matrix) < 3:
            return anomalies
        
        matrix = np.array(matrix)
        z_scores = np.abs(stats.zscore(matrix, axis=0))
        
        for i, r in enumerate(valid_rentals):
            flagged_features = []
            max_z = 0
            for j, f in enumerate(self.FEATURES):
                if z_scores[i][j] > self.Z_THRESHOLD:
                    flagged_features.append((f, z_scores[i][j], matrix[i][j]))
                    max_z = max(max_z, z_scores[i][j])
            
            if flagged_features:
                # Classify anomaly type from flagged features
                anomaly_type = self._classify_anomaly(flagged_features)
                anomalies.append({
                    "equipment_id": r["equipment_id"],
                    "anomaly_type": anomaly_type,
                    "severity": round(float(max_z), 2),
                    "features": {f: {"z_score": round(float(z), 2), "value": float(v)} 
                                 for f, z, v in flagged_features},
                    "reason": f"Statistical outlier: {len(flagged_features)} features exceed {self.Z_THRESHOLD}σ threshold",
                })
        
        return anomalies
    
    def _rule_based_detection(self, rentals):
        """Domain-specific rules from the problem statement."""
        anomalies = []
        
        for r in rentals:
            # Rule 1: Ghost machine (no operator, no site)
            if not r.get("operator_assigned", True):
                anomalies.append({
                    "equipment_id": r["equipment_id"],
                    "anomaly_type": "ghost_machine",
                    "severity": 5.0,    # highest severity
                    "features": {"operator_assigned": False, "site_id": r.get("site_id", "")},
                    "reason": "Machine deployed with no operator and no assigned site",
                })
            
            # Rule 2: Chronic idle
            engine = float(r.get("engine_hours_per_day", 0))
            idle = float(r.get("idle_hours_per_day", 0))
            if engine < 1.5 and idle > 8:
                anomalies.append({
                    "equipment_id": r["equipment_id"],
                    "anomaly_type": "chronic_idle",
                    "severity": round(idle / engine if engine > 0 else 10.0, 2),
                    "features": {"engine_hours": engine, "idle_hours": idle},
                    "reason": f"Engine runs {engine}h/day but idles {idle}h/day — {round((1 - engine/(engine+idle))*100)}% idle time",
                })
            
            # Rule 3: Fuel theft / rough usage
            ratio = float(r.get("fuel_efficiency_ratio", 1.0))
            if ratio > 2.0 and engine < 1.0:
                anomalies.append({
                    "equipment_id": r["equipment_id"],
                    "anomaly_type": "fuel_theft",
                    "severity": round(ratio * 2, 2),
                    "features": {"fuel_efficiency_ratio": ratio, "engine_hours": engine},
                    "reason": f"Fuel consumption {ratio}x above OEM spec with only {engine}h engine time — possible fuel siphoning",
                })
            elif ratio > 1.8:
                anomalies.append({
                    "equipment_id": r["equipment_id"],
                    "anomaly_type": "rough_usage",
                    "severity": round(ratio, 2),
                    "features": {"fuel_efficiency_ratio": ratio, "vibration": float(r.get("vibration_avg_mms", 0))},
                    "reason": f"Fuel consumption {ratio}x above OEM spec — machine being overloaded or misused",
                })
            
            # Rule 4: GPS mismatch
            gps_dev = r.get("gps_deviation_km")
            if gps_dev and gps_dev != "" and float(gps_dev) > 50:
                anomalies.append({
                    "equipment_id": r["equipment_id"],
                    "anomaly_type": "gps_mismatch",
                    "severity": round(float(gps_dev) / 100, 2),
                    "features": {"gps_deviation_km": float(gps_dev), "site_city": r.get("site_city", "")},
                    "reason": f"Machine is {float(gps_dev):.0f}km from its assigned site in {r.get('site_city', 'unknown')}",
                })
            
            # Rule 5: Never returned
            if r.get("status") == "overdue":
                overdue = int(r.get("overdue_days", 0))
                penalty = int(r.get("overdue_penalty_inr", 0))
                anomalies.append({
                    "equipment_id": r["equipment_id"],
                    "anomaly_type": "never_returned",
                    "severity": min(overdue / 5, 10.0),
                    "features": {"overdue_days": overdue, "penalty_inr": penalty},
                    "reason": f"Machine is {overdue} days overdue with ₹{penalty:,} in accumulated penalties",
                })
        
        return anomalies
    
    def _mahalanobis_detection(self, rentals):
        """Catches anomalies where individual features are normal but the combination is unusual."""
        anomalies = []
        
        for r in rentals:
            gps_dev = r.get("gps_deviation_km")
            if gps_dev is None or gps_dev == "":
                gps_dev = 0.0
            
            try:
                point = np.array([
                    float(r["utilization_pct"]),
                    float(r["fuel_efficiency_ratio"]),
                    float(r["idle_hours_per_day"]),
                    float(r["engine_hours_per_day"]),
                    float(r["vibration_avg_mms"]),
                    float(gps_dev),
                ])
                
                dist = mahalanobis(point, self.mean, self.cov_inv)
                
                if dist > self.MAHAL_THRESHOLD:
                    anomalies.append({
                        "equipment_id": r["equipment_id"],
                        "anomaly_type": "multivariate_outlier",
                        "severity": round(float(dist), 2),
                        "features": dict(zip(self.FEATURES, point.tolist())),
                        "reason": f"Mahalanobis distance {dist:.1f} — unusual combination of features even though individual values may seem normal",
                    })
            except (ValueError, KeyError):
                continue
        
        return anomalies
    
    def _classify_anomaly(self, flagged_features):
        """Map flagged feature names to anomaly types."""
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
```

### 5.2 Demand Forecasting — `ml/demand_forecaster.py`

**Method:** SciPy `curve_fit` with a seasonal model, plus cross-site pattern transfer using correlation analysis.

```python
# ml/demand_forecaster.py

import numpy as np
from scipy.optimize import curve_fit
from scipy.stats import pearsonr
from collections import defaultdict
from datetime import datetime, timedelta

class DemandForecaster:
    """
    Predicts future equipment demand per site using:
    1. Historical rental frequency fitted to a seasonal curve
    2. Cross-site pattern transfer (sites with similar project types)
    """
    
    def _seasonal_model(self, t, a, b, c, d):
        """
        y = a * sin(2π * t / 30 + b) + c * t + d
        
        - a: amplitude of monthly seasonality
        - b: phase shift
        - c: linear trend (growing or shrinking demand)
        - d: baseline demand level
        """
        return a * np.sin(2 * np.pi * t / 30 + b) + c * t + d
    
    def fit_site(self, rentals_at_site: list, equipment_type: str = None):
        """
        Fit demand curve for a specific site.
        
        rentals_at_site: list of rental dicts filtered to one site
        equipment_type: optional filter (e.g. only Excavators)
        
        Returns: fitted parameters + R² score
        """
        if equipment_type:
            rentals_at_site = [r for r in rentals_at_site if r["equipment_type"] == equipment_type]
        
        if len(rentals_at_site) < 5:
            return None  # insufficient data
        
        # Count rentals per week
        min_date = min(datetime.strptime(r["checkout_date"], "%Y-%m-%d") for r in rentals_at_site)
        
        weekly_counts = defaultdict(int)
        for r in rentals_at_site:
            d = datetime.strptime(r["checkout_date"], "%Y-%m-%d")
            week_num = (d - min_date).days // 7
            weekly_counts[week_num] += 1
        
        max_week = max(weekly_counts.keys())
        t = np.arange(0, max_week + 1)
        y = np.array([weekly_counts.get(w, 0) for w in t])
        
        # Smooth with moving average before fitting
        if len(y) >= 4:
            kernel = np.ones(4) / 4
            y_smooth = np.convolve(y, kernel, mode='same')
        else:
            y_smooth = y
        
        try:
            popt, pcov = curve_fit(
                self._seasonal_model, t, y_smooth,
                p0=[1, 0, 0.01, np.mean(y_smooth)],
                maxfev=5000
            )
            
            # R² score
            y_pred = self._seasonal_model(t, *popt)
            ss_res = np.sum((y_smooth - y_pred) ** 2)
            ss_tot = np.sum((y_smooth - np.mean(y_smooth)) ** 2)
            r_squared = 1 - (ss_res / ss_tot) if ss_tot > 0 else 0
            
            return {
                "params": popt.tolist(),
                "r_squared": round(r_squared, 3),
                "weeks_of_data": int(max_week + 1),
                "avg_weekly_demand": round(float(np.mean(y)), 2),
            }
        except RuntimeError:
            # curve_fit failed to converge — fall back to linear
            from scipy.stats import linregress
            slope, intercept, r, p, se = linregress(t, y_smooth)
            return {
                "params": [0, 0, slope, intercept],  # no seasonal component
                "r_squared": round(r ** 2, 3),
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
            
            # Confidence decreases with forecast horizon
            confidence = max(0.3, fit_result["r_squared"] * (1 - w * 0.05))
            
            predictions.append({
                "week_offset": w + 1,
                "predicted_demand": round(float(demand), 1),
                "confidence": round(float(confidence), 2),
            })
        
        return predictions
    
    def find_similar_sites(self, target_site_id: str, all_rentals: list, top_n: int = 3):
        """
        Cross-site pattern transfer.
        
        Finds sites with the most similar rental patterns to the target site,
        based on weekly demand correlation. Used when a site has limited history —
        borrow predictions from similar sites.
        """
        # Group rentals by site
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
            if site_id == target_site_id:
                continue
            if len(rentals) < 3:
                continue
            
            # Project type bonus
            type_match = rentals[0].get("project_type", "") == target_type
            
            # Compare weekly demand vectors
            t_counts = self._weekly_vector(target)
            s_counts = self._weekly_vector(rentals)
            
            # Align to same length
            min_len = min(len(t_counts), len(s_counts))
            if min_len < 3:
                continue
            
            corr, p_value = pearsonr(t_counts[:min_len], s_counts[:min_len])
            
            score = (corr + 1) / 2  # normalize to 0-1
            if type_match:
                score = min(1.0, score + 0.2)  # bonus for same project type
            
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
        """Convert rental list to weekly demand counts."""
        min_date = min(datetime.strptime(r["checkout_date"], "%Y-%m-%d") for r in rentals)
        counts = defaultdict(int)
        for r in rentals:
            d = datetime.strptime(r["checkout_date"], "%Y-%m-%d")
            week = (d - min_date).days // 7
            counts[week] += 1
        max_week = max(counts.keys()) if counts else 0
        return [counts.get(w, 0) for w in range(max_week + 1)]
```

### 5.3 Overdue Risk Predictor — `ml/overdue_predictor.py`

**Method:** Logistic curve fitting using `scipy.optimize.curve_fit` on historical overdue rates per operator.

```python
# ml/overdue_predictor.py

import numpy as np
from scipy.stats import norm
from collections import defaultdict

class OverduePredictor:
    """
    Predicts overdue probability for active rentals based on:
    - Operator's historical on-time return rate
    - Equipment type average overdue rate
    - Rental duration (longer = higher risk)
    - Days remaining until expected return
    """
    
    def __init__(self):
        self.operator_rates = {}       # operator_id → overdue probability
        self.type_rates = {}           # equipment_type → overdue probability
        self.duration_risk_factor = 0  # slope of duration vs overdue rate
    
    def fit(self, historical_rentals: list):
        """Learn overdue patterns from completed rentals."""
        # Operator overdue rates
        op_stats = defaultdict(lambda: {"total": 0, "overdue": 0})
        type_stats = defaultdict(lambda: {"total": 0, "overdue": 0})
        durations = []
        overdue_flags = []
        
        for r in historical_rentals:
            if r["status"] not in ("returned", "returned_late"):
                continue
            
            is_late = r["status"] == "returned_late"
            
            if r.get("operator_id"):
                op_stats[r["operator_id"]]["total"] += 1
                if is_late:
                    op_stats[r["operator_id"]]["overdue"] += 1
            
            type_stats[r["equipment_type"]]["total"] += 1
            if is_late:
                type_stats[r["equipment_type"]]["overdue"] += 1
            
            durations.append(r["rental_days"])
            overdue_flags.append(1 if is_late else 0)
        
        # Compute rates
        self.operator_rates = {
            op: s["overdue"] / max(s["total"], 1)
            for op, s in op_stats.items()
        }
        
        self.type_rates = {
            t: s["overdue"] / max(s["total"], 1)
            for t, s in type_stats.items()
        }
        
        # Duration risk: simple correlation
        if durations:
            self.duration_risk_factor = float(np.corrcoef(durations, overdue_flags)[0, 1])
    
    def predict_risk(self, rental: dict) -> dict:
        """
        Returns overdue risk assessment for an active rental.
        
        Output: { risk_pct, risk_level, contributing_factors }
        """
        factors = []
        scores = []
        
        # Factor 1: Operator history
        op_rate = self.operator_rates.get(rental.get("operator_id"), 0.25)
        scores.append(op_rate)
        if op_rate > 0.4:
            factors.append(f"Operator returns late {op_rate*100:.0f}% of the time")
        
        # Factor 2: Equipment type pattern
        type_rate = self.type_rates.get(rental.get("equipment_type"), 0.25)
        scores.append(type_rate)
        if type_rate > 0.3:
            factors.append(f"{rental['equipment_type']}s are returned late {type_rate*100:.0f}% of the time")
        
        # Factor 3: Rental duration
        duration = rental.get("rental_days", 14)
        duration_score = min(1.0, duration / 45)  # longer = riskier
        scores.append(duration_score * 0.5)
        if duration > 30:
            factors.append(f"Long rental ({duration} days) — higher overdue risk")
        
        # Factor 4: No operator assigned
        if not rental.get("operator_assigned", True):
            scores.append(0.8)
            factors.append("No operator assigned — no accountability")
        
        # Weighted average
        risk_pct = round(float(np.mean(scores)) * 100, 1)
        
        if risk_pct > 60:
            level = "high"
        elif risk_pct > 35:
            level = "medium"
        else:
            level = "low"
        
        return {
            "risk_pct": risk_pct,
            "risk_level": level,
            "contributing_factors": factors,
        }
```

---

## 6. AI Integration Layer — `ai/claude_client.py`

Three features, one utility function. Claude API is called from the backend, never from the frontend.

```python
# ai/claude_client.py

import httpx
import json
import os

CLAUDE_API_KEY = os.getenv("ANTHROPIC_API_KEY")
CLAUDE_MODEL = "claude-sonnet-4-6"
API_URL = "https://api.anthropic.com/v1/messages"

async def _call_claude(system_prompt: str, user_message: str, max_tokens: int = 500) -> str:
    """Base Claude API call."""
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(
            API_URL,
            headers={
                "Content-Type": "application/json",
                "x-api-key": CLAUDE_API_KEY,
                "anthropic-version": "2023-06-01",
            },
            json={
                "model": CLAUDE_MODEL,
                "max_tokens": max_tokens,
                "system": system_prompt,
                "messages": [{"role": "user", "content": user_message}],
            },
        )
        data = response.json()
        return data["content"][0]["text"]


# ─── Feature 1: Natural Language Search ───

async def parse_nl_query(query: str) -> dict:
    """
    Converts natural language to structured filter.
    
    Input:  "excavators idle for more than 5 days at Chennai"
    Output: { "equipment_type": "Excavator", "min_idle_hours": 5,
              "site_city": "Chennai", "status": null }
    """
    system = """You are a query parser for a construction equipment rental system.
Convert the user's natural language query into a JSON filter object.

Available filter fields:
- equipment_type: Excavator|Crane|Bulldozer|Grader|Loader|Compactor|Dump Truck|Backhoe Loader
- site_city: city name
- status: returned|returned_late|rented|overdue
- min_engine_hours, max_engine_hours: float
- min_idle_hours, max_idle_hours: float
- min_utilization_pct, max_utilization_pct: float
- min_fuel_efficiency_ratio, max_fuel_efficiency_ratio: float
- min_overdue_days: int
- min_co2_emission_kg, max_co2_emission_kg: float
- operator_assigned: true|false
- min_gps_deviation_km: float
- date_from, date_to: YYYY-MM-DD

Respond ONLY with valid JSON. No explanation, no markdown."""

    result = await _call_claude(system, query, max_tokens=300)
    
    # Clean and parse
    result = result.strip().strip("```json").strip("```").strip()
    return json.loads(result)


# ─── Feature 2: Cost Explanation Cards ───

async def explain_cost(site_summary: dict) -> str:
    """
    Generates a one-liner cost explanation for a site or machine.
    
    Input:  { "site": "Chennai", "total_cost": 420000, "idle_machines": 2,
              "idle_cost": 280000, "overdue_count": 1, "overdue_cost": 45000 }
    Output: "68% of this cost comes from two cranes idle for 9 days each.
             Returning them by Friday saves ₹1,12,000."
    """
    system = """You are a fleet cost analyst. Given rental data for a site, 
write ONE sentence explaining the biggest cost driver and ONE sentence 
suggesting a specific action with the savings amount. Keep it under 40 words 
total. Use ₹ for currency. Be specific — mention machine types and counts."""

    return await _call_claude(system, json.dumps(site_summary), max_tokens=150)


# ─── Feature 3: Anomaly Narration ───

async def narrate_anomaly(anomaly: dict) -> str:
    """
    Turns a technical anomaly detection result into a plain-English explanation.
    
    Input:  { "equipment_id": "EQX0020", "anomaly_type": "chronic_idle",
              "features": { "engine_hours": 1.3, "idle_hours": 11.5,
                            "utilization_pct": 10.2 },
              "reason": "engine <1.5h but idle >8h" }
    Output: "This excavator is running its engine just 1.3 hours a day but 
             sitting idle for 11.5 hours — that's 90% wasted time. At ₹11,000/day, 
             this has cost ₹1,65,000 in unproductive rental over the past 15 days. 
             Consider returning it or reassigning to an active site."
    """
    system = """You are a fleet intelligence assistant. Given anomaly detection data,
write a 2-3 sentence explanation that a non-technical fleet manager would understand.
Include: what's wrong, how much it's costing, and what action to take.
Use ₹ for currency. Be direct and specific."""

    return await _call_claude(system, json.dumps(anomaly), max_tokens=200)


# ─── Feature 4: Alert Digest ───

async def generate_alert_digest(alerts: list) -> str:
    """
    Groups today's alerts by root cause and generates a morning briefing.
    
    Input:  List of alert dicts
    Output: "Today you have 8 alerts across 3 issues: (1) 3 machines at 
             Site S003 Chennai are all underutilized — the site may be between 
             phases. (2) 2 machines due for return tomorrow. (3) EQX0016 is 
             now 34 days overdue with ₹5,10,000 in penalties — escalate to 
             customer NCC Limited."
    """
    system = """You are a fleet operations assistant generating a morning briefing.
Group the alerts by root cause (same site, same issue type, related machines).
Write a concise 3-4 sentence digest. Prioritize by severity.
Mention specific equipment IDs, site names, and ₹ amounts."""

    return await _call_claude(system, json.dumps(alerts[:20]), max_tokens=300)
```

---

## 7. Frontend (Next.js 14 + shadcn/ui)

### App structure

```
frontend/
├── app/
│   ├── layout.tsx                 # Root layout with sidebar navigation
│   ├── page.tsx                   # Dashboard (home page)
│   │
│   ├── equipment/
│   │   ├── page.tsx               # Equipment list with DataTable
│   │   └── [id]/page.tsx          # Equipment detail + rental history
│   │
│   ├── checkout/
│   │   └── page.tsx               # Check-in / Check-out form
│   │
│   ├── analytics/
│   │   ├── page.tsx               # Usage analytics (heatmaps, charts)
│   │   └── carbon/page.tsx        # Carbon footprint tracker
│   │
│   ├── alerts/
│   │   └── page.tsx               # Notification center
│   │
│   ├── forecast/
│   │   └── page.tsx               # Demand forecasting view
│   │
│   ├── anomalies/
│   │   └── page.tsx               # Anomaly detection feed
│   │
│   └── api/                       # BFF routes proxying to Python
│       ├── dashboard/route.ts
│       ├── equipment/route.ts
│       ├── checkout/route.ts
│       ├── alerts/route.ts
│       ├── analytics/route.ts
│       ├── forecast/route.ts
│       ├── anomalies/route.ts
│       ├── carbon/route.ts
│       └── search/route.ts
│
├── components/
│   ├── layout/
│   │   ├── Sidebar.tsx            # Navigation sidebar
│   │   ├── Header.tsx             # Top bar with search + alerts badge
│   │   └── SearchBar.tsx          # NL search input (calls /api/search)
│   │
│   ├── dashboard/
│   │   ├── KpiCards.tsx           # Summary metrics row
│   │   ├── FleetMap.tsx           # Leaflet map with equipment + site pins
│   │   ├── StatusBreakdown.tsx    # Pie chart of fleet status
│   │   ├── OverdueTable.tsx       # Top overdue machines
│   │   └── CostExplainer.tsx      # AI-generated cost insight card
│   │
│   ├── equipment/
│   │   ├── EquipmentTable.tsx     # shadcn DataTable with filters
│   │   ├── EquipmentDetail.tsx    # Detail card with specs + history
│   │   └── RentalTimeline.tsx     # Timeline of past rentals
│   │
│   ├── checkout/
│   │   ├── CheckoutForm.tsx       # RFID/QR/Manual checkout wizard
│   │   ├── CheckinForm.tsx        # Return form with condition assessment
│   │   └── MethodSelector.tsx     # RFID / QR / Manual toggle
│   │
│   ├── analytics/
│   │   ├── UtilizationHeatmap.tsx # Machines × weeks heatmap
│   │   ├── FuelChart.tsx          # Actual vs OEM fuel comparison
│   │   ├── SiteUsageSummary.tsx   # Per-site usage aggregation
│   │   └── IdleTimeChart.tsx      # Engine vs idle time-series
│   │
│   ├── carbon/
│   │   ├── CarbonSummary.tsx      # Total CO₂, trend, green score
│   │   ├── EmissionsBySite.tsx    # Bar chart: CO₂ per site
│   │   ├── EmissionsByType.tsx    # Equipment type comparison
│   │   ├── IdleWaste.tsx          # Wasted emissions from idle machines
│   │   └── GreenFleetScore.tsx    # Composite sustainability metric
│   │
│   ├── alerts/
│   │   ├── AlertFeed.tsx          # Scrollable alert list with severity badges
│   │   ├── AlertDigest.tsx        # AI-generated morning briefing card
│   │   └── OverdueCounter.tsx     # Live penalty accumulation ticker
│   │
│   ├── forecast/
│   │   ├── DemandChart.tsx        # Time-series with prediction bands
│   │   ├── SimilarSites.tsx       # Cross-site pattern matches
│   │   └── ForecastTable.tsx      # Week-by-week predicted demand
│   │
│   └── anomalies/
│       ├── AnomalyFeed.tsx        # Ranked anomaly cards with severity
│       ├── AnomalyDetail.tsx      # Feature breakdown + AI narration
│       ├── AnomalyMap.tsx         # Map view of GPS mismatches
│       └── DeviationLine.tsx      # Site pin ↔ Machine pin connector
│
├── lib/
│   ├── api.ts                     # Fetch wrappers for backend
│   ├── types.ts                   # TypeScript interfaces for all entities
│   └── utils.ts                   # Formatters (₹, dates, %, CO₂)
│
└── public/
    └── markers/                   # Custom map marker icons by status
```

### Key UI components and their shadcn mappings

| Component | shadcn parts | Data source |
|-----------|-------------|-------------|
| **KpiCards** | 4× `Card` with `CardHeader`, `CardContent` | `/api/dashboard/summary` |
| **FleetMap** | Custom (Leaflet) inside a `Card` | `/api/dashboard/map` |
| **EquipmentTable** | `DataTable` + `ColumnDef` + `Badge` for status | `/api/equipment` |
| **CheckoutForm** | `Dialog` + `Form` + `Select` + `DatePicker` + `Button` | `POST /api/checkout` |
| **AlertFeed** | `ScrollArea` + `Card` + `Badge` (severity colors) | `/api/alerts` |
| **DemandChart** | Recharts `AreaChart` + confidence band | `/api/forecast/{site}` |
| **AnomalyFeed** | `Card` + `Accordion` for feature details | `/api/anomalies` |
| **CarbonSummary** | `Card` + Recharts `BarChart` + `PieChart` | `/api/carbon/summary` |
| **SearchBar** | `Input` + `CommandDialog` (shadcn Command) | `POST /api/search` |
| **CostExplainer** | `Alert` component with AI-generated text | `/api/alerts/digest` |

### Dashboard layout (the first screen judges see)

```
┌─────────────────────────────────────────────────────────────────┐
│  🔍 Search: "excavators idle for more than 5 days"       🔔 63 │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐          │
│  │ 150      │ │ 21       │ │ 4        │ │ ₹19.8L   │          │
│  │ Total    │ │ Active   │ │ Overdue  │ │ Penalties │          │
│  │ fleet    │ │ rentals  │ │  ⚠️      │ │ accum.   │          │
│  └──────────┘ └──────────┘ └──────────┘ └──────────┘          │
│                                                                 │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐          │
│  │ 52.3%    │ │ 938.8K L │ │ 2,516 T  │ │ 72       │          │
│  │ Avg util │ │ Fuel     │ │ CO₂      │ │ Green    │          │
│  │          │ │ consumed │ │ emitted  │ │ score    │          │
│  └──────────┘ └──────────┘ └──────────┘ └──────────┘          │
│                                                                 │
│  ┌─────────────────────────────┐ ┌────────────────────────────┐│
│  │                             │ │ AI Insight                 ││
│  │       FLEET MAP             │ │                            ││
│  │   (Leaflet + markers)       │ │ "68% of Chennai's ₹4.2L   ││
│  │                             │ │  cost comes from 2 idle    ││
│  │   🟢 Active  🟡 Idle       │ │  cranes. Returning them    ││
│  │   🔴 Overdue 👻 Ghost      │ │  saves ₹1.1L this week."  ││
│  │                             │ │                            ││
│  │   --- red line = GPS        │ │ ─────────────────────────  ││
│  │       deviation             │ │ Overdue machines    ▼      ││
│  │                             │ │ EQX0016 Loader  34d ₹5.1L ││
│  │                             │ │ EQX0087 Crane   12d ₹6.3L ││
│  └─────────────────────────────┘ └────────────────────────────┘│
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

---

## 8. Carbon Footprint Tracker — Implementation Detail

### Backend endpoint

```python
# routers/carbon.py

from fastapi import APIRouter
from db import prisma

router = APIRouter(prefix="/api/carbon", tags=["carbon"])

CO2_FACTOR = 2.68  # kg CO₂ per liter diesel (IPCC Tier 1)

@router.get("/summary")
async def carbon_summary():
    rentals = await prisma.rental.find_many()
    
    total_co2 = sum(r.co2EmissionKg for r in rentals)
    total_fuel = sum(r.fuelConsumedTotalLiters for r in rentals)
    avg_intensity = total_co2 / max(sum(r.engineHoursPerDay * r.rentalDays for r in rentals), 1)
    
    # Idle waste: CO₂ from machines with utilization < 30%
    idle_rentals = [r for r in rentals if r.utilizationPct < 30]
    idle_co2 = sum(r.co2EmissionKg for r in idle_rentals)
    
    # Green fleet score (0-100)
    avg_util = sum(r.utilizationPct for r in rentals) / max(len(rentals), 1)
    avg_ratio = sum(r.fuelEfficiencyRatio for r in rentals) / max(len(rentals), 1)
    overdue_pct = sum(1 for r in rentals if r.status in ("returned_late", "overdue")) / max(len(rentals), 1)
    green_score = round(
        (avg_util / 100 * 40) +                    # 40% weight: utilization
        (max(0, 2 - avg_ratio) / 2 * 35) +         # 35% weight: fuel efficiency
        ((1 - overdue_pct) * 25),                   # 25% weight: on-time returns
        1
    )
    
    # CO₂ by equipment type
    co2_by_type = {}
    for r in rentals:
        t = r.equipment.type if hasattr(r, 'equipment') else "Unknown"
        co2_by_type[t] = co2_by_type.get(t, 0) + r.co2EmissionKg
    
    # Equivalent car trips (avg car trip Mumbai-Delhi = 1400km ≈ 190kg CO₂)
    car_trip_equivalent = round(total_co2 / 190)
    
    return {
        "total_co2_kg": round(total_co2, 1),
        "total_co2_tonnes": round(total_co2 / 1000, 1),
        "total_fuel_liters": round(total_fuel, 1),
        "avg_co2_per_rental_kg": round(total_co2 / max(len(rentals), 1), 1),
        "avg_co2_per_engine_hour_kg": round(avg_intensity, 2),
        "idle_waste_co2_kg": round(idle_co2, 1),
        "idle_waste_pct": round(idle_co2 / max(total_co2, 1) * 100, 1),
        "green_fleet_score": green_score,
        "car_trip_equivalent": car_trip_equivalent,
        "co2_by_type": co2_by_type,
    }

@router.get("/by-site")
async def carbon_by_site():
    rentals = await prisma.rental.find_many(
        where={"siteId": {"not": None}},
        include={"site": True},
    )
    
    site_data = {}
    for r in rentals:
        sid = r.siteId
        if sid not in site_data:
            site_data[sid] = {
                "site_id": sid,
                "city": r.site.city,
                "project_type": r.site.projectType,
                "total_co2_kg": 0,
                "total_fuel_liters": 0,
                "rental_count": 0,
                "avg_utilization": [],
            }
        site_data[sid]["total_co2_kg"] += r.co2EmissionKg
        site_data[sid]["total_fuel_liters"] += r.fuelConsumedTotalLiters
        site_data[sid]["rental_count"] += 1
        site_data[sid]["avg_utilization"].append(r.utilizationPct)
    
    for s in site_data.values():
        s["avg_utilization"] = round(sum(s["avg_utilization"]) / max(len(s["avg_utilization"]), 1), 1)
        s["co2_per_rental"] = round(s["total_co2_kg"] / max(s["rental_count"], 1), 1)
    
    return sorted(site_data.values(), key=lambda x: -x["total_co2_kg"])
```

### Frontend component

```tsx
// components/carbon/CarbonSummary.tsx — key visual

// Uses shadcn Card + Recharts BarChart
// KPI row: Total CO₂ (tonnes), Green Fleet Score (gauge), Idle Waste %
// Bar chart: CO₂ by equipment type
// Equivalence callout: "Equivalent to X Mumbai-Delhi car trips"
```

### Green Fleet Score formula

```
Green Fleet Score = (utilization_weight × 40) + (fuel_efficiency_weight × 35) + (on_time_weight × 25)

where:
  utilization_weight  = avg_utilization_pct / 100          (0 to 1.0)
  fuel_efficiency_weight = max(0, 2 - avg_fuel_ratio) / 2  (0 to 1.0, penalizes >2x OEM)
  on_time_weight      = 1 - overdue_percentage              (0 to 1.0)

Score range: 0 to 100
  80+ = Excellent (green badge)
  60-79 = Good (amber badge)
  <60 = Needs improvement (red badge)
```

---

## 9. Data Flow Diagrams

### Check-out flow

```
Site Engineer                Next.js                FastAPI              Neon DB
     │                         │                       │                    │
     │  Scans RFID / QR        │                       │                    │
     ├────────────────────────►│                       │                    │
     │                         │  POST /api/checkout   │                    │
     │                         ├──────────────────────►│                    │
     │                         │                       │  Validate machine  │
     │                         │                       │  is available      │
     │                         │                       ├───────────────────►│
     │                         │                       │◄───────────────────┤
     │                         │                       │                    │
     │                         │                       │  Create rental     │
     │                         │                       │  record            │
     │                         │                       ├───────────────────►│
     │                         │                       │                    │
     │                         │                       │  Update equipment  │
     │                         │                       │  status → "rented" │
     │                         │                       ├───────────────────►│
     │                         │                       │                    │
     │                         │                       │  Generate T-3 and  │
     │                         │                       │  T-0 alerts        │
     │                         │                       ├───────────────────►│
     │                         │                       │                    │
     │                         │  { rentalId, status } │                    │
     │                         │◄──────────────────────┤                    │
     │  ✅ Checkout confirmed   │                       │                    │
     │◄────────────────────────┤                       │                    │
```

### Anomaly detection flow

```
Startup / Cron               FastAPI                  SciPy ML              Claude API
     │                         │                        │                      │
     │  Trigger detection      │                        │                      │
     ├────────────────────────►│                        │                      │
     │                         │  Load all rentals      │                      │
     │                         │  from Neon             │                      │
     │                         │                        │                      │
     │                         │  Pass to detector      │                      │
     │                         ├───────────────────────►│                      │
     │                         │                        │                      │
     │                         │                        │  1. Z-score across   │
     │                         │                        │     6 features       │
     │                         │                        │  2. Rule-based       │
     │                         │                        │     domain checks    │
     │                         │                        │  3. Mahalanobis      │
     │                         │                        │     distance         │
     │                         │                        │                      │
     │                         │  Raw anomalies []      │                      │
     │                         │◄───────────────────────┤                      │
     │                         │                        │                      │
     │                         │  For each anomaly:     │                      │
     │                         │  generate explanation  │                      │
     │                         ├──────────────────────────────────────────────►│
     │                         │                        │                      │
     │                         │  "This excavator is    │                      │
     │                         │   running just 1.3h/d  │                      │
     │                         │   but idling 11.5h..." │                      │
     │                         │◄──────────────────────────────────────────────┤
     │                         │                        │                      │
     │                         │  Store in anomalies    │                      │
     │                         │  table with description│                      │
     │                         │                        │                      │
```

---

## 10. Deployment Plan (Hackathon Day)

```
INFRASTRUCTURE (set up first, ~30 min)
├── Neon:     Create database → get connection string → set env vars
├── Vercel:   Deploy Next.js frontend (auto from git push)
├── Render:   Deploy FastAPI backend (free tier, Docker)
└── Seed:     Run seed.py to load CSV into Neon

DEVELOPMENT TIMELINE (remaining ~9 hours)
├── Hours 1-2:  Prisma schema → seed script → verify data in Neon
├── Hours 2-4:  FastAPI endpoints (dashboard, equipment, checkout, alerts)
├── Hours 2-4:  [parallel] Next.js layout, dashboard page, KPI cards, map
├── Hours 4-6:  ML engine (anomaly detector + forecaster in SciPy)
├── Hours 4-6:  [parallel] Analytics pages, carbon tracker, alert feed
├── Hours 6-7:  Claude API integration (search, explain, narrate)
├── Hours 7-8:  Anomaly page, forecast page, GPS deviation map
├── Hours 8-9:  Polish dashboard, fix bugs, prepare demo data state
└── Hour 9-10:  Demo rehearsal — walk through the narrative
```

### Environment variables

```env
# .env (backend)
DATABASE_URL="postgresql://user:pass@ep-xxx.us-east-2.aws.neon.tech/rental_tracker?sslmode=require"
DIRECT_URL="postgresql://user:pass@ep-xxx.us-east-2.aws.neon.tech/rental_tracker?sslmode=require"
ANTHROPIC_API_KEY="sk-ant-..."

# .env.local (frontend)
NEXT_PUBLIC_API_URL="http://localhost:8000"
NEXT_PUBLIC_MAP_CENTER_LAT=20.5937
NEXT_PUBLIC_MAP_CENTER_LNG=78.9629
```

---

## 11. Demo Narrative (Judge-Facing Story)

**Open with the pain (30 sec):**
"A fleet manager has 150 machines across 20 sites. Today, they use spreadsheets. They don't know that 4 machines are overdue costing ₹19.8 lakh, 35 rentals have machines sitting idle burning diesel, and their fleet produced 2,516 tonnes of CO₂ last quarter."

**Dashboard (2 min):**
Show KPI cards → click the map → zoom into a GPS mismatch anomaly (red line between Guwahati and Bhopal) → show the AI cost insight card.

**Check-out flow (1 min):**
Simulate an RFID scan → system pre-fills site and operator → checkout creates alerts automatically.

**Usage analytics (1 min):**
Show the utilization heatmap → zoom into EQX0020 (1.3h engine, 11.5h idle) → show the cost impact.

**Anomaly detection (2 min):**
Show the anomaly feed → click a chronic idle anomaly → show the AI-generated explanation → show the z-score breakdown → show GPS mismatch on the map.

**Demand forecasting (1 min):**
Select a site → show the prediction curve → show similar sites → "Site B in Pune will need 2 excavators in 3 weeks based on Chennai's pattern."

**Carbon footprint tracker (1 min):**
Show total emissions → show by-site breakdown → show idle waste → "Your fleet wasted X kg of CO₂ from idle machines — equivalent to 13,242 car trips from Mumbai to Delhi."

**Close with the value (30 sec):**
"This system identified ₹19.8 lakh in preventable overdue penalties, 35 underutilized machines costing an estimated ₹52 lakh in wasted rental, and 2,516 tonnes of CO₂ — and every insight is explained in plain English by AI."

---

## 12. Business Advisor — `ml/business_advisor.py`

The Business Advisor turns everything the platform already computes — utilization, engine/idle
hours, fuel efficiency, demand forecasts, overdue risk, GPS deviation, CO₂ — into a ranked list
of specific, explainable actions. It introduces no new data sources and no new database tables:
it is a pure rules engine over the same `Rental` / `Equipment` / `Site` rows every other
endpoint already reads, computed fresh on every request exactly like `/api/analytics/overdue-risk`
and `/api/carbon/*`.

### 12.1 Why a rules engine, not a model

Every ₹ figure and every reason sentence has to be traceable to a formula and a set of rental
ids — the deliverable is explainability, and an ML-scored recommendation ("87% confidence this
is worth doing") can't answer "why 87%?" in a way a fleet manager can verify. Gemini is used
only as an optional `?explain=true` rewrite of already-computed prose (mirroring the pattern in
`ai/gemini_client.py`'s other three features) — it is never allowed to introduce a number.

### 12.2 The recommendation contract

Every generator, regardless of family, returns the same shape:

```
{
  id, type, priority, score,
  title, reason,
  action:   { verb, equipmentId, equipmentType, fromSiteId, toSiteId, siteId, distanceKm },
  impact:   { netSavingsInr, savingsBreakdown[], utilizationDeltaPct, co2ReductionKg,
              idleHoursRecoveredPerDay },
  evidence: { window, metrics[], rentalIds[], formula, assumptions },
  confidence, confidenceBasis, alsoFlagged[], generatedBy,
}
```

`impact.savingsBreakdown` always sums to `netSavingsInr`; every figure quoted in `reason` also
appears in `evidence.metrics`; `evidence.rentalIds` is never empty. These are enforced by
`backend/tests/test_business_advisor.py`, not just documented.

### 12.3 Eight recommendation families

| Family | Trigger | ₹ formula |
|---|---|---|
| `rebalance_transfer` | receiver site utilization ≥ fleet P75, donor unit ≤ fleet P25, gap ≥ 12pp, haul ≤ 1,200 km | `avoided_hire − haulage` |
| `deploy_yard_stock` | hot site needs a type an *owned, available* machine can cover | `avoided_hire − haulage` (owning beats hiring) |
| `add_capacity` | sustained high engine hours at a site with rising demand, or no transfer/deployment can cover it | `median_rate × days × emergency_premium` |
| `recall_idle` | active rental at ≤25% utilization or chronic-idle pattern, with no receiver site | `daily_rate × remaining_days × idle_fraction` |
| `reduce_idle` | site idling well above the fleet norm while still logging real engine hours | `excess_idle_litres × diesel_price` |
| `service_inefficient_unit` | fuel efficiency ratio > 1.8× OEM (same threshold as the anomaly detector's `rough_usage` rule) | `excess_litres_over_next_rental × diesel_price − service_cost` |
| `prevent_overdue_penalty` | `OverduePredictor.predict_risk()` ≥ the model's own "elevated" band | `risk_pct × median_lateness_for_type × daily_rate × penalty_multiplier` |
| `investigate_deviation` | GPS deviation > 50 km (same threshold as the anomaly detector's `gps_mismatch` rule) | conservative 50%-of-exposure provision, capped confidence |

Site-level thresholds are computed as percentiles of the *current* fleet (`_quartiles()` in
`ml/business_advisor.py`), not hardcoded absolutes — the dataset's real utilization spread
(roughly 59–85% across sites) never approaches a number like "94%", so an absolute threshold
would leave the module permanently silent. `rebalance_transfer` and `add_capacity` both reuse
`DemandForecaster.fit_site()` from §5.2 as *corroborating*, not required, evidence — a site can
legitimately be running hot on directly-observed utilization while its short-history demand fit
is weak or even declining, and gating on both would silently drop genuinely overloaded sites.

### 12.4 Scoring and deduplication

```
impact_score = min(100, net_savings_inr / TARGET_SAVINGS_INR × 100)
score        = 0.55 × impact_score + 0.25 × urgency×100 + 0.20 × confidence×100
priority     = high (≥70) / medium (≥45) / low
```

One asset can trigger multiple families at once (e.g. a machine that is both idle and GPS-astray).
Rather than showing competing advice, the engine keeps the highest-scoring recommendation per
asset and lists the rest in `alsoFlagged` — the signal isn't lost, just not duplicated into
separate cards.

### 12.5 The window is anchored to the data, not the wall clock

The dataset's checkouts run through mid-2025, well behind the system clock. `as_of` is computed
as `max(checkoutDate)` across all rentals rather than `datetime.now()`, and the analysis window
widens stepwise (`90d → 180d → 365d → all`) until it holds enough rentals to be meaningful. Every
response echoes the window it actually used, including whether it had to widen — a thin sample is
visible in `evidence.window` rather than silently producing an overconfident recommendation.

### 12.6 API

```
GET /api/advisor/recommendations?siteId=&type=&period=90d&minImpactInr=&limit=&explain=
GET /api/advisor/summary?period=90d
GET /api/advisor/recommendations/{recommendationId}
```

Full schemas are in `openapi.yaml` under the `Advisor` tag. The frontend page lives at
`/advisor` (`frontend/app/advisor/page.tsx`), rendering every recommendation through one
type-agnostic card component plus a collapsible evidence panel that surfaces every metric,
formula, and rental id behind the number on screen.
