from tools.ai_client import generate_ai_response


def _build_local_pitch(info: dict) -> str:
    """
    Deterministic, persuasive sales pitch built entirely from the actual
    analysis — used when no live AI call is available. AIDA-style
    (Attention, Interest, Desire, Action), referencing the business's
    actual highest-severity issue so it reads as specific, not generic.
    """

    company = info.get("company_name", "your business")
    quality = info.get("website_quality_score", 0)
    grade = info.get("grade", "")
    service = info.get("recommended_service", "a tailored digital upgrade")
    recs = info.get("recommendations", [])  # guaranteed severity-sorted by website.py
    has_website = quality > 0 or info.get("final_url")

    top_issue = recs[0] if recs else None

    if has_website:
        opening = (
            f"We took a close look at {company}'s website — it scores {quality}/100 "
            f"(Grade {grade}) across the areas that decide whether a visitor becomes "
            f"a customer or leaves for a competitor."
        )
    else:
        opening = (
            f"{company} doesn't appear to have an active website yet — which means every customer "
            f"searching online right now is finding a competitor instead."
        )

    if top_issue:
        lowered_issue = top_issue[0].lower() + top_issue[1:] if len(top_issue) > 1 else top_issue
        interest = f"The single biggest gap we found: {lowered_issue}"
    else:
        interest = "Even a strong site benefits from a periodic refresh to keep pace with visitor expectations."

    desire = (
        f"LeoAxis Technologies builds exactly this kind of fix as {service.lower()} — "
        f"a scoped, practical upgrade rather than a full rebuild, so {company} sees results "
        f"without disrupting what's already working."
    )

    action = (
        f"We'd like to show {company} exactly what this looks like — reply to this message "
        f"or book a short call, and we'll walk through the specific changes we'd recommend, no obligation."
    )

    return f"""{opening}

{interest}

{desire}

{action}

— LeoAxis Technologies"""


def generate_pitch(info: dict) -> str:
    """
    Generates a persuasive sales pitch based on website analysis.
    Uses a live AI call when available, and falls back to a fully
    data-driven local pitch otherwise — never generic boilerplate.
    """

    fallback = _build_local_pitch(info)

    prompt = f"""
You are a Senior Business Consultant at LeoAxis Technologies.

Prepare a persuasive, specific sales pitch for the following company. Do not write
generic filler — every sentence should reference something specific to this business.

Company Name:
{info.get("company_name")}

Business Type:
{info.get("business_type")}

Website Grade:
{info.get("grade")} ({info.get("website_quality_score")}/100)

Lead Score:
{info.get("lead_score")}/100

Recommended Service:
{info.get("recommended_service")}

Most Severe Issue Found:
{info.get("recommendations", [None])[0] if info.get("recommendations") else "None — this is already a strong site."}

Structure (AIDA):
- Attention: open with a specific, concrete observation about THIS business's online presence (use the real grade/score, not a generic line).
- Interest: name the single biggest, most fixable gap and why it costs them customers.
- Desire: explain how LeoAxis's recommended service fixes exactly that gap, and the business outcome (more leads, more trust, more conversions).
- Action: a clear, low-friction call to action (reply / book a call).

Rules:
- Use the actual company name — never a placeholder like "[Company Name]".
- Keep it under 180 words.
- No generic marketing filler ("in today's digital world...", "we understand that...").
- Sign off as "LeoAxis Technologies".
"""

    return generate_ai_response(prompt, fallback=fallback)