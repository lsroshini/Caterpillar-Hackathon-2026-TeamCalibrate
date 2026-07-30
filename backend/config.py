"""Environment configuration for the Smart Rental Tracker backend."""

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

DATABASE_URL = os.getenv("DATABASE_URL", "")
DIRECT_URL = os.getenv("DIRECT_URL", DATABASE_URL)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")

GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-flash-latest")

TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID", "")
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "")
TWILIO_FROM_NUMBER = os.getenv("TWILIO_FROM_NUMBER", "")   # Twilio-provisioned sender, E.164
ALERT_PHONE_NUMBER = os.getenv("ALERT_PHONE_NUMBER", "")   # fleet manager's number, E.164

# Business constants
CO2_FACTOR = 2.68            # kg CO2 per liter of diesel (IPCC Tier 1)
OVERDUE_PENALTY_MULTIPLIER = 1.5  # penalty per overdue day = 1.5 x daily rate
CAR_TRIP_CO2_KG = 190        # Mumbai-Delhi car trip equivalent (~1400 km)

CORS_ORIGINS = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "https://frontend-navy-two-87.vercel.app",
    "https://frontend-l252r813a-lsroshinis-projects.vercel.app",
    *([os.getenv("FRONTEND_URL")] if os.getenv("FRONTEND_URL") else []),
]

CSV_PATH = BASE_DIR.parent / "rental_tracking_dataset.csv"
