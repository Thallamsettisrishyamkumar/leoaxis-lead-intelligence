import json
import os
from collections import Counter, defaultdict
from datetime import datetime

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
PAGEVIEWS_PATH = os.path.join(DATA_DIR, "pageviews.jsonl")


def log_page_view(email: str, page: str) -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    record = {
        "email": email,
        "page": page,
        "date": datetime.now().strftime("%Y-%m-%d"),
        "timestamp": datetime.now().strftime("%d %b %Y %I:%M %p"),
    }
    try:
        with open(PAGEVIEWS_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")
    except Exception:
        pass  # analytics logging should never break the app


def _read_jsonl(path: str) -> list:
    if not os.path.exists(path):
        return []
    records = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                records.append(json.loads(line))
            except Exception:
                continue
    return records


def get_admin_summary() -> dict:
    """
    Aggregates all local data files into the numbers/charts the Admin
    Dashboard needs. Safe to call even if some files don't exist yet.
    """

    pageviews = _read_jsonl(PAGEVIEWS_PATH)
    signups = _read_jsonl(os.path.join(DATA_DIR, "signups.jsonl"))
    enquiries = _read_jsonl(os.path.join(DATA_DIR, "enquiries.jsonl"))
    history = _read_jsonl(os.path.join(DATA_DIR, "history.jsonl"))
    report_views = _read_jsonl(os.path.join(DATA_DIR, "report_views.jsonl"))

    total_views = len(pageviews)
    unique_visitors = len({pv.get("email") for pv in pageviews if pv.get("email")})

    views_by_page = Counter(pv.get("page", "Unknown") for pv in pageviews)
    views_by_day = Counter(pv.get("date", "Unknown") for pv in pageviews)

    total_signups = len(signups)
    total_enquiries = len(enquiries)
    total_analyses = len(history)

    decisions_breakdown = Counter(h.get("decision", "Unknown") for h in history)

    business_type_breakdown = Counter(h.get("business_type", "Unknown") for h in history)

    enquiry_type_breakdown = Counter(e.get("type", "Unknown") for e in enquiries)

    avg_lead_score = (
        round(sum(h.get("lead_score", 0) for h in history) / len(history), 1)
        if history else 0
    )

    avg_website_quality = (
        round(sum(h.get("website_quality_score", 0) for h in history) / len(history), 1)
        if history else 0
    )

    # --- Conversion funnel: signups -> ran an analysis -> found a hot lead ---
    active_users = {h.get("email") for h in history if h.get("email")}
    pursue_now_count = sum(1 for h in history if h.get("decision") == "PURSUE NOW")

    activation_rate = round((len(active_users) / total_signups) * 100, 1) if total_signups else 0

    funnel = {
        "Signed Up": total_signups,
        "Ran an Analysis": len(active_users),
        "Found a Hot Lead": len({h.get("email") for h in history if h.get("email") and h.get("decision") == "PURSUE NOW"}),
    }

    # --- Top leads leaderboard: the hottest opportunities found, across all users ---
    top_leads = sorted(history, key=lambda h: h.get("lead_score", 0), reverse=True)[:10]

    signups_by_day = Counter(
        s.get("signed_in_at", s.get("created_at", ""))[:11].strip() for s in signups if s.get("signed_in_at") or s.get("created_at")
    )

    # --- Shared report engagement: how many prospects actually opened their link ---
    reports_opened = len({rv.get("report_id") for rv in report_views if rv.get("report_id")})
    total_report_opens = len(report_views)
    recent_report_views = list(reversed(report_views))[:10]

    return {
        "total_views": total_views,
        "unique_visitors": unique_visitors,
        "views_by_page": dict(views_by_page),
        "views_by_day": dict(sorted(views_by_day.items())),
        "total_signups": total_signups,
        "total_enquiries": total_enquiries,
        "total_analyses": total_analyses,
        "decisions_breakdown": dict(decisions_breakdown),
        "business_type_breakdown": dict(business_type_breakdown),
        "enquiry_type_breakdown": dict(enquiry_type_breakdown),
        "avg_lead_score": avg_lead_score,
        "avg_website_quality": avg_website_quality,
        "activation_rate": activation_rate,
        "pursue_now_count": pursue_now_count,
        "funnel": funnel,
        "top_leads": top_leads,
        "recent_signups": list(reversed(signups))[:10],
        "recent_enquiries": list(reversed(enquiries))[:10],
        "recent_analyses": list(reversed(history))[:10],
        "reports_opened": reports_opened,
        "total_report_opens": total_report_opens,
        "recent_report_views": recent_report_views,
    }