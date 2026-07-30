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

# ── Business Advisor assumptions ──
# Declared in every /api/advisor response so a reviewer can see (and swap) what was assumed.
TRANSFER_COST_PER_KM_INR = 90      # low-bed trailer haulage for heavy plant, incl. fuel + driver
TRANSFER_MOBILISATION_INR = 15000  # fixed load/unload/permit cost per transfer, independent of distance
TRUCK_CO2_KG_PER_KM = 0.9          # laden heavy-haul tractor-trailer emissions
DIESEL_PRICE_INR_PER_LITRE = 95    # bulk site diesel
SERVICE_COST_INR = 25000           # typical field service to correct a fuel-efficiency fault
EMERGENCY_HIRE_PREMIUM = 1.35      # short-notice hire costs ~35% above standard daily rate
IDLE_FUEL_FRACTION = 0.3           # engine at idle burns ~30% of its rated hourly fuel draw

MAX_TRANSFER_KM = 1200        # beyond this, haulage + downtime outweighs any utilization gain
MIN_UTIL_GAP_PCT = 12         # donor/receiver utilization gap below this is fleet noise, not signal
HIGH_ENGINE_HOURS_PER_DAY = 8.0   # sustained workload threshold for "this site needs another machine"
LOW_UTIL_RECALL_PCT = 25      # at or below this, a rental is burning money rather than working
FUEL_RATIO_FLAG = 1.8         # matches the analytics + anomaly `rough_usage` threshold
GPS_DEVIATION_FLAG_KM = 50    # matches the anomaly `gps_mismatch` threshold
IDLE_EXCESS_RATIO = 1.25      # site idle this far above the fleet mean is a scheduling problem
# OverduePredictor bands risk as low / medium (>35) / high (>60). Its score is a mean of several
# sub-rates, so >60 is reached almost only by unassigned-operator rentals; anchoring here to the
# model's own "medium" boundary flags genuinely elevated risk instead of almost nothing. The
# rupee figure is risk-weighted, so borderline cases self-rank to the bottom.
OVERDUE_RISK_FLAG_PCT = 35

MIN_WINDOW_RENTALS = 40       # widen the analysis window until it holds at least this many rentals
TARGET_SAVINGS_INR = 200000   # a recommendation worth this much scores 100 on impact

CORS_ORIGINS = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "https://frontend-navy-two-87.vercel.app",
    "https://frontend-l252r813a-lsroshinis-projects.vercel.app",
    *([os.getenv("FRONTEND_URL")] if os.getenv("FRONTEND_URL") else []),
]

CSV_PATH = BASE_DIR.parent / "rental_tracking_dataset.csv"
