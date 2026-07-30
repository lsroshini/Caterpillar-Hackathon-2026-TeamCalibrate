# Smart Rental Tracker — Backend (FastAPI + Prisma + Neon)

Python backend for the Smart Asset Rental Tracking system. See `../SYSTEM_DESIGN.md` for full architecture.

## Setup

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
export PATH="$PWD/.venv/bin:$PATH"
prisma generate --schema prisma/schema.prisma
```

`.env` holds `DATABASE_URL` / `DIRECT_URL` (Neon) and optionally `ANTHROPIC_API_KEY`
(all AI features fall back to deterministic logic without a key).

## Database

Schema already migrated to Neon and seeded (473 rentals, 150 equipment, 20 sites, 60 operators, 178 alerts).

```bash
prisma migrate deploy --schema prisma/schema.prisma   # apply migrations
python seed.py                                        # seed (no-op if data exists)
python seed.py --reset                                # wipe + reseed
```

## Run

```bash
.venv/bin/uvicorn main:app --reload --port 8000
```

Interactive docs at http://localhost:8000/docs

## Endpoints

| Area | Routes |
|------|--------|
| Dashboard | `GET /api/dashboard/summary`, `GET /api/dashboard/map` |
| Equipment | `GET /api/equipment` (filters + pagination), `GET /api/equipment/{id}` |
| Check-in/out | `POST /api/checkout`, `POST /api/checkin` |
| Analytics | `GET /api/analytics/usage`, `GET /api/analytics/fuel`, `GET /api/analytics/overdue-risk` |
| Alerts | `GET /api/alerts`, `GET /api/alerts/digest` (AI), `POST /api/alerts/{id}/resolve` |
| Forecast | `GET /api/forecast/{site_id}?equipmentType=&horizon=` |
| Anomalies | `POST /api/anomalies/detect`, `GET /api/anomalies`, `POST /api/anomalies/{id}/acknowledge` |
| Carbon | `GET /api/carbon/summary`, `GET /api/carbon/by-site`, `GET /api/carbon/wastage` |
| Search | `POST /api/search` (natural language → filters, via Claude) |

## Structure

```
backend/
├── main.py              # FastAPI app + lifespan (connects Prisma, fits ML baselines)
├── config.py            # Env vars + business constants
├── db.py                # Prisma client singleton
├── seed.py              # CSV → Neon seeder
├── prisma/schema.prisma # DB schema (+ migrations/)
├── routers/             # One router per API area
├── ml/                  # SciPy anomaly detector, demand forecaster, overdue predictor
├── ai/claude_client.py  # Claude integration with deterministic fallbacks
└── utils/               # geo, carbon, serializers
```
