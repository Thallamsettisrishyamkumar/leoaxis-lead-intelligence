from tools.ai_client import generate_ai_response


def _priority_from_score(lead_score: int) -> str:
    if lead_score >= 75:
        return "High"
    if lead_score >= 50:
        return "Medium"
    return "Low"


def _build_local_recommendation(info: dict) -> str:
    """
    Deterministic, data-driven business report used when no live AI call
    is available. Reuses website.py's own severity-tagged issues, grade,
    and executive summary directly (single source of truth) rather than
    re-deriving them from raw booleans, so the report never drifts from
    what's shown in the structured cards above it in the UI.
    """

    company = info.get("company_name", "This business")
    lead_score = info.get("lead_score", 0)
    grade = info.get("grade", "")
    service = info.get("recommended_service", "a tailored digital upgrade")
    issues = info.get("issues") or []
    strengths = info.get("strengths") or []
    executive_summary = info.get("executive_summary", "")

    # Prioritized, numbered action plan — Critical issues first, capped at
    # 3 so it reads as an actual to-do list, not another wall of bullets.
    severity_rank = {"Critical": 0, "Important": 1, "Minor": 2}
    top_actions = sorted(issues, key=lambda i: severity_rank.get(i.get("severity"), 3))[:3]

    if top_actions:
        actions_md = "\n".join(
            f"{n}. **{a['text'].split(' — ')[0].rstrip('.')}** — {a['text'].split(' — ', 1)[1] if ' — ' in a['text'] else 'this directly affects visitor conversion.'}"
            for n, a in enumerate(top_actions, start=1)
        )
    else:
        actions_md = "1. **Keep the current site fresh** — periodic content and SEO refreshes are the main lever left to pull."

    strongest_point = strengths[0] if strengths else "an existing web presence to build on."

    priority = _priority_from_score(lead_score)

    return f"""## Executive Summary
{executive_summary or f"{company} scores {info.get('website_quality_score', 0)}/100 (Grade {grade})."}

## Top 3 Quick Wins
{actions_md}

## Why This Matters
Each item above maps directly to visitors who arrive at {company}'s site and either convert into an inquiry or quietly leave for a competitor. On the positive side, {strongest_point.rstrip('.').lower()} — that's a real foundation to build the fix on top of, not a rebuild from zero.

## Recommended LeoAxis Service
**{service}** — scoped specifically to the gaps above, not a one-size-fits-all package.

## Priority
{priority}
"""


def generate_recommendation(info: dict) -> str:
    """
    Generates a business intelligence report based on website analysis.
    Uses a live AI call when available, and falls back to a fully
    data-driven local report (see _build_local_recommendation) otherwise
    — never generic boilerplate.
    """

    fallback = _build_local_recommendation(info)

    prompt = f"""
You are a senior Business Consultant at LeoAxis Technologies, writing for a business owner
who has almost no technical background and very little time — not for a developer.

Website Information

Company Name:
{info.get("company_name")}

Business Type:
{info.get("business_type")}

Website Grade:
{info.get("grade")} ({info.get("website_quality_score")}/100)

Quality Breakdown (out of 20 each):
{info.get("quality_breakdown")}

Lead Score:
{info.get("lead_score")}/100

Confirmed Strengths:
{info.get("strengths")}

Issues Found (with severity):
{info.get("issues")}

Recommended Service:
{info.get("recommended_service")}


"""

    return generate_ai_response(prompt, fallback=fallback)