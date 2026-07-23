from tools.ai_client import generate_ai_response


def _build_local_followup(info: dict) -> str:
    """
    Deterministic, personalized follow-up email built from the actual
    analysis — used when no live AI call is available.
    """

    company = info.get("company_name", "Team")
    service = info.get("recommended_service", "a digital upgrade")
    recs = info.get("recommendations", [])
    top_issue = recs[0] if recs else None

    if top_issue:
        # Lowercase the first letter so it reads naturally mid-sentence.
        issue_line = top_issue[0].lower() + top_issue[1:] if len(top_issue) > 1 else top_issue
        body_reference = f"One thing that stood out while reviewing your site: {issue_line}"
    else:
        body_reference = "Your site is in solid shape overall — we spotted a few smaller refinements worth a look."

    return f"""Subject: A Few Notes on {company}'s Website

Hi {company} team,

Thanks for the chance to take a look at your website.

{body_reference}

Based on what we found, we'd recommend {service.lower()} as the most direct next step — it's scoped specifically to what would move the needle for your business, not a generic package.

Happy to walk you through the specifics on a short call whenever works for you.

Best regards,
LeoAxis Technologies"""


def generate_followup(info: dict) -> str:

    fallback = _build_local_followup(info)

    prompt = f"""
Write a professional, personalized follow-up email.

Company: {info.get("company_name")}
Business Type: {info.get("business_type")}
Recommended Service: {info.get("recommended_service")}
Specific Issues Found: {info.get("recommendations")}

The email should:
- Have a subject line.
- Greet the company by its actual name (not a generic "Dear Team").
- Reference at least one SPECIFIC issue from the list above, worded naturally
  (not copy-pasted verbatim), so it reads as personalized rather than generic.
- Recommend the specific service listed above, and briefly say why it fits.
- Invite them for a short call/discussion.
- End professionally, signed as LeoAxis Technologies.
- No generic filler phrases ("in today's digital world", "we hope this finds you well").

Maximum 130 words.
"""

    return generate_ai_response(prompt, fallback=fallback)


def suggest_next_action(info: dict) -> dict:
    """
    Rule-based next-best-action suggestion for the sales team.
    Deterministic (no AI call) so it's always fast and available,
    even offline.
    """

    lead_score = info.get("lead_score", 0)

    if lead_score >= 75:

        return {
            "priority": "High",
            "action": "Call within 24 hours",
            "detail": (
                "High-opportunity lead with a reachable contact channel. "
                "Route to the sales team for immediate outreach."
            )
        }

    elif lead_score >= 50:

        return {
            "priority": "Medium",
            "action": "Send the pitch + schedule a follow-up in 3 days",
            "detail": (
                "Moderate opportunity. Send the generated pitch now, "
                "then follow up if there's no response."
            )
        }

    else:

        return {
            "priority": "Low",
            "action": "Add to nurture sequence",
            "detail": (
                "Lower immediate opportunity or limited contact info. "
                "Keep in a long-term nurture list rather than a hard push."
            )
        }