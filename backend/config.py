"""Environment configuration for the Smart Rental Tracker backend."""

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

DATABASE_URL = os.getenv("DATABASE_URL", "")
DIRECT_URL = os.getenv("DIRECT_URL", DATABASE_URL)
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")

CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-4-6")

# Business constants
CO2_FACTOR = 2.68            # kg CO2 per liter of diesel (IPCC Tier 1)
OVERDUE_PENALTY_MULTIPLIER = 1.5  # penalty per overdue day = 1.5 x daily rate
CAR_TRIP_CO2_KG = 190        # Mumbai-Delhi car trip equivalent (~1400 km)

CORS_ORIGINS = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
]

CSV_PATH = BASE_DIR.parent / "rental_tracking_dataset.csv"
