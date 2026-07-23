"""
ROI / Revenue Projection Estimator — rule-based, offline, deterministic.

Turns a website audit (from tools/website.py or a synthetic no-website
lead) into a plain-English revenue opportunity estimate: how many more
enquiries/customers a better website could plausibly generate. This is
explicitly framed as an ESTIMATE built on stated assumptions, never a
guarantee — the numbers exist to make the pitch concrete, not to be
quoted as fact.
"""

# Rough monthly footfall/enquiry-volume assumptions by business category —
# deliberately conservative, mid-market numbers for a small/local business,
# not a national chain. Editable here in one place.
CATEGORY_ASSUMPTIONS = {
    "Restaurant": {"monthly_customers": 1200, "avg_ticket": 450, "label": "diners"},
    "Retail": {"monthly_customers": 900, "avg_ticket": 800, "label": "customers"},
    "Healthcare": {"monthly_customers": 500, "avg_ticket": 600, "label": "patients"},
    "Construction": {"monthly_customers": 15, "avg_ticket": 45000, "label": "projects"},
    "Education": {"monthly_customers": 60, "avg_ticket": 8000, "label": "enrolments"},
    "Other": {"monthly_customers": 400, "avg_ticket": 500, "label": "customers"},
}

# How much of a category's monthly volume plausibly originates from
# online discovery (search, maps, social) vs. pure foot traffic/referral —
# this is the share a website upgrade can actually move.
ONLINE_DISCOVERY_SHARE = 0.30


def estimate_roi(info: dict) -> dict:
    """
    Args:
        info: the analyzed-lead dict (from analyze_website or the
              synthetic no-website builder) — uses business_type and
              website_quality_score.

    Returns a dict with the projection and the assumptions behind it,
    always including a `disclaimer` field the UI must display alongside
    any number produced here.
    """

    category = info.get("business_type") or "Other"
    assumptions = CATEGORY_ASSUMPTIONS.get(category, CATEGORY_ASSUMPTIONS["Other"])

    website_quality = info.get("website_quality_score", 0) or 0

    # Current quality determines how much "online discovery" volume is
    # likely being lost today — a 0-quality (no website) site is assumed
    # to be capturing almost none of it; a strong site is assumed to
    # already capture most of what's realistically available.
    current_capture_rate = min(0.9, max(0.05, website_quality / 100))
    target_capture_rate = 0.85  # what a well-built LeoAxis site targets

    online_pool = assumptions["monthly_customers"] * ONLINE_DISCOVERY_SHARE

    current_online_customers = online_pool * current_capture_rate
    target_online_customers = online_pool * target_capture_rate

    added_customers = max(0, round(target_online_customers - current_online_customers))
    added_monthly_revenue = added_customers * assumptions["avg_ticket"]

    # Present a range (±25%) rather than a single hard number — reads as
    # an honest estimate, not a promise.
    low = round(added_monthly_revenue * 0.75)
    high = round(added_monthly_revenue * 1.25)

    return {
        "category": category,
        "assumed_monthly_volume": assumptions["monthly_customers"],
        "customer_label": assumptions["label"],
        "assumed_avg_ticket": assumptions["avg_ticket"],
        "current_website_quality": website_quality,
        "estimated_added_customers_monthly": added_customers,
        "estimated_added_revenue_monthly_low": low,
        "estimated_added_revenue_monthly_high": high,
        "estimated_added_revenue_annual_low": low * 12,
        "estimated_added_revenue_annual_high": high * 12,
        "assumptions": [
            f"Assumes roughly {assumptions['monthly_customers']} {assumptions['label']}/month typical for a "
            f"{category.lower()} business of this size.",
            f"Assumes about {int(ONLINE_DISCOVERY_SHARE * 100)}% of that volume originates from online discovery "
            f"(search, maps, social) rather than pure foot traffic or referral.",
            f"Assumes an average transaction/engagement value of roughly ₹{assumptions['avg_ticket']:,}.",
            "These are planning-level estimates based on general category benchmarks, not a guarantee — "
            "actual results depend on execution, marketing spend, and local market conditions.",
        ],
        "disclaimer": (
            "Estimated figures only, based on stated assumptions — not a "
            "guarantee of results."
        ),
    }
