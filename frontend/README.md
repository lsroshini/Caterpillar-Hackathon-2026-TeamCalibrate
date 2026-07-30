# HEAVY-DUTY FLEET — Frontend (Next.js + Tailwind + shadcn/ui)

Dark "Functional Brutalist" UI for the Smart Rental Tracking System, implemented
from the HTML mockups in `design/`. Talks directly to the FastAPI backend.

## Run it

1. **Start the backend first** (see `../backend/README.md`) — it must be on
   `http://localhost:8000`.
2. Then:

```bash
cd frontend
npm install
npm run dev
```

Open **http://localhost:3000**.

The backend URL is configured in `.env.local` (`NEXT_PUBLIC_API_URL`, defaults
to `http://localhost:8000`).

## Pages

| Route | What it shows |
|---|---|
| `/` | Dashboard — 8 KPI tiles, live fleet map with GPS-deviation lines, AI digest, critical overdue table |
| `/equipment` | Filterable, paginated equipment roster (150 units) |
| `/equipment/[id]` | Unit detail — lifetime stats, utilization chart, anomaly flags, full rental history |
| `/checkout` | Transfer Log — dispatch (check-out) and return (check-in) forms + live activity feed |
| `/analytics` | Utilization KPIs, top idlers/performers, fuel-efficiency chart, ML overdue-risk table |
| `/alerts` | Severity-graded alert cards with Resolve + Send SMS (Twilio) actions, AI morning briefing |
| `/anomalies` | Run SciPy detection on demand; bento grid of ranked anomalies with feature breakdowns |
| `/forecast` | Demand forecast chart (history + dashed prediction + confidence band), similar sites |
| `/carbon` | Total emissions, Green Fleet Score gauge, CO₂ by type/site, idle-waste insight |

The header search bar is natural-language — try *"overdue excavators"* or
*"idle machines in Chennai"* (parsed by Gemini via `POST /api/search`).

## Stack

- **Next.js 16** (App Router, client components fetching the REST API)
- **Tailwind CSS v4** — design tokens from `design/*.html` defined in `app/globals.css`
- **shadcn/ui** primitives + sonner toasts
- **Recharts** for all charts; custom SVG for the India fleet map and score gauge
- Fonts: Inter + JetBrains Mono (next/font), Material Symbols icons
