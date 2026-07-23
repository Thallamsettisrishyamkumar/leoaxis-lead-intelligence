"""
Competitor Comparison — runs the same website audit engine
(tools/website.analyze_website) against 1-3 competitor URLs and returns a
simple side-by-side comparison against the lead's own site/opportunity.
Reuses the exact same scoring so the comparison is apples-to-apples with
every other score shown in the app.
"""

from tools.website import analyze_website


def compare_competitors(main_info: dict, competitor_urls: list) -> dict:
    """
    Args:
        main_info: the lead's own analyzed info dict (website_quality_score
                   will be 0 if they have no site — that's fine, it just
                   means every competitor will show as ahead).
        competitor_urls: list of up to 3 URLs to scan.

    Returns:
        {"main": {...}, "competitors": [ {name, url, score, success, error?}, ... ]}
    """

    competitor_urls = [u.strip() for u in competitor_urls if u and u.strip()][:3]

    competitors = []

    for url in competitor_urls:
        result = analyze_website(url)
        if result.get("success"):
            competitors.append({
                "name": result.get("company_name", url),
                "url": result.get("final_url", url),
                "score": result.get("website_quality_score", 0),
                "grade": result.get("grade", "-"),
                "strengths": result.get("strengths", [])[:3],
                "success": True,
            })
        else:
            competitors.append({
                "name": url, "url": url, "score": None,
                "success": False, "error": result.get("error", "Couldn't scan this site."),
            })

    main_score = main_info.get("website_quality_score", 0) or 0
    valid_scores = [c["score"] for c in competitors if c["success"]]

    if valid_scores:
        avg_competitor_score = round(sum(valid_scores) / len(valid_scores), 1)
        ahead_of = sum(1 for s in valid_scores if main_score > s)
        behind = len(valid_scores) - ahead_of
    else:
        avg_competitor_score = None
        ahead_of = behind = 0

    return {
        "main_score": main_score,
        "competitors": competitors,
        "avg_competitor_score": avg_competitor_score,
        "ahead_of_count": ahead_of,
        "behind_count": behind,
        "summary": _build_summary(main_score, avg_competitor_score, ahead_of, behind, len(valid_scores)),
    }


def _build_summary(main_score, avg_score, ahead_of, behind, total) -> str:
    if avg_score is None:
        return "No competitor sites could be scanned — try different URLs."

    if main_score == 0:
        return (
            f"The competitors scanned average {avg_score}/100 — with no website at all, "
            f"this business is starting from zero against a field that already has a baseline online presence."
        )

    if behind == 0:
        return f"This site currently outscores all {total} competitor(s) scanned (avg {avg_score}/100) — position this as staying ahead, not catching up."

    if ahead_of == 0:
        return f"This site currently trails all {total} competitor(s) scanned (avg {avg_score}/100) — a clear, quantifiable gap to close."

    return f"This site is ahead of {ahead_of} and behind {behind} of the {total} competitor(s) scanned (avg {avg_score}/100)."
