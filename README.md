
# Heavy-Duty Fleet Smart Rental Tracker 🚜💨
**Smart Asset Rental Tracking System — Caterpillar Hackathon 2026**

An enterprise-grade, full-stack fleet telemetry, anomaly detection, carbon tracking, and AI-assisted predictive scheduling system. Built with Next.js (frontend), FastAPI (backend), Neon Serverless PostgreSQL (database via Prisma), and Google Gemini Flash (intelligent search, anomaly narration, and alert digests).

---

## 🔗 Live Deployments

*   **Frontend (Vercel):** [https://frontend-navy-two-87.vercel.app](https://frontend-navy-two-87.vercel.app)
*   **Backend (Railway):** [https://smart-rental-tracker-backend-production.up.railway.app](https://smart-rental-tracker-backend-production.up.railway.app)
*   **Database:** Neon Serverless PostgreSQL (Hosted on AWS ap-southeast-1)

---

## 🏗️ Architecture Overview

The system is split into a client-server architecture to optimize performance, scalability, and modern web aesthetics:

```
┌─────────────────────────────────────────────────────────────────────┐
│                        CLIENT (Browser)                            │
│                                                                    │
│  Next.js 16 (App Router) + Tailwind CSS + Recharts + Leaflet.js    │
│                                                                    │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌─────────┐   │
│  │Dashboard │ │Check-in/ │ │ Analytics│ │ Alerts   │ │ Carbon  │   │
│  │  + Map   │ │Check-out │ │ & ML     │ │ Center  │ │ Tracker │   │
│  └────┬─────┘ └────┬─────┘ └────┬─────┘ └────┬─────┘ └────┬────┘   │
│       │             │            │             │            │      │
└───────┼─────────────┼────────────┼─────────────┼────────────┼──────┘
        │             │            │             │            │
        ▼             ▼            ▼             ▼            ▼
 ── ── ── ── ── ── ── ── ── HTTP (JSON) ── ── ── ── ── ── ── ── ── ── 
        │             │            │             │            │
        ▼             ▼            ▼             ▼            ▼
┌─────────────────────────────────────────────────────────────────────┐
│                     PYTHON BACKEND (FastAPI)                       │
│                                                                    │
│  ┌───────────────┐  ┌───────────────┐  ┌───────────────────────┐  │
│  │  REST API     │  │  ML Engine    │  │  AI Integration       │  │
│  │               │  │  (SciPy/NumPy)│  │  (Gemini API)         │  │
│  │  • Equipment  │  │               │  │                       │  │
│  │  • Rentals    │  │  • Anomaly    │  │  • Natural Language   │  │
│  │  • Alerts     │  │    Detection  │  │    Search Querying    │  │
│  │  • Checkouts  │  │  • Demand     │  │  • Alert Summarization│  │
│  │               │  │    Forecast   │  │  • Anomaly Narration  │  │
│  └───────┬───────┘  └───────┬───────┘  └───────────┬───────────┘  │
│          │                  │                       │              │
└──────────┼──────────────────┼───────────────────────┼──────────────┘
           │                  │                       │
           ▼                  ▼                       ▼
┌─────────────────────────┐         ┌────────────────────────────┐
│   Neon PostgreSQL DB    │         │      Gemini API            │
│    (via Prisma ORM)     │         │   gemini-flash-latest      │
└─────────────────────────┘         └────────────────────────────┘
```

---

## 🌟 Key Features & Capabilities

### 1. Interactive Fleet Map & Geofencing
*   **Geospatial Tracking:** Uses Leaflet.js to plot machine coordinates from GPS telemetry.
*   **Deviation Detection:** Automatically alerts when equipment moves more than **50km away** from its assigned project site, drawing visual connection vectors on the map.
*   **Z-Indexed Rendering:** Available, Rented, Overdue, and Deviating machines are layered based on priority so critical items remain prominent.

### 2. AI-Powered Natural Language Search
*   **Smart Querying:** Fleet managers can search using natural language (e.g., *"excavators with high vibration and overdue"* or *"who was operating EQX0012?"*).
*   **Gemini Integration:** The Gemini Flash API processes structured natural language queries and extracts clean filters, running them directly against Prisma database records.

### 3. Advanced ML Models (SciPy & NumPy)
*   **Anomaly Detector:** Performs multivariate anomaly detection (utilization, engine hours, vibration, idle hours) using Z-score and statistical metrics to flag high-risk machines.
*   **Demand Forecaster:** Leverages seasonal trend curves (`scipy.optimize.curve_fit`) to predict weekly rental demand patterns per site and equipment type.
*   **Overdue Predictor:** Runs probability scoring to estimate which active rentals are at risk of late returns based on operator history and site progress.

### 4. Carbon Footprint Tracker
*   **Emissions Auditing:** Measures CO₂ output based on fuel usage patterns (IPCC Tier 1: 2.68 kg CO₂ per liter of diesel).
*   **Wastage Analysis:** Estimates idle emissions and cost waste to encourage greener operations and score sites based on efficiency.

### 5. Business Advisor
*   **Ranked, Explainable Recommendations:** Eight rule families — equipment rebalancing, added capacity, deploying idle yard stock, recalling underused rentals, cutting excess idle time, servicing fuel-inefficient machines, chasing high-risk overdue returns, and investigating GPS deviations — computed live from existing rentals, no new data sources.
*   **Every Number Traces to a Row:** Each recommendation carries its ₹ savings broken into line items, a formula, the fleet metrics that triggered it, and the exact rental ids behind those metrics — nothing is asserted that isn't backed by `evidence.metrics`.
*   **Fleet-Relative Thresholds:** "Hot" sites and "underused" machines are defined by percentile within the current fleet, not a hardcoded number — so the advisor keeps working as the dataset changes instead of going permanently silent or permanently noisy.
*   **Distance-Costed Transfers:** Equipment rebalancing nets a haulage cost against the avoided-hire saving and rejects any move that isn't actually worth it, so it never recommends trucking a machine 2,000 km to save less than the haul costs.
*   **Optional AI Polish:** `?explain=true` asks Gemini to rewrite the recommendation's reasoning in friendlier language — it may only reuse figures already present in the data, never invent one, and the endpoint works identically with or without a Gemini key.

---

## 🛠️ Local Installation & Setup

Ensure you have **Node.js (v18+)**, **Python (v3.10+)**, and a PostgreSQL database setup.

### Clone the Repository
```bash
git clone https://github.com/lsroshini/Caterpillar-Hackathon-2026-TeamCalibrate.git
cd Caterpillar-Hackathon-2026-TeamCalibrate
```

---

### 1. Backend Setup (FastAPI)

1.  Navigate into `/backend` and create a virtual environment:
    ```bash
    cd backend
    python -m venv .venv
    source .venv/bin/activate  # On Windows: .venv\Scripts\activate
    ```
2.  Install dependencies:
    ```bash
    pip install -r requirements.txt
    ```
3.  Set up environment variables. Create a `.env` file from the example:
    ```bash
    cp .env.example .env
    ```
    Populate `.env` with your PostgreSQL database URL and Gemini API key:
    ```env
    DATABASE_URL="postgresql://user:password@host:port/dbname?sslmode=require"
    DIRECT_URL="postgresql://user:password@host:port/dbname?sslmode=require"
    GEMINI_API_KEY="your-gemini-api-key"
    ```
4.  Generate the Prisma Client:
    ```bash
    prisma generate
    ```
5.  Seed the Database (inserts initial dataset containing 150 equipment units, 474 rental records, operators, and sites):
    ```bash
    python seed.py
    ```
6.  Start the FastAPI Server:
    ```bash
    uvicorn main:app --reload --port 8000
    ```

---

### 2. Frontend Setup (Next.js)

1.  Navigate into `/frontend`:
    ```bash
    cd ../frontend
    ```
2.  Install packages:
    ```bash
    npm install
    ```
3.  Create your local environment file:
    ```bash
    echo "NEXT_PUBLIC_API_URL=http://localhost:8000" > .env.local
    ```
4.  Run the Next.js development server:
    ```bash
    npm run dev
    ```
5.  Open [http://localhost:3000](http://localhost:3000) to view the application.

---

## 🚀 Production Deployment Configurations

### Backend Deployment (Railway)
*   Deploy using the Nixpacks builder.
*   **Startup command (configured in `railway.json` / `Procfile`):**
    ```bash
    prisma generate && uvicorn main:app --host 0.0.0.0 --port $PORT
    ```
*   Ensure environment variables (`DATABASE_URL`, `DIRECT_URL`, `GEMINI_API_KEY`, `FRONTEND_URL`) are configured on Railway.

### Frontend Deployment (Vercel)
*   **Build command:** `npm run build`
*   **Output directory:** `.next`
*   **Root directory:** `frontend`
*   Configure environment variable:
    ```env
    NEXT_PUBLIC_API_URL=https://smart-rental-tracker-backend-production.up.railway.app
    ```
