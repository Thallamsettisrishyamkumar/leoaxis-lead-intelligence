TIERS = (
    (75, "PURSUE NOW", "var(--success)", "Contact within 24-48 hours"),
    (45, "NURTURE", "var(--warning)", "Add to a 2-3 week follow-up sequence"),
    (0, "LONG-TERM WATCH", "var(--text-secondary)", "Revisit next quarter"),
)


def _confidence_level(info: dict) -> str:
    """How much we actually know about this lead — a thin scrape (few
    fields populated) should get a hedged priority call, not a confident one."""

    known_fields = [
        info.get("emails"), info.get("phone_numbers"), info.get("contact_page"),
        info.get("social_media"), info.get("quality_breakdown"), info.get("meta_description"),
    ]
    populated = sum(1 for f in known_fields if f)

    if info.get("limited_scrape"):
        return "Low"
    if populated >= 4:
        return "High"
    if populated >= 2:
        return "Medium"
    return "Low"


def get_buy_recommendation(info: dict) -> dict:
    lead_score = info.get("lead_score", 0) or 0
    website_quality = info.get("website_quality_score", 0) or 0
    breakdown = info.get("quality_breakdown") or {}
    has_email = bool(info.get("emails"))
    has_phone = bool(info.get("phone_numbers"))
    has_contact_page = bool(info.get("contact_page"))
    has_social = bool(info.get("social_media"))
    has_any_contact = has_email or has_phone or has_contact_page
    has_testimonials = bool(info.get("testimonials_present"))
    has_cta = bool(info.get("cta_present"))
    recommended_service = info.get("recommended_service", "website & app development")

    decision, color, next_step = TIERS[-1][1], TIERS[-1][2], TIERS[-1][3]
    for floor, label, hue, step in TIERS:
        if lead_score >= floor:
            decision, color, next_step = label, hue, step
            break

    has_website = website_quality > 0 or info.get("has_website")
    scenario = "Existing Website" if has_website else "No Existing Website"

    confidence = _confidence_level(info)

    # --- Pros: the advantages of prioritizing this lead ---
    pros = []

    if lead_score >= 75:
        pros.append(f"Very high lead score ({lead_score}/100) — strong signal of a winnable deal.")
    elif lead_score >= 45:
        pros.append(f"Solid lead score ({lead_score}/100) — good odds of converting with the right pitch.")
    else:
        pros.append(f"Lead score is {lead_score}/100 — below the priority bar for now, but worth keeping on file.")

    if not has_website:
        pros.append("No existing website at all — a first-mover opportunity with no incumbent vendor to displace.")
    elif website_quality < 60:
        pros.append(f"Current website scores only {website_quality}/100 — an easy, visible upgrade to pitch.")

    # Pull the single weakest audit category, if we have a breakdown, as
    # the sharpest, most specific selling point.
    if breakdown:
        weakest_category = min(breakdown, key=breakdown.get)
        weakest_score = breakdown[weakest_category]
        if weakest_score < 12:
            pros.append(f"'{weakest_category}' is the weakest scored area ({weakest_score}/20) — a concrete, easy-to-show gap to open the conversation with.")

    if has_any_contact:
        channels = []
        if has_email:
            channels.append("email")
        if has_phone:
            channels.append("phone")
        if has_contact_page:
            channels.append("contact page")
        pros.append(f"Reachable via {', '.join(channels)} — outreach can start immediately, no research needed first.")

    if has_social:
        pros.append("Active social media presence suggests the business already values visibility online.")

    if not has_cta and has_website:
        pros.append("No clear call-to-action on the current site — a quick, visible win once fixed.")

    pros.append(f"Fits neatly into LeoAxis's core offering — {recommended_service}.")

    # --- Points to consider ---
    cons = []

    if lead_score < 45:
        cons.append(f"Lead score ({lead_score}/100) is on the lower side — expect a longer nurture cycle before this converts.")
    if not has_any_contact:
        cons.append("No contact channel found yet — outreach will need extra research (e.g. a direct visit or phone lookup) before the sales team can act.")
    if website_quality >= 80:
        cons.append("Existing website already scores well — position this as fine-tuning/growth, not a redesign, or the pitch will fall flat.")
    if has_testimonials and website_quality >= 60:
        cons.append("Site already shows social proof and reasonable quality — competing purely on price/features may be a harder sell here.")
    if confidence == "Low":
        cons.append("Limited data was available for this lead — treat this priority call as a starting estimate, not a firm commitment, until a human reviews it.")
    if not cons:
        cons.append("No major blockers identified for this lead.")

    return {
        "decision": decision,
        "color": color,
        "scenario": scenario,
        "next_step": next_step,
        "confidence": confidence,
        "pros": pros,
        "cons": cons,
        "lead_score": lead_score,
        "website_quality_score": website_quality,
        "company_name": info.get("company_name"),
    }


def rank_leads(infos: list) -> list:
    """
    Given a list of analyzed businesses (as returned by analyze_website or
    the synthetic no-website builder), returns them ranked high-to-low
    priority, each paired with its Buy Analysis. Used by the Nearby
    Business Finder to compare multiple real prospects in one area.
    """

    ranked = [
        {"info": info, "buy_rec": get_buy_recommendation(info)}
        for info in infos
    ]

    ranked.sort(key=lambda r: r["buy_rec"]["lead_score"], reverse=True)

    for i, r in enumerate(ranked, start=1):
        r["rank"] = i

    return ranked