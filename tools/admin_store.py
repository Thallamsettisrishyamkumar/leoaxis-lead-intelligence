"""
Dynamic admin management — lets an existing admin add or remove other
admins from within the app itself, on top of the "bootstrap" admin list
configured via the ADMIN_EMAILS environment variable / Streamlit secret.

Two tiers, kept deliberately distinct:
- Configured admins (ADMIN_EMAILS in .env/secrets): the permanent,
  server-side admin list. Cannot be removed from within the app — that
  would require editing the deployment config, which is intentional
  (a safeguard against a compromised session locking out the real owner).
- Added admins (this file, data/admins.json): admins granted access from
  inside the app by an existing admin. Can be added or removed by any
  current admin, with a small audit trail (who added whom, and when).
"""

import json
import os
import re
from datetime import datetime

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
ADMINS_PATH = os.path.join(DATA_DIR, "admins.json")

EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def _load() -> list:
    if not os.path.exists(ADMINS_PATH):
        return []
    try:
        with open(ADMINS_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []


def _save(records: list) -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(ADMINS_PATH, "w", encoding="utf-8") as f:
        json.dump(records, f, indent=2)


def load_added_admins() -> list:
    """Returns the list of admin records added via the in-app dashboard
    (each: {email, added_by, added_at}), most recently added first."""
    return list(reversed(_load()))


def add_admin(email: str, added_by: str) -> tuple:
    """Adds a new admin. Returns (success: bool, message: str)."""

    email = email.strip().lower()

    if not EMAIL_PATTERN.match(email):
        return False, "Please enter a valid email address."

    records = _load()

    if any(r["email"] == email for r in records):
        return False, f"{email} is already an admin."

    records.append({
        "email": email,
        "added_by": added_by,
        "added_at": datetime.now().strftime("%d %b %Y %I:%M %p"),
    })
    _save(records)

    return True, f"{email} added as an admin."


def remove_admin(email: str) -> None:
    """Removes an admin that was added via the in-app dashboard. Has no
    effect on emails from the server-configured ADMIN_EMAILS list — those
    can only be changed by editing the deployment config directly."""

    email = email.strip().lower()
    records = [r for r in _load() if r["email"] != email]
    _save(records)