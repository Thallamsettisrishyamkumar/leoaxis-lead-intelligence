"""
AI Website Mockup — generates a quick, self-contained HTML homepage
preview for a lead, so the sales pitch can show "here's roughly what
your new site could look like" instead of only describing it in words.

Copy (headline/subhead/sections) comes from the AI client when a key is
configured, with a deterministic offline fallback otherwise — same
pattern as recommendation.py / pitch_generator.py. The HTML/CSS template
itself is always local (no image generation dependency), so this works
the same with or without an API key.
"""

import json
import re

from tools.ai_client import generate_ai_response

# Simple category -> palette so the mockup at least looks tailored,
# without needing a real design system.
CATEGORY_PALETTES = {
    "Restaurant": {"primary": "#B0212C", "accent": "#D9A441", "bg": "#FFF8F0"},
    "Retail": {"primary": "#1F4B99", "accent": "#F2A93B", "bg": "#F7F9FC"},
    "Healthcare": {"primary": "#0E7C66", "accent": "#3FB8AF", "bg": "#F2FBF9"},
    "Construction": {"primary": "#2B2B2B", "accent": "#E8A33D", "bg": "#F5F5F3"},
    "Education": {"primary": "#4B2E83", "accent": "#C9A227", "bg": "#FAF8FF"},
    "Other": {"primary": "#33475B", "accent": "#5C9EAD", "bg": "#F7F9FA"},
}


def _fallback_copy(business_name: str, category: str) -> dict:
    return {
        "headline": f"{business_name}",
        "subheadline": f"Trusted {category.lower()} services, now easier to find and book online.",
        "sections": [
            {"title": "About Us", "body": f"{business_name} has served the local community with quality and care. This section introduces your story, mission, and what sets you apart."},
            {"title": "What We Offer", "body": "A clear list of your core services or products, written so a new visitor understands your value in seconds."},
            {"title": "Why Choose Us", "body": "Reviews, credentials, years in business, or anything that builds trust with a first-time visitor."},
        ],
        "cta": "Contact Us Today",
    }


def _generate_copy(business_name: str, category: str) -> dict:
    prompt = (
        f"Write homepage website copy for a business called '{business_name}' in the "
        f"'{category}' category. Return ONLY valid JSON, no markdown fences, no preamble, "
        "matching exactly this shape: "
        '{"headline": "...", "subheadline": "...", '
        '"sections": [{"title": "...", "body": "..."}, {"title": "...", "body": "..."}, {"title": "...", "body": "..."}], '
        '"cta": "..."}. '
        "Keep each section body under 35 words. Keep it realistic and specific to the business type, not generic filler."
    )

    fallback = json.dumps(_fallback_copy(business_name, category))
    raw = generate_ai_response(prompt, fallback=fallback)

    cleaned = re.sub(r"```json|```", "", raw or "").strip()

    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict) and "headline" in parsed and "sections" in parsed:
            return parsed
    except Exception:
        pass

    return _fallback_copy(business_name, category)


def generate_mockup(business_name: str, category: str) -> dict:
    """Returns {"copy": {...}, "palette": {...}, "html": "<full standalone HTML string>"}."""

    palette = CATEGORY_PALETTES.get(category, CATEGORY_PALETTES["Other"])
    copy = _generate_copy(business_name, category)

    sections_html = "".join(
        f"""
        <section style="padding:36px 24px;border-top:1px solid rgba(0,0,0,0.06);">
          <h2 style="margin:0 0 10px 0;color:{palette['primary']};font-family:Georgia,serif;">{s.get('title','')}</h2>
          <p style="margin:0;color:#444;line-height:1.6;max-width:640px;">{s.get('body','')}</p>
        </section>
        """
        for s in copy.get("sections", [])
    )

    html = f"""
    <div style="font-family:'Segoe UI',Helvetica,Arial,sans-serif;background:{palette['bg']};border-radius:10px;overflow:hidden;border:1px solid rgba(0,0,0,0.08);">
      <header style="background:{palette['primary']};color:#fff;padding:54px 24px;text-align:center;">
        <h1 style="margin:0 0 10px 0;font-family:Georgia,serif;font-size:34px;">{copy.get('headline','')}</h1>
        <p style="margin:0 0 22px 0;opacity:0.9;font-size:16px;">{copy.get('subheadline','')}</p>
        <span style="display:inline-block;background:{palette['accent']};color:#1a1a1a;padding:10px 22px;
                     border-radius:6px;font-weight:600;">{copy.get('cta','Contact Us')}</span>
      </header>
      {sections_html}
      <footer style="padding:18px 24px;text-align:center;color:#888;font-size:12px;border-top:1px solid rgba(0,0,0,0.06);">
        AI-generated concept mockup by LeoAxis Technologies — not a final design.
      </footer>
    </div>
    """

    return {"copy": copy, "palette": palette, "html": html}
