# Smart Rental Tracking System — Hackathon Submission

**Team:** Team Calibrate
**Challenge:** Smart Asset Rental Tracking (Caterpillar Hackathon 2026)
**Repository:** `Caterpillar-Hackathon-2026-TeamCalibrate`

---

## 1. Describe Your Solution

Rental fleet operators managing heavy construction equipment across dozens of sites
today run on spreadsheets and phone calls. The consequences are invisible until they
become expensive: machines sit idle burning diesel, units go missing from their
assigned sites, returns slip past due dates while penalties silently accrue, and
nobody can quantify the fleet's carbon footprint.

**We built a fleet intelligence platform that makes those invisible costs visible —
and explains each one in plain English.**

The system ingests rental telemetry (engine hours, idle hours, fuel burn, GPS
position, vibration) for a 150-machine fleet deployed across 20 Indian
construction sites, then layers three capabilities on top of it:

1. **Operational tracking** — a live dashboard, equipment roster, and RFID/QR/manual
   check-in–check-out workflow that auto-generates return-reminder and overdue alerts,
   computes penalties, and recalculates fuel/CO₂ metrics on return.
2. **Statistical intelligence** — a SciPy engine that flags anomalies (chronic idling,
   fuel theft, ghost machines, GPS mismatches), forecasts per-site demand from
   historical rental patterns, and scores every active rental for overdue risk.
3. **Natural-language explanation** — an AI layer (Google Gemini) that converts
   technical detections into fleet-manager-readable narratives, generates a morning
   alert briefing, and turns plain-English search queries into database filters.

On the seeded dataset the system surfaces **₹1.63 crore in accumulated overdue
penalties**, **88 distinct anomalies** across 8 categories, **17 underutilised
machines wasting an estimated ₹1.47 crore** in unproductive rental, and **2,517
tonnes of CO₂** — equivalent to 13,248 Mumbai–Delhi car trips. Every one of those
numbers is computed from real data and clickable through to the responsible machine.

### Architecture

```
Next.js 16 frontend (9 pages)  →  FastAPI backend (26 endpoints)  →  Neon PostgreSQL
                                        ├── SciPy ML engine
                                        ├── Google Gemini API
                                        └── Twilio SMS
```

The frontend is a browser client that talks to a REST API. The Python backend owns
all data access (via Prisma ORM), all statistical computation, and all third-party
integrations — so the ML and AI logic stays in one testable place rather than being
scattered through UI code.

---

## 2. Tools and Technologies Used

### Backend
| Technology | Version | Why |
|---|---|---|
| **Python + FastAPI** | 0.141 | Async by default, auto-generates OpenAPI/Swagger docs, and gives direct in-process access to the SciPy stack with no IPC overhead |
| **Prisma ORM (Python)** | 0.15 | Type-safe queries and a declarative schema with migration history; first-class Neon support |
| **Neon PostgreSQL** | serverless | Zero-provisioning Postgres with a generous free tier; branch-based workflow suits hackathon iteration |
| **SciPy / NumPy** | 1.18 / 2.5 | `stats.zscore`, `spatial.distance.mahalanobis`, `optimize.curve_fit`, `stats.linregress` — everything the ML engine needs, no heavyweight framework |
| **Google Gemini API** | gemini-flash-latest | Natural-language query parsing, anomaly narration, alert digests |
| **Twilio REST API** | 2010-04-01 | Real SMS delivery of critical alerts |
| **httpx** | async | One HTTP client for both Gemini and Twilio — no vendor SDKs, fewer dependencies |

### Frontend
| Technology | Version | Why |
|---|---|---|
| **Next.js (App Router)** | 16.2 | File-based routing, fast dev loop, React 19 |
| **React** | 19.2 | Component model for the dashboard's many independent data panels |
| **Tailwind CSS** | 4.3 | Design tokens from our mockups expressed directly as CSS variables |
| **shadcn/ui** | latest | Accessible, copy-in primitives (no runtime dependency lock-in) |
| **Recharts** | 3.10 | React-native charting for line, bar, area, and composed charts |
| **Leaflet + react-leaflet** | 1.9 / 5.0 | Real geospatial map, no API key required |

### Data & Tooling
- **Dataset:** `rental_tracking_dataset.csv` — 473 rental records × 35 columns,
  normalised at seed time into 150 equipment, 20 sites, 60 operators, 178 alerts
- **Git** for version control; **Swagger UI** (`/docs`) as the live API contract
  between the frontend and backend workstreams
- **Codebase size:** ~2,250 lines of Python, ~4,400 lines of TypeScript/TSX

---

## 3. How We Are Using AI in Building the Solution

We use AI in two distinct ways, and it is worth separating them clearly.

### 3a. AI *inside* the product (four shipped features)

All four run through a single Gemini integration (`backend/ai/gemini_client.py`):

1. **Natural-language search** — the user types *"excavators idle more than 5 hours in
   Chennai"* into the header search bar. Gemini parses it into a structured JSON
   filter (`equipment_type`, `site_city`, `min_idle_hours`), which is mapped onto a
   Prisma query. No SQL exposure, no query-builder UI.
2. **Anomaly narration** — the ML engine outputs `{chronic_idle, severity: 91.0,
   engine_hours: 0.1, idle_hours: 9.1}`. Gemini converts it into: *"Equipment EQX0120
   was left idling 9.1 hours while working only 0.1 hours. This wastes approximately
   ₹1,800 in fuel per day and accelerates engine wear. Instruct the operator to shut
   down during inactivity."* — what's wrong, what it costs, what to do.
3. **Alert digest** — a morning briefing that groups the day's unresolved alerts by
   root cause (same site, same failure mode) instead of listing 45 rows.
4. **Cost explanation** — one-line summaries of a site's biggest cost driver with a
   specific savings figure.

**A deliberate engineering decision:** every AI feature degrades gracefully. If the
API key is missing, rate-limited, or erroring, each function falls back to a
deterministic local implementation (a keyword parser, the rule-based reason string,
a grouped-count digest). The demo never breaks because of a third-party outage —
and the AI layer is an enhancement, not a load-bearing dependency.

### 3b. Statistical ML (deliberately *not* an LLM)

For the detection and forecasting work we chose classical statistics over black-box
models, because **interpretability is the feature**:

- **Anomaly detection** — three methods merged: multivariate z-score across 6
  features (utilisation, fuel-efficiency ratio, idle hours, engine hours, vibration,
  GPS deviation), rule-based domain checks from the problem statement, and
  Mahalanobis distance for correlated outliers that look normal feature-by-feature.
  When a judge asks *"why was this flagged?"* we answer *"its fuel-efficiency ratio
  is 3.2σ above the fleet mean"* — not *"the model said so."*
- **Demand forecasting** — `scipy.optimize.curve_fit` on a seasonal model
  (`a·sin(2πt/30 + b) + c·t + d`) with a linear-regression fallback when the fit
  fails to converge, plus cross-site pattern transfer via Pearson correlation so
  data-poor sites can borrow a similar site's curve.
- **Overdue risk** — per-operator and per-equipment-type historical late-return rates
  combined with rental duration, returning both a percentage and the human-readable
  factors behind it.

### 3c. AI-assisted development

We used Claude Code as a pair-programming tool throughout — scaffolding the FastAPI
routers and Next.js pages, translating our HTML mockups into React components, and
debugging integration issues. Two examples where it earned its keep: diagnosing that
our alert digest was silently falling back because Gemini's newer models spend part
of their output-token budget on internal reasoning (producing empty text at low
`maxOutputTokens`), and catching that overlapping map markers were hiding the
"rented" status layer behind later-drawn "available" dots.

---

## 4. Team Approach

We split the project along the **REST contract** — the single most useful decision we
made. Before writing feature code we agreed on the API surface and wrote it up as
`openapi.yaml`, then generated live Swagger docs at `/docs`. That gave the frontend
and backend workstreams a stable interface to build against independently, with no
blocking handoffs.

**Workstream 1 — Data & Schema.** Modelled the denormalised 35-column CSV into six
relational tables (equipment, sites, operators, rentals, alerts, anomalies), wrote
the Prisma schema and migrations, and built the idempotent seeder that derives
equipment status and generates the alert history from raw rental rows.

**Workstream 2 — API & Intelligence.** Implemented the 26 REST endpoints, the three
SciPy modules, and the Gemini and Twilio integrations — including the graceful-
degradation pattern that keeps every AI feature safe to demo.

**Workstream 3 — Design & Frontend.** Produced eight HTML mockups establishing a
"functional brutalist" visual language (high-contrast dark surfaces, industrial
yellow accent, monospaced data, near-square corners), then implemented them as nine
Next.js pages wired to live data.

**Working practices that mattered:**
- **Contract first, parallel after.** Swagger UI meant the frontend could be built
  and demoed against real endpoints from day one.
- **Verify against live data, not fixtures.** Every endpoint was smoke-tested against
  the real Neon database; the checkout→check-in round trip was exercised end-to-end
  (including the duplicate-checkout 409 and the penalty computation) and the test
  record cleaned up afterwards.
- **Fail soft on anything external.** Gemini, Twilio, and the map tile server can all
  be unavailable without breaking the product.
- **Document for a cold start.** The backend README takes a teammate with no Python
  installed from zero to calling endpoints in Swagger UI.

---

## 5. Key Features and Unique Selling Points

### Core features
1. **Live fleet dashboard** — 8 KPI tiles plus a real Leaflet map plotting all 150
   machines by last-known GPS fix, colour-coded by status.
2. **GPS deviation visualisation** — red dashed lines connect the 4 off-site machines
   to their assigned sites, making theft/misallocation instantly legible on the map.
3. **Check-in / check-out workflow** — RFID, QR-scan, and manual methods; validates
   availability (409 on double-checkout), auto-creates T-3 and T-0 return alerts,
   and on return computes overdue days, penalties, utilisation, fuel efficiency, and
   CO₂ from the meter readings.
4. **Anomaly feed** — 88 ranked detections across 8 categories, each with an AI
   narrative and an expandable z-score feature breakdown.
5. **Demand forecasting** — per-site predicted weekly demand with a confidence band,
   plus the three most statistically similar sites.
6. **Usage analytics** — top idlers ranked by *rupees wasted*, fuel efficiency
   against OEM spec, and ML-scored overdue risk for all 21 active rentals.
7. **Carbon tracker** — total emissions, a composite Green Fleet Score
   (currently 60.9/100), CO₂ by equipment type and site, and idle-waste analysis.
8. **Alert centre with real SMS** — severity-graded alerts with one-click resolve and
   a Twilio "Send SMS" action that delivers to the fleet manager's phone.
9. **Natural-language search** — available from every page in the app shell.

### What makes it different

- **It quantifies waste in rupees, not just percentages.** Anyone can show a
  utilisation chart. We show *"this machine wasted ₹1.47 crore of rental spend"* —
  the number a fleet owner actually acts on.
- **Every insight is explainable.** We chose z-scores and Mahalanobis distance
  precisely so that each flag comes with its own justification. Interpretability beats
  a marginally better F1 score when a human has to authorise a ₹5 lakh intervention.
- **AI narrates; statistics decide.** The LLM never makes the detection call — it
  translates a deterministic statistical result into plain English. That means no
  hallucinated anomalies, and the system still works with the AI switched off.
- **Ghost-machine detection.** Machines deployed with no operator and no assigned
  site are flagged at maximum severity — an accountability gap that pure telemetry
  dashboards miss entirely.
- **Carbon as an operational metric, not a compliance report.** Idle emissions are
  tied to the specific machines causing them and the money being burned alongside
  the diesel.
- **Production-grade failure handling.** Distinct HTTP semantics for
  "feature not configured" (503) versus "upstream provider failed" (502), graceful
  AI fallbacks, and validated inputs throughout.

---

## 6. Milestones

### Achieved

| # | Milestone | Status |
|---|---|---|
| 1 | System design document + OpenAPI specification | ✅ Complete |
| 2 | Prisma schema (6 tables) migrated to Neon PostgreSQL with performance indexes | ✅ Complete |
| 3 | CSV → database seeder; 473 rentals, 150 equipment, 20 sites, 60 operators, 178 alerts | ✅ Complete |
| 4 | 26 REST endpoints across 10 routers, documented in Swagger UI | ✅ Complete |
| 5 | SciPy ML engine — anomaly detection, demand forecasting, overdue risk | ✅ Complete |
| 6 | Gemini AI integration (4 features) with deterministic fallbacks | ✅ Complete |
| 7 | Twilio SMS alerts — verified end-to-end, real message delivered | ✅ Complete |
| 8 | Eight HTML design mockups establishing the visual system | ✅ Complete |
| 9 | Nine-page Next.js frontend fully wired to the live backend | ✅ Complete |
| 10 | Real Leaflet geospatial map with GPS-deviation overlays | ✅ Complete |
| 11 | Zero-to-running setup documentation for both services | ✅ Complete |

**Verification status:** production build compiles clean with no lint errors; all
nine routes serve successfully; every endpoint smoke-tested against live Neon data;
checkout→check-in round trip exercised including validation paths; CORS confirmed;
one real SMS delivered and confirmed `delivered` via the Twilio API.

### Planned

**Immediate (demo hardening)**
- Rotate the credentials currently committed in conversation history and move all
  secrets to a managed secret store
- Deploy: frontend to Vercel, backend to Render, pointed at the Neon instance
- Add a live overdue-detection job so machines flip to `overdue` in real time rather
  than only at seed time or on return
- Automated test suite (pytest for the API and ML modules, Playwright for the UI)

**Near term (product depth)**
- Role-based authentication (fleet manager / site engineer / operator views)
- Real-time telemetry ingestion via WebSockets to replace the batch dataset
- Per-operator and per-site contact records so alerts route to the right person
  instead of a single configured number
- Predictive maintenance from the vibration signal — currently captured and used for
  anomaly detection, but not yet projected forward into failure prediction
- Mobile-first check-in/out with real device camera QR scanning

**Longer term (scale)**
- Multi-tenant support for rental companies managing separate client fleets
- Automated rebalancing recommendations: move machine X from site A to site B based
  on forecast demand and idle cost
- Carbon offset integration and regulatory ESG report export
- Fleet-wide what-if simulation for capital purchase decisions

---

## Running the Project

```bash
# Backend (Terminal 1)
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
prisma generate --schema prisma/schema.prisma
uvicorn main:app --reload --port 8000     # Swagger UI: localhost:8000/docs

# Frontend (Terminal 2)
cd frontend
npm install
npm run dev                                # App: localhost:3000
```

Detailed setup instructions — written for someone with no Python installed — are in
[`backend/README.md`](backend/README.md) and [`frontend/README.md`](frontend/README.md).
