"""Twilio SMS integration: manual alert notifications.

Degrades gracefully like ai/gemini_client.py — every call checks credentials
first, and network/API errors are caught rather than propagated as 500s, so
the caller (the /notify endpoint) can turn either case into a clear HTTP
response instead of crashing or silently going nowhere.
"""

import httpx

from config import (
    ALERT_PHONE_NUMBER,
    TWILIO_ACCOUNT_SID,
    TWILIO_AUTH_TOKEN,
    TWILIO_FROM_NUMBER,
)

API_URL = "https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"


def has_credentials() -> bool:
    return bool(TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN and TWILIO_FROM_NUMBER and ALERT_PHONE_NUMBER)


async def send_sms(body: str) -> dict:
    """Send `body` as an SMS to the configured ALERT_PHONE_NUMBER.

    Never raises. Return shape (all keys always present):
      {"sent": True,  "sid": "SM...", "status": "queued", "to": "+91...", "detail": None}
      {"sent": False, "sid": None, "status": None, "to": ALERT_PHONE_NUMBER, "detail": "<reason>"}
    """
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                API_URL.format(sid=TWILIO_ACCOUNT_SID),
                auth=(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN),
                data={"To": ALERT_PHONE_NUMBER, "From": TWILIO_FROM_NUMBER, "Body": body},
            )
        data = response.json()
        if response.status_code in (200, 201):
            return {
                "sent": True,
                "sid": data.get("sid"),
                "status": data.get("status"),
                "to": ALERT_PHONE_NUMBER,
                "detail": None,
            }
        # Twilio's error body shape: {"code": 21211, "message": "...", "more_info": "..."}
        detail = data.get("message") or f"Twilio returned HTTP {response.status_code}"
        return {"sent": False, "sid": None, "status": None, "to": ALERT_PHONE_NUMBER, "detail": detail}
    except Exception as exc:
        return {"sent": False, "sid": None, "status": None, "to": ALERT_PHONE_NUMBER, "detail": str(exc)}
