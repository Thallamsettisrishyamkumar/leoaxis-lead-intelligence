"""
Unified lead history storage — builds on the existing data/history.jsonl
log (one line per analyzed lead) and adds the pieces a sales team needs
to actually work a pipeline instead of a one-shot score:

- A stable `id` + `status` (New / Contacted / Nurture / Won / Lost) per lead
- A computed `due_date` (from the Buy Analysis decision) so overdue
  follow-ups can be queued and surfaced on the Admin Dashboard
- Duplicate/re-scan detection (same email + same site analyzed recently)
- CSV export of the whole lead list
- An optional "PURSUE NOW" email alert to the configured admins

Older history.jsonl lines written before this module existed won't have
an `id`/`status`/`due_date` — they're read back with sensible defaults
(status "New", no due date) rather than breaking anything.
"""

import csv
import io
import json
import os
import uuid
from datetime import datetime, timedelta

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
HISTORY_PATH = os.path.join(DATA_DIR, "history.jsonl")

STATUS_OPTIONS = ["New", "Contacted", "Nurture", "Won", "Lost"]
OPEN_STATUSES = ("New", "Contacted", "Nurture")  # not yet closed out

# Days until follow-up is "due", based on the Buy Analysis decision —
# mirrors the urgency already implied by tools/buy_advisor.py's tiers.
DUE_DAYS_BY_DECISION = {
    "PURSUE NOW": 1,
    "NURTURE": 5,
    "LONG-TERM WATCH": 21,
}


def new_lead_id() -> str:
    return uuid.uuid4().hex[:12]


def compute_due_date(decision: str, from_dt: datetime = None) -> str:
    from_dt = from_dt or datetime.now()
    days = DUE_DAYS_BY_DECISION.get(decision, 7)
    return (from_dt + timedelta(days=days)).strftime("%Y-%m-%d")


def save_history_record(email: str, info: dict, decision: str) -> dict:
    """Extended version of the original save_history — same file, richer
    record. Returns the record that was written (includes the new `id`,
    useful if the caller wants to act on it immediately, e.g. trigger an
    alert)."""

    os.makedirs(DATA_DIR, exist_ok=True)
    now = datetime.now()
    record = {
        "id": new_lead_id(),
        "email": email,
        "company_name": info.get("company_name"),
        "business_type": info.get("business_type"),
        "final_url": (info.get("final_url") or info.get("website_url") or "").strip(),
        "lead_score": info.get("lead_score", 0),
        "website_quality_score": info.get("website_quality_score", 0),
        "decision": decision,
        "status": "New",
        "analyzed_at": now.strftime("%d %b %Y %I:%M %p"),
        "analyzed_at_iso": now.isoformat(),
        "due_date": compute_due_date(decision, now),
    }
    with open(HISTORY_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")
    return record


def _normalize_url(url: str) -> str:
    return (url or "").strip().lower().rstrip("/").replace("https://", "").replace("http://", "").replace("www.", "")


def load_all_leads() -> list:
    """Reads every history record (all users) — used by the Admin
    Dashboard's follow-up queue and CSV export."""

    if not os.path.exists(HISTORY_PATH):
        return []
    records = []
    with open(HISTORY_PATH, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except Exception:
                continue
            rec.setdefault("id", None)
            rec.setdefault("status", "New")
            rec.setdefault("due_date", None)
            records.append(rec)
    return records


def load_history(email: str) -> list:
    """Same as load_all_leads but scoped to one user — drop-in replacement
    for the original app.py load_history()."""

    email = (email or "").strip().lower()
    return [r for r in load_all_leads() if (r.get("email") or "").strip().lower() == email]


def find_recent_duplicate(email: str, final_url: str, company_name: str = "", within_days: int = 7) -> dict:
    """Returns the most recent prior analysis of the same site by the same
    user within `within_days`, or None. Matches on normalized domain when
    available, falling back to an exact company-name match (case-insensitive)
    for leads that don't have a URL (e.g. some no-website flows)."""

    email = (email or "").strip().lower()
    target_url = _normalize_url(final_url)
    target_name = (company_name or "").strip().lower()
    cutoff = datetime.now() - timedelta(days=within_days)

    best = None
    for rec in load_all_leads():
        if (rec.get("email") or "").strip().lower() != email:
            continue
        iso = rec.get("analyzed_at_iso")
        if not iso:
            continue
        try:
            when = datetime.fromisoformat(iso)
        except Exception:
            continue
        if when < cutoff:
            continue

        rec_url = _normalize_url(rec.get("final_url", ""))
        rec_name = (rec.get("company_name") or "").strip().lower()

        matched = (target_url and rec_url and rec_url == target_url) or \
                  (not target_url and target_name and rec_name == target_name)
        if matched and (best is None or when > datetime.fromisoformat(best["analyzed_at_iso"])):
            best = rec

    return best


def update_status(lead_id: str, new_status: str) -> bool:
    """Rewrites history.jsonl with one record's status changed. Returns
    False if the id wasn't found or the file doesn't exist."""

    if not lead_id or not os.path.exists(HISTORY_PATH):
        return False

    found = False
    lines = []
    with open(HISTORY_PATH, "r", encoding="utf-8") as f:
        for line in f:
            stripped = line.strip()
            if not stripped:
                continue
            try:
                rec = json.loads(stripped)
            except Exception:
                lines.append(line.rstrip("\n"))
                continue
            if rec.get("id") == lead_id:
                rec["status"] = new_status
                found = True
            lines.append(json.dumps(rec))

    if found:
        with open(HISTORY_PATH, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    return found


def followups_due(as_of: str = None) -> list:
    """Leads that are still open (not Won/Lost) and due today or overdue,
    sorted with the most overdue first. Skips legacy records with no
    due_date (created before this feature existed)."""

    as_of = as_of or datetime.now().strftime("%Y-%m-%d")
    due = [
        r for r in load_all_leads()
        if r.get("due_date") and r.get("status", "New") in OPEN_STATUSES and r["due_date"] <= as_of
    ]
    return sorted(due, key=lambda r: r["due_date"])


def export_csv(records: list) -> bytes:
    """Serializes a list of lead records to CSV bytes for download."""

    columns = [
        "company_name", "business_type", "final_url", "lead_score",
        "website_quality_score", "decision", "status", "due_date",
        "analyzed_at", "email",
    ]
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()
    for r in records:
        writer.writerow(r)
    return buffer.getvalue().encode("utf-8")