"""
WhatsApp delivery — sends a message (with the shareable report link,
since WhatsApp template messages can't carry raw PDF attachments from a
sandbox number) via the Twilio WhatsApp API, using plain HTTP (no twilio
SDK dependency needed — one less package to install).

Configure via .env:
    TWILIO_ACCOUNT_SID=ACxxxxxxxx
    TWILIO_AUTH_TOKEN=your_auth_token
    TWILIO_WHATSAPP_FROM=whatsapp:+14155238886   (Twilio sandbox number, or your approved sender)

Setup notes:
    - The Twilio Sandbox is free and works immediately for testing, but
      the recipient must first send the sandbox's join code to the
      sandbox number once.
    - A production WhatsApp Business sender needs Meta Business
      verification, which can take a few days — start that early.
"""

import requests

from tools.config import get_secret

TWILIO_ACCOUNT_SID = get_secret("TWILIO_ACCOUNT_SID")
TWILIO_AUTH_TOKEN = get_secret("TWILIO_AUTH_TOKEN")
TWILIO_WHATSAPP_FROM = get_secret("TWILIO_WHATSAPP_FROM")

TWILIO_API_URL = "https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"


def is_configured() -> bool:
    return bool(TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN and TWILIO_WHATSAPP_FROM)


def _normalize_number(number: str) -> str:
    number = (number or "").strip().replace(" ", "").replace("-", "")
    if not number:
        return ""
    if not number.startswith("+"):
        number = "+" + number
    return f"whatsapp:{number}"


def send_whatsapp_message(to_number: str, message: str) -> dict:
    """
    Returns {"success": True} or {"success": False, "error": "..."}.
    Never raises — callers should check the "success" key.
    """

    if not is_configured():
        return {
            "success": False,
            "error": "WhatsApp isn't set up yet — add TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, "
                     "and TWILIO_WHATSAPP_FROM to your .env file (see tools/whatsapp_sender.py for setup notes).",
        }

    to_whatsapp = _normalize_number(to_number)
    if not to_whatsapp:
        return {"success": False, "error": "No valid recipient phone number."}

    try:
        resp = requests.post(
            TWILIO_API_URL.format(sid=TWILIO_ACCOUNT_SID),
            data={"From": TWILIO_WHATSAPP_FROM, "To": to_whatsapp, "Body": message},
            auth=(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN),
            timeout=15,
        )

        if resp.status_code in (200, 201):
            return {"success": True}

        try:
            err = resp.json().get("message", resp.text)
        except Exception:
            err = resp.text

        return {"success": False, "error": f"Twilio error ({resp.status_code}): {err}"}

    except Exception as e:
        return {"success": False, "error": str(e)}
