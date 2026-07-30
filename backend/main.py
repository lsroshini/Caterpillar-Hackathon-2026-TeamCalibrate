"""Smart Rental Tracker — FastAPI application entrypoint.

Run:  uvicorn main:app --reload --port 8000
"""

# Trigger rebuild
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from config import CORS_ORIGINS
from db import prisma
from routers import advisor, alerts, analytics, anomaly, carbon, checkout, dashboard, equipment, forecast, meta, search
from utils.serializers import rental_to_dict


@asynccontextmanager
async def lifespan(app: FastAPI):
    await prisma.connect()

    # Pre-compute ML baselines on startup so first requests are fast
    rentals = await prisma.rental.find_many(include={"equipment": True, "site": True})
    dicts = [rental_to_dict(r) for r in rentals]
    if dicts:
        anomaly.detector.fit(dicts)

    yield

    await prisma.disconnect()


app = FastAPI(
    title="Smart Rental Tracker",
    description="Smart Asset Rental Tracking backend — equipment, rentals, ML anomaly detection, demand forecasting, carbon tracking, and AI-powered search.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(dashboard.router)
app.include_router(equipment.router)
app.include_router(checkout.router)
app.include_router(analytics.router)
app.include_router(alerts.router)
app.include_router(forecast.router)
app.include_router(anomaly.router)
app.include_router(carbon.router)
app.include_router(search.router)
app.include_router(advisor.router)
app.include_router(meta.router)


@app.get("/", tags=["health"])
async def health():
    return {"service": "Smart Rental Tracker", "status": "ok"}
