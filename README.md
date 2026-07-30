# Smart Rental Tracking System

Hackathon project for tracking rented heavy equipment, usage, alerts, forecasting, and anomaly detection.

## Quick start (Windows)

```powershell
.\run_dev.ps1
```

Then open http://127.0.0.1:5173

## Manual setup

```powershell
# Backend
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python scripts/seed.py
uvicorn app.main:app --reload --port 8000

# Frontend (new terminal)
cd frontend
npm install
npm run dev
```

## Data source

Historical seed data loads from [`rental_tracking_dataset.csv`](rental_tracking_dataset.csv) at the repo root (150 machines, 473 rentals, 20 sites).

## Current milestone

**Todo 1 — Asset Dashboard** is implemented:
- FastAPI backend with SQLModel + SQLite
- CSV seed script
- `/api/equipment`, `/api/sites`, `/api/operators`
- `/api/dashboard/summary`, `/api/dashboard/actions`
- React dashboard with KPI cards, action panel, and equipment table
