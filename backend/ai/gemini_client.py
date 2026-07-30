"""Gemini API integration: NL search parsing, cost explanation, anomaly narration, alert digest.

Every feature degrades gracefully to a deterministic fallback when GEMINI_API_KEY
is not configured, so the demo works end-to-end without a key.
"""

import json
import re
from collections import defaultdict

import httpx

from config import GEMINI_API_KEY, GEMINI_MODEL

API_URL = f"https://generativelanguage.googleapis.com/v1beta/models/{{model}}:generateContent"

EQUIPMENT_TYPES = [
    "Excavator", "Crane", "Bulldozer", "Grader", "Loader",
    "Compactor", "Dump Truck", "Backhoe Loader",
]


def has_api_key() -> bool:
    return bool(GEMINI_API_KEY)


async def _call_gemini(
    system_prompt: str, user_message: str, max_tokens: int = 600, thinking_budget: int = 300
) -> str:
    """
    max_tokens must leave headroom beyond thinking_budget: Gemini's 2.5+/3.x models spend
    part of maxOutputTokens on an internal "thinking" pass before writing the reply, so a
    tight max_tokens (e.g. 150) can be entirely consumed by reasoning and return empty text
    with finishReason=MAX_TOKENS. thinking_budget caps that reasoning spend so the rest of
    the token budget is reliably left for the actual answer.
    """
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(
            API_URL.format(model=GEMINI_MODEL),
            params={"key": GEMINI_API_KEY},
            headers={"Content-Type": "application/json"},
            json={
                "system_instruction": {"parts": [{"text": system_prompt}]},
                "contents": [{"role": "user", "parts": [{"text": user_message}]}],
                "generationConfig": {
                    "maxOutputTokens": max_tokens,
                    "thinkingConfig": {"thinkingBudget": thinking_budget},
                },
            },
        )
        response.raise_for_status()
        data = response.json()
        candidate = data["candidates"][0]
        parts = candidate.get("content", {}).get("parts", [])
        if not parts or "text" not in parts[0]:
            raise ValueError(
                f"Gemini returned no text (finishReason={candidate.get('finishReason')})"
            )
        return parts[0]["text"]


# ─── Feature 1: Natural Language Search ───

_SEARCH_SYSTEM = """You are a query parser for a construction equipment rental system.
Convert the user's natural language query into a JSON filter object.

Available filter fields:
- equipment_type: Excavator|Crane|Bulldozer|Grader|Loader|Compactor|Dump Truck|Backhoe Loader
- site_city: city name
- status: returned|returned_late|rented|overdue
- min_engine_hours, max_engine_hours: float
- min_idle_hours, max_idle_hours: float
- min_utilization_pct, max_utilization_pct: float
- min_fuel_efficiency_ratio, max_fuel_efficiency_ratio: float
- min_overdue_days: int
- min_co2_emission_kg, max_co2_emission_kg: float
- operator_assigned: true|false
- min_gps_deviation_km: float
- date_from, date_to: YYYY-MM-DD
- has_anomaly: true|false — equipment with at least one detected anomaly (use this for
  queries like "equipment with anomalies" / "flagged machines" / "no anomalies")
- anomaly_type: ghost_machine|chronic_idle|fuel_theft|rough_usage|gps_mismatch|
  never_returned|multivariate_outlier|statistical_outlier

Respond ONLY with valid JSON. No explanation, no markdown."""


async def parse_nl_query(query: str) -> dict:
    """NL query → structured filter dict. Falls back to keyword parsing without a key."""
    if not has_api_key():
        return _fallback_parse(query)

    try:
        result = await _call_gemini(_SEARCH_SYSTEM, query, max_tokens=600, thinking_budget=200)
        result = result.strip()
        result = re.sub(r"^```(?:json)?|```$", "", result, flags=re.MULTILINE).strip()
        return json.loads(result)
    except Exception:
        return _fallback_parse(query)


def _fallback_parse(query: str) -> dict:
    """Deterministic keyword parser used when Gemini is unavailable."""
    q = query.lower()
    filters: dict = {}

    for etype in EQUIPMENT_TYPES:
        if etype.lower().rstrip("s") in q:
            filters["equipment_type"] = etype
            break

    for status in ("returned_late", "overdue", "rented", "returned"):
        if status.replace("_", " ") in q or status in q:
            filters["status"] = status
            break

    if "ghost" in q or "no operator" in q or "unassigned" in q:
        filters["operator_assigned"] = False

    anomaly_type_keywords = {
        "ghost_machine": ("ghost",),
        "chronic_idle": ("chronic idle",),
        "fuel_theft": ("fuel theft", "stealing fuel"),
        "rough_usage": ("rough usage", "rough handling"),
        "gps_mismatch": ("gps mismatch", "gps anomaly"),
        "never_returned": ("never returned", "missing machine"),
    }
    matched_type = next(
        (t for t, kws in anomaly_type_keywords.items() if any(kw in q for kw in kws)), None
    )
    if matched_type:
        filters["anomaly_type"] = matched_type
    elif "anomal" in q or "flagged" in q:
        filters["has_anomaly"] = True

    m = re.search(r"idle\D{0,20}(\d+(?:\.\d+)?)", q)
    if m:
        filters["min_idle_hours"] = float(m.group(1))

    m = re.search(r"utili[sz]ation\D{0,20}(\d+(?:\.\d+)?)", q)
    if m:
        if "below" in q or "under" in q or "less" in q or "<" in q:
            filters["max_utilization_pct"] = float(m.group(1))
        else:
            filters["min_utilization_pct"] = float(m.group(1))

    m = re.search(r"overdue\D{0,20}(\d+)\s*day", q)
    if m:
        filters["min_overdue_days"] = int(m.group(1))
        filters["status"] = "overdue"

    m = re.search(r"(?:deviation|away|far)\D{0,20}(\d+(?:\.\d+)?)\s*km", q)
    if m:
        filters["min_gps_deviation_km"] = float(m.group(1))

    # City detection: any capitalized token in original query that isn't an equipment word
    for city in re.findall(r"(?:in|at|near)\s+([A-Za-z][A-Za-z ]{2,20}?)(?:\s|$|,)", query):
        city = city.strip().title()
        if city and city.split()[0] not in [t.split()[0] for t in EQUIPMENT_TYPES]:
            filters["site_city"] = city
            break

    return filters


# ─── Feature 2: Cost Explanation Cards ───

async def explain_cost(site_summary: dict) -> str:
    system = """You are a fleet cost analyst. Given rental data for a site,
write ONE sentence explaining the biggest cost driver and ONE sentence
suggesting a specific action with the savings amount. Keep it under 40 words
total. Use ₹ for currency. Be specific — mention machine types and counts."""

    if not has_api_key():
        return _fallback_cost_explanation(site_summary)
    try:
        return await _call_gemini(system, json.dumps(site_summary), max_tokens=600, thinking_budget=250)
    except Exception:
        return _fallback_cost_explanation(site_summary)


def _fallback_cost_explanation(s: dict) -> str:
    parts = []
    if s.get("idle_cost"):
        parts.append(
            f"₹{s['idle_cost']:,} of the total ₹{s.get('total_cost', 0):,} comes from "
            f"{s.get('idle_machines', 0)} underutilized machines."
        )
    if s.get("overdue_cost"):
        parts.append(
            f"{s.get('overdue_count', 0)} overdue rentals have accumulated "
            f"₹{s['overdue_cost']:,} in penalties — prioritize their return."
        )
    return " ".join(parts) or "Costs are within normal range for this period."


# ─── Feature 3: Anomaly Narration ───

async def narrate_anomaly(anomaly: dict) -> str:
    system = """You are a fleet intelligence assistant. Given anomaly detection data,
write a 2-3 sentence explanation that a non-technical fleet manager would understand.
Include: what's wrong, how much it's costing, and what action to take.
Use ₹ for currency. Be direct and specific."""

    if not has_api_key():
        return anomaly.get("reason", "Anomaly detected.")
    try:
        return await _call_gemini(system, json.dumps(anomaly), max_tokens=800, thinking_budget=300)
    except Exception:
        return anomaly.get("reason", "Anomaly detected.")


# ─── Feature 5: Business Advisor narration ───

_ADVISOR_SYSTEM = """You are a fleet operations advisor briefing a busy site manager.
Rewrite the recommendation's reasoning as 2-3 direct sentences they can act on.

HARD RULE: use ONLY figures that appear in the JSON you are given. Never invent, recompute,
round differently, or infer a number that is not present. If a figure is not in the input,
do not mention it. The numbers have already been verified against the database — your job is
wording, not arithmetic.

Lead with why this matters, then the action. Use ₹ for currency. No preamble, no bullet points."""


async def narrate_recommendation(recommendation: dict) -> str:
    """Rewrite a recommendation's `reason` in plainer language, leaving every figure untouched.

    Falls back to the deterministic reason when Gemini is unavailable, so the endpoint behaves
    identically with and without an API key.
    """
    fallback = recommendation.get("reason", "")
    if not has_api_key():
        return fallback

    # Send only what the prose may draw on — never the scoring internals.
    payload = {
        "title": recommendation.get("title"),
        "reason": fallback,
        "impact": recommendation.get("impact", {}),
        "metrics": recommendation.get("evidence", {}).get("metrics", []),
    }
    try:
        text = await _call_gemini(
            _ADVISOR_SYSTEM, json.dumps(payload), max_tokens=800, thinking_budget=300
        )
        return text.strip() or fallback
    except Exception:
        return fallback


# ─── Feature 4: Alert Digest ───

async def generate_alert_digest(alerts: list) -> str:
    system = """You are a fleet operations assistant generating a morning briefing.
Group the alerts by root cause (same site, same issue type, related machines).
Write a concise 3-4 sentence digest. Prioritize by severity — lead with any
critical/high severity items before routine return reminders.
Mention specific equipment IDs and site names.

HARD RULE on money: most alerts here (return reminders, return-due notices) have no
associated cost — do not invent a ₹ figure for them or state a "total exposure" unless
you are summing real overdue_penalty_inr values that are actually present in the data.
If no alert has overdue_penalty_inr, do not mention money at all."""

    if not has_api_key():
        return _fallback_digest(alerts)
    try:
        return await _call_gemini(system, json.dumps(alerts[:20]), max_tokens=1600, thinking_budget=400)
    except Exception:
        return _fallback_digest(alerts)


def _fallback_digest(alerts: list) -> str:
    if not alerts:
        return "No unresolved alerts today. Fleet is operating normally."

    by_type = defaultdict(list)
    for a in alerts:
        by_type[a.get("alert_type", "other")].append(a)

    parts = [f"You have {len(alerts)} unresolved alerts across {len(by_type)} categories."]
    labels = {
        "overdue": "overdue machines",
        "return_due": "returns due today",
        "return_reminder": "returns due within 3 days",
        "anomaly": "anomaly alerts",
    }
    for atype, items in sorted(by_type.items(), key=lambda kv: -len(kv[1])):
        ids = ", ".join(sorted({i.get("equipment_id", i.get("rental_id", "?")) for i in items})[:5])
        parts.append(f"{len(items)} {labels.get(atype, atype)} ({ids}).")
    return " ".join(parts)
