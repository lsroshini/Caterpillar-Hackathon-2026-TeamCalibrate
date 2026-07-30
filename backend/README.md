# Smart Rental Tracker — Backend (FastAPI + Prisma + Neon)

This is the Python backend for the Smart Asset Rental Tracking system. It exposes a
REST API (equipment, rentals, check-in/out, ML-based anomaly detection & demand
forecasting, carbon tracking, and AI-powered search) backed by a shared Neon
PostgreSQL database. See `../SYSTEM_DESIGN.md` for the full architecture.

This guide assumes **nothing is installed yet** — follow it top to bottom.

---

## 1. Install Python

You need Python **3.10 or newer**. Check if you already have it:

```bash
python3 --version
```

If that prints `Python 3.10.x` or higher, skip to [step 2](#2-get-the-code). Otherwise:

- **macOS**: install [Homebrew](https://brew.sh) if you don't have it, then run
  `brew install python`. (Alternatively download the installer from
  [python.org/downloads](https://www.python.org/downloads/).)
- **Windows**: download the installer from
  [python.org/downloads](https://www.python.org/downloads/) and run it.
  **Check the "Add python.exe to PATH" box** on the first install screen — this is
  the step most people miss, and without it none of the commands below will work.
- **Linux**: `sudo apt install python3 python3-venv` (Debian/Ubuntu) or the
  equivalent for your distro.

Close and reopen your terminal after installing, then re-run `python3 --version`
to confirm it worked.

> You do **not** need Node.js or npm for this backend — that's only for the
> separate frontend. Prisma's Python package ships its own self-contained engine.

## 2. Get the code

```bash
git clone <repo-url>
cd Caterpillar-Hackathon-2026-TeamCalibrate/backend
```

(If you already have the repo cloned, just `cd` into the `backend/` folder.)

## 3. Create a virtual environment

A virtual environment keeps this project's Python packages separate from
everything else on your machine, so nothing conflicts.

```bash
python3 -m venv .venv
```

This creates a `.venv/` folder. Now **activate** it — you'll need to do this
once per new terminal session before running any command below:

```bash
# macOS / Linux
source .venv/bin/activate

# Windows (Command Prompt)
.venv\Scripts\activate.bat

# Windows (PowerShell)
.venv\Scripts\Activate.ps1
```

Your terminal prompt should now show `(.venv)` at the start of the line. If it
doesn't, activation didn't work — re-run the command for your shell.

## 4. Install dependencies

With the venv activated:

```bash
pip install -r requirements.txt
```

This installs FastAPI, Prisma, SciPy, and everything else the backend needs.
It takes a minute or two the first time.

## 5. Set up environment variables

```bash
# macOS / Linux
cp .env.example .env

# Windows
copy .env.example .env
```

Open the new `.env` file in any text editor and fill in:

- **`DATABASE_URL`** / **`DIRECT_URL`** — ask a teammate for the shared Neon
  database connection string (this project uses one shared database, already
  seeded with the demo dataset — you don't need to create your own).
- **`GEMINI_API_KEY`** — optional. Leave it blank to start; every AI feature
  (natural language search, alert digests, anomaly explanations) works fine
  without it, just with simpler, non-AI-generated text. To enable the real AI
  output, get a free key at [aistudio.google.com/apikey](https://aistudio.google.com/apikey)
  and paste it in.

`.env` is in `.gitignore` and never gets committed — it's safe to put real
credentials in it.

## 6. Generate the Prisma client

```bash
prisma generate --schema prisma/schema.prisma
```

This reads `prisma/schema.prisma` and generates Python code that lets the
backend talk to the database. You'll see `Generated Prisma Client Python` on
success. (The first run also silently installs a small Prisma CLI binary —
that's expected and only happens once.)

> The database schema is already created and seeded in the shared Neon
> instance (150 equipment, 20 sites, 60 operators, 473 rentals, 178 alerts) —
> you don't need to run migrations or the seed script. Skip to step 7. If
> you're setting up a **fresh, empty** database instead of the shared one, see
> [Setting up a fresh database](#setting-up-a-fresh-database-optional) below.

## 7. Run the server

```bash
uvicorn main:app --reload --port 8000
```

`--reload` means the server automatically restarts when you edit a `.py` file
(it does **not** pick up changes to `.env` — see
[Troubleshooting](#troubleshooting) if that trips you up).

You should see something like:

```
INFO:     Uvicorn running on http://127.0.0.1:8000
INFO:     Application startup complete.
```

Leave this terminal window open — the server keeps running here. Open a new
terminal tab if you want to run other commands.

## 8. Open Swagger UI and try the endpoints

With the server running, open this in your browser:

**http://localhost:8000/docs**

This is Swagger UI — an interactive page auto-generated from the API. Every
endpoint is listed, grouped by area (dashboard, equipment, alerts, etc.), and
you can call each one directly from the browser without writing any code.

### Try a GET request (no input needed)

1. Click on **`GET /api/dashboard/summary`** to expand it.
2. Click the **"Try it out"** button on the right.
3. Click the blue **"Execute"** button.
4. Scroll down — you'll see the live response (fleet totals, active rentals,
   CO₂ emitted, etc.) under **"Server response"**, along with the HTTP status
   code (should be `200`).

Try the same steps on `GET /api/carbon/summary` or `GET /api/dashboard/map` —
any endpoint with no required inputs works this way.

### Try a GET request with filters

1. Expand **`GET /api/equipment`**, click "Try it out".
2. You'll see input boxes for query parameters like `status`, `type`, `page`.
   Type `available` into the `status` box.
3. Click "Execute". The response now only includes equipment currently
   available for checkout — note down one of the `id` values (e.g. `EQX0002`),
   you'll use it next.

### Try a POST request (checkout → checkin)

This walks through renting out a machine and returning it — the same flow the
real app uses.

1. Expand **`POST /api/checkout`**, click "Try it out".
2. In the **Request body** box, replace the example JSON with:
   ```json
   {
     "equipmentId": "EQX0002",
     "siteId": "S001",
     "operatorId": "OP001",
     "method": "RFID",
     "expectedReturnDate": "2026-12-01"
   }
   ```
   (Use the equipment ID you noted above — it must currently be `available`,
   otherwise you'll get a `409 Conflict`.)
3. Click "Execute". The response includes a `rentalId` — copy it.
4. Expand **`POST /api/checkin`**, click "Try it out", and paste the
   `rentalId` into the request body:
   ```json
   {
     "rentalId": "PASTE_THE_RENTAL_ID_HERE",
     "returnCondition": "good",
     "engineHoursPerDay": 6.0,
     "idleHoursPerDay": 2.0,
     "fuelConsumedTotalLiters": 40
   }
   ```
5. Click "Execute" — the rental closes and the machine becomes `available`
   again. Check `GET /api/equipment/{id}` with your equipment ID to confirm.

### Try sending an SMS alert (Twilio)

`POST /api/alerts/{alert_id}/notify` sends a specific alert's message as a real
SMS to one configured fleet-manager phone number (`ALERT_PHONE_NUMBER` in
`.env`). It's a manual, on-demand action — nothing sends SMS automatically.

1. Expand **`GET /api/alerts`**, click "Try it out", click "Execute", and copy
   an `id` from any item in the response.
2. Expand **`POST /api/alerts/{alert_id}/notify`**, click "Try it out", paste
   the id into the `alert_id` field, and click "Execute".

What you see depends on whether Twilio is configured:

- **No `TWILIO_*` / `ALERT_PHONE_NUMBER` vars set** → `503 Service Unavailable`
  with a message naming the missing env vars. This is expected out of the box —
  see [step 5](#5-set-up-environment-variables) to add real credentials.
- **Credentials set, but `ALERT_PHONE_NUMBER` isn't verified** (see the
  trial-account note below) → `502 Bad Gateway` with Twilio's own error text
  in `detail`.
- **Everything configured correctly** → `200 OK` with `smsSent: true` and a
  `twilioSid` — and a real text message arrives on the phone.

> **Twilio trial accounts can only text numbers you've verified in the Twilio
> console** (Phone Numbers → Verified Caller IDs). Sending to any other
> number looks like a valid request but Twilio will reject it — that's the
> `502` case above, not a bug in this API.

### Other endpoints worth exploring

- **`POST /api/anomalies/detect`** — runs the SciPy anomaly detection across
  the whole fleet (no request body needed, just click Execute). Takes a few
  seconds. Then check **`GET /api/anomalies`** to see what it found.
- **`POST /api/search`** — natural language search. Try a body like
  `{"query": "excavators idle for more than 5 hours"}`.
- **`GET /api/alerts/digest`** — an AI-generated (or fallback) morning
  briefing summarizing today's unresolved alerts.
- **`GET /api/forecast/{site_id}`** — demand forecasting for a site, e.g.
  `S010`.

Every endpoint on the docs page shows its expected inputs, response shape, and
possible status codes — you don't need Postman or curl for any of this.

---

## Troubleshooting

**`command not found: python3` / `'python3' is not recognized`**
Python isn't installed or isn't on your PATH. Revisit [step 1](#1-install-python).
On Windows, reinstall and make sure "Add python.exe to PATH" is checked.

**`ModuleNotFoundError: No module named 'fastapi'` (or similar)**
Your virtual environment isn't activated. Re-run the `activate` command from
[step 3](#3-create-a-virtual-environment) — you need to do this every time you
open a new terminal.

**`ERROR: [Errno 48] address already in use` (or `port 8000 is already in use`)**
Something is already running on port 8000 — probably a previous server you
forgot to stop. Either:
- Stop the old one: find it and kill it —
  `lsof -ti:8000 | xargs kill -9` (macOS/Linux), or on Windows,
  `netstat -ano | findstr :8000` then `taskkill /PID <pid> /F`.
- Or just use a different port: `uvicorn main:app --reload --port 8001`
  (then use `http://localhost:8001/docs` instead).

**I edited `.env` (e.g. added `GEMINI_API_KEY`) but nothing changed**
`--reload` watches `.py` files, not `.env`. Environment variables are only
read once, when the server starts. Stop the server (`Ctrl+C` in its terminal)
and run `uvicorn main:app --reload --port 8000` again.

**AI features (search, digest, anomaly narration) return plain/generic text**
This is the deterministic fallback — it's not an error, the API still fully
works. It kicks in when `GEMINI_API_KEY` is empty, invalid, or when Google's
free-tier rate limit (5 requests/minute) is hit. If you just added a key,
make sure you restarted the server (see above).

**`POST /api/alerts/{id}/notify` returns `502` with "unverified" in the message**
Twilio trial accounts can only text numbers verified in the Twilio console
under Phone Numbers → Verified Caller IDs. Verify `ALERT_PHONE_NUMBER` there,
or upgrade the Twilio account to send to any number.

**`prisma generate` fails or hangs**
Make sure your virtual environment is activated (you should see `(.venv)` in
your prompt) and that you're running the command from inside the `backend/`
folder.

---

## Setting up a fresh database (optional)

Only needed if you're **not** using the shared team database — e.g. testing
against your own empty Neon project.

```bash
prisma migrate deploy --schema prisma/schema.prisma   # create tables + indexes
python seed.py                                        # load the CSV dataset
```

`seed.py` is a no-op if the database already has data — pass `--reset` to
wipe and reload it: `python seed.py --reset`.

---

## API reference

| Area | Routes |
|------|--------|
| Dashboard | `GET /api/dashboard/summary`, `GET /api/dashboard/map` |
| Equipment | `GET /api/equipment` (filters + pagination), `GET /api/equipment/{id}` |
| Check-in/out | `POST /api/checkout`, `POST /api/checkin` |
| Analytics | `GET /api/analytics/usage`, `GET /api/analytics/fuel`, `GET /api/analytics/overdue-risk` |
| Alerts | `GET /api/alerts`, `GET /api/alerts/digest` (Gemini), `POST /api/alerts/{id}/resolve`, `POST /api/alerts/{id}/notify` (Twilio SMS) |
| Forecast | `GET /api/forecast/{site_id}?equipmentType=&horizon=` |
| Anomalies | `POST /api/anomalies/detect`, `GET /api/anomalies`, `POST /api/anomalies/{id}/acknowledge` |
| Carbon | `GET /api/carbon/summary`, `GET /api/carbon/by-site`, `GET /api/carbon/wastage` |
| Search | `POST /api/search` (natural language → filters, via Gemini) |
| Reference data | `GET /api/sites`, `GET /api/operators`, `GET /api/rentals/recent`, `GET /api/rentals/active` |

Full request/response schemas for every endpoint are in Swagger UI at `/docs`,
or as raw OpenAPI JSON at `/openapi.json`.

## Project structure

```
backend/
├── main.py              # FastAPI app + lifespan (connects Prisma, fits ML baselines)
├── config.py            # Env vars + business constants
├── db.py                # Prisma client singleton
├── seed.py              # CSV → Neon seeder
├── prisma/schema.prisma # DB schema (+ migrations/)
├── routers/             # One router per API area
├── ml/                  # SciPy anomaly detector, demand forecaster, overdue predictor
├── ai/gemini_client.py  # Gemini integration with deterministic fallbacks
├── notifications/twilio_client.py # Twilio SMS integration, degrades to 503 without credentials
└── utils/               # geo, carbon, serializers
```
