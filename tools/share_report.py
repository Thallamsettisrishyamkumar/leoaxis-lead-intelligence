"""
Shareable Report Links — saves a rendered report as a standalone static
HTML file under data/shared_reports/<id>.html and returns a short ID.
app.py serves it back via a `?report=<id>` query-param route that renders
before login is required, so a prospect can open the link on their phone
(from an email or WhatsApp message) with no account needed.

Alongside the HTML, a small `<id>.meta.json` sidecar tracks whether (and
when) the prospect actually opened the link, so lead scoring/prioritizing
isn't based purely on the website's technical score — real engagement
(did they even look?) becomes visible too.

The page leads with the actual website analysis (score + what's working /
what needs attention) pulled straight from the analyzer, since that's the
substance a prospect actually cares about — the LeoAxis pitch/services/
contact info is a compact strip at the bottom, not the centerpiece.
"""

import base64
import json
import os
import re
import secrets
import time
from datetime import datetime
from urllib.parse import quote

from tools.i18n import LANGUAGES, translate_text

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
SHARED_DIR = os.path.join(DATA_DIR, "shared_reports")
VIEWS_LOG_PATH = os.path.join(DATA_DIR, "report_views.jsonl")

_LOGO_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets", "leoaxis_logo.png")
_logo_data_uri_cache = None

LEOAXIS_PHONE_DISPLAY = "+91 96180 76715"
LEOAXIS_PHONE_WA = "919618076715"
LEOAXIS_EMAIL = "info@leoaxis.com"
LEOAXIS_WEBSITE = "www.leoaxis.com"
LEOAXIS_ADDRESS = "Hyderabad, India"

# Static, fixed-vocabulary decision labels — no AI call needed since there
# are only 3 possible values (see tools/buy_advisor.py TIERS).
DECISION_LABELS = {
    "PURSUE NOW":      {"en": "PURSUE NOW",        "hi": "अभी संपर्क करें",       "te": "వెంటనే సంప్రదించండి"},
    "NURTURE":         {"en": "NURTURE",            "hi": "फॉलो-अप में रखें",      "te": "ఫాలో-అప్‌లో ఉంచండి"},
    "LONG-TERM WATCH": {"en": "LONG-TERM WATCH",     "hi": "दीर्घकालिक निगरानी",    "te": "దీర్ఘకాలిక పరిశీలన"},
}

# Score category names as they appear in tools/website.py's quality_breakdown.
CATEGORY_LABELS = {
    "SEO": {"en": "SEO", "hi": "SEO", "te": "SEO"},
    "Performance": {"en": "Performance", "hi": "परफ़ॉर्मेंस", "te": "పనితీరు"},
    "Mobile & UX": {"en": "Mobile & UX", "hi": "मोबाइल और UX", "te": "మొబైల్ & UX"},
    "Content Depth": {"en": "Content Depth", "hi": "कंटेंट गहराई", "te": "కంటెంట్ లోతు"},
    "Contactability & Trust": {"en": "Contactability & Trust", "hi": "संपर्क क्षमता और भरोसा", "te": "సంప్రదింపు & నమ్మకం"},
}

# Compact one-liners — a slim trust strip, not a full bulleted pitch card,
# so this doesn't read as a copy of any particular template.
WHY_CHOOSE_ITEMS = {
    "en": ["Custom-built, not templated", "In-house AI tooling", "Transparent pricing", "20+ live projects"],
    "hi": ["कस्टम-निर्मित, टेम्पलेट नहीं", "इन-हाउस AI टूलिंग", "पारदर्शी मूल्य निर्धारण", "20+ लाइव प्रोजेक्ट"],
    "te": ["కస్టమ్‌గా రూపొందించినది, టెంప్లేట్ కాదు", "ఇన్-హౌస్ AI టూలింగ్", "పారదర్శక ధరలు", "20+ లైవ్ ప్రాజెక్టులు"],
}

SERVICES = {
    "en": ["Web & App Development", "Digital Marketing", "AI Solutions", "IT Training & Support"],
    "hi": ["वेब और ऐप डेवलपमेंट", "डिजिटल मार्केटिंग", "AI समाधान", "IT प्रशिक्षण और सहायता"],
    "te": ["వెబ్ & యాప్ డెవలప్‌మెంట్", "డిజిటల్ మార్కెటింగ్", "AI పరిష్కారాలు", "IT శిక్షణ & మద్దతు"],
}

# Static UI copy for the report page chrome — translated once here rather
# than per-view, since these strings never change.
LABELS = {
    "en": {
        "tagline": "Empowering Your Business Through Technology",
        "buy_analysis": "Our Assessment",
        "score_title": "Website Health Score",
        "working_title": "What's Working",
        "attention_title": "Needs Attention",
        "why_choose_title": "Why LeoAxis",
        "services_title": "What We Do",
        "next_steps_title": "What happens next",
        "step1": "We review this together",
        "step2": "Free consultation call",
        "step3": "Get started",
        "cta_line": "Interested in improving this? Let's talk — no obligation.",
        "call_now": "Call Now",
        "whatsapp_us": "WhatsApp Us",
        "download_pdf": "Download PDF",
        "contact_strip_label": "Reach us",
        "footer": "Prepared by LeoAxis Technologies · This is a shared, read-only report link.",
    },
    "hi": {
        "tagline": "टेक्नोलॉजी के माध्यम से आपके व्यवसाय को सशक्त बनाना",
        "buy_analysis": "हमारा आकलन",
        "score_title": "वेबसाइट हेल्थ स्कोर",
        "working_title": "क्या अच्छा काम कर रहा है",
        "attention_title": "ध्यान देने योग्य बातें",
        "why_choose_title": "LeoAxis क्यों",
        "services_title": "हम क्या करते हैं",
        "next_steps_title": "आगे क्या होगा",
        "step1": "हम इसे साथ मिलकर देखेंगे",
        "step2": "निःशुल्क परामर्श कॉल",
        "step3": "शुरुआत करें",
        "cta_line": "इसे बेहतर बनाने में रुचि है? बात करते हैं — कोई बाध्यता नहीं।",
        "call_now": "अभी कॉल करें",
        "whatsapp_us": "व्हाट्सएप करें",
        "download_pdf": "पीडीएफ डाउनलोड करें",
        "contact_strip_label": "हमसे जुड़ें",
        "footer": "LeoAxis Technologies द्वारा तैयार · यह एक साझा, केवल-पढ़ने योग्य रिपोर्ट लिंक है।",
    },
    "te": {
        "tagline": "టెక్నాలజీ ద్వారా మీ వ్యాపారాన్ని శక్తివంతం చేయడం",
        "buy_analysis": "మా మదింపు",
        "score_title": "వెబ్‌సైట్ హెల్త్ స్కోర్",
        "working_title": "ఏమి బాగా పనిచేస్తోంది",
        "attention_title": "శ్రద్ధ అవసరమైనవి",
        "why_choose_title": "LeoAxis ఎందుకు",
        "services_title": "మేము ఏమి చేస్తాము",
        "next_steps_title": "తర్వాత ఏమి జరుగుతుంది",
        "step1": "మనం కలిసి దీన్ని సమీక్షిస్తాము",
        "step2": "ఉచిత సంప్రదింపు కాల్",
        "step3": "ప్రారంభించండి",
        "cta_line": "దీన్ని మెరుగుపరచడంలో ఆసక్తి ఉందా? మాట్లాడుకుందాం — ఎలాంటి బాధ్యత లేదు.",
        "call_now": "ఇప్పుడే కాల్ చేయండి",
        "whatsapp_us": "వాట్సాప్ చేయండి",
        "download_pdf": "PDF డౌన్‌లోడ్ చేయండి",
        "contact_strip_label": "మమ్మల్ని సంప్రదించండి",
        "footer": "LeoAxis Technologies ద్వారా తయారు చేయబడింది · ఇది భాగస్వామ్యం చేయబడిన, చదవడానికి మాత్రమే రిపోర్ట్ లింక్.",
    },
}


def _new_id() -> str:
    return f"{int(time.time())}{secrets.token_hex(3)}"


def _get_logo_data_uri() -> str:
    global _logo_data_uri_cache
    if _logo_data_uri_cache is not None:
        return _logo_data_uri_cache
    try:
        with open(_LOGO_PATH, "rb") as f:
            encoded = base64.b64encode(f.read()).decode("utf-8")
        _logo_data_uri_cache = f"data:image/png;base64,{encoded}"
    except Exception:
        _logo_data_uri_cache = ""
    return _logo_data_uri_cache


def _safe_json_attr(value: str) -> str:
    return (value or "").replace("</script", "<\\/script")


def _score_tier(score: int):
    """Returns (color, tier_word) for a 0-100 website score."""
    if score is None:
        return ("#9CA3AF", {"en": "Not scored", "hi": "स्कोर नहीं हुआ", "te": "స్కోర్ చేయలేదు"})
    if score >= 70:
        return ("#22C55E", {"en": "Strong", "hi": "मजबूत", "te": "బలంగా"})
    if score >= 40:
        return ("#F59E0B", {"en": "Needs work", "hi": "सुधार जरूरी", "te": "మెరుగుదల అవసరం"})
    return ("#EF4444", {"en": "Weak", "hi": "कमजोर", "te": "బలహీనం"})


def _translate_list(items, lang) -> list:
    """Translates a list of short strings as one block (one AI call per
    language instead of one per item) and splits back on newlines."""
    if not items:
        return []
    if lang == "en":
        return list(items)
    joined = "\n".join(items)
    translated = translate_text(joined, lang)
    parts = [p.strip() for p in translated.split("\n") if p.strip()]
    # Fall back to the English list if the split doesn't line up (AI
    # translation occasionally merges/splits lines unexpectedly).
    return parts if len(parts) == len(items) else list(items)


def _build_i18n_payload(company_name, business_type, decision, executive_summary, pros, cons) -> dict:
    payload = {}
    for lang in LANGUAGES:
        payload[lang] = {
            **LABELS.get(lang, LABELS["en"]),
            "business_type": business_type if lang == "en" else translate_text(business_type, lang),
            "decision": DECISION_LABELS.get(decision, {}).get(lang, decision),
            "executive_summary": executive_summary if lang == "en" else translate_text(executive_summary, lang),
            "pros": _translate_list(pros, lang),
            "cons": _translate_list(cons, lang),
        }
    return payload


def _score_ring_svg(score: int, color: str) -> str:
    """A small SVG ring gauge — self-contained, no JS charting library."""
    score = max(0, min(100, score or 0))
    radius = 42
    circumference = 2 * 3.14159265 * radius
    offset = circumference * (1 - score / 100)
    return f"""<svg width="110" height="110" viewBox="0 0 100 100">
      <circle cx="50" cy="50" r="{radius}" fill="none" stroke="#eee6fb" stroke-width="10"/>
      <circle cx="50" cy="50" r="{radius}" fill="none" stroke="{color}" stroke-width="10"
        stroke-linecap="round" stroke-dasharray="{circumference:.1f}" stroke-dashoffset="{offset:.1f}"
        transform="rotate(-90 50 50)"/>
      <text x="50" y="47" text-anchor="middle" font-size="22" font-weight="700" fill="#2c1a52" font-family="Segoe UI,Arial,sans-serif">{score}</text>
      <text x="50" y="63" text-anchor="middle" font-size="9" fill="#8a8a99" font-family="Segoe UI,Arial,sans-serif">/ 100</text>
    </svg>"""


def _category_bars_html(breakdown: dict, lang: str) -> str:
    if not breakdown:
        return ""
    rows = []
    for cat, val in breakdown.items():
        label = CATEGORY_LABELS.get(cat, {}).get(lang, cat)
        pct = max(0, min(100, (val / 20) * 100))
        rows.append(f"""
        <div class="cat-row">
          <div class="cat-label">{label}</div>
          <div class="cat-track"><div class="cat-fill" style="width:{pct:.0f}%;"></div></div>
          <div class="cat-val">{val}/20</div>
        </div>""")
    return "".join(rows)


def _pros_cons_html(items: list, kind: str) -> str:
    icon = "✓" if kind == "pro" else "!"
    css = "pro" if kind == "pro" else "con"
    rows = "".join(f"<li><span class='{css}-icon'>{icon}</span>{item}</li>" for item in items)
    return f"<ul class='{css}-list'>{rows}</ul>"


def save_shared_report(
    html_body: str = "",
    company_name: str = "",
    business_type: str = "",
    decision: str = "",
    executive_summary: str = "",
    pdf_bytes: bytes = None,
    website_score: int = None,
    quality_breakdown: dict = None,
    pros: list = None,
    cons: list = None,
) -> str:
    """Wraps the report content in a branded, mobile-friendly page and saves
    it as a static file. Returns the report ID to build the shareable URL
    from (?report=<id>).

    `website_score` / `quality_breakdown` / `pros` / `cons` come straight
    from the website analyzer & Buy Analysis (tools/website.py,
    tools/buy_advisor.py) so the report leads with the actual analysis,
    not just company branding.
    """

    os.makedirs(SHARED_DIR, exist_ok=True)
    report_id = _new_id()
    pros = pros or []
    cons = cons or []

    safe_name = re.sub(r"[^A-Za-z0-9 &.\-]", "", company_name)[:80]
    logo_uri = _get_logo_data_uri()
    logo_html = f"<img src='{logo_uri}' alt='LeoAxis' />" if logo_uri else ""

    i18n_payload = _build_i18n_payload(company_name, business_type, decision, executive_summary, pros, cons)
    i18n_json = _safe_json_attr(json.dumps(i18n_payload, ensure_ascii=False))

    lang_options_html = "".join(f"<option value='{code}'>{name}</option>" for code, name in LANGUAGES.items())

    wa_text = f"Hi LeoAxis, I saw the report for {company_name or 'my business'} and would like to discuss it."
    wa_link = f"https://wa.me/{LEOAXIS_PHONE_WA}?text={quote(wa_text)}"
    tel_link = f"tel:+{LEOAXIS_PHONE_WA}"

    pdf_button_html = ""
    if pdf_bytes:
        pdf_b64 = base64.b64encode(pdf_bytes).decode("utf-8")
        pdf_filename = re.sub(r"[^A-Za-z0-9_\-]", "_", f"LeoAxis_Report_{safe_name or 'Business'}")[:100] + ".pdf"
        pdf_button_html = (
            f"<a class='btn btn-ghost' download='{pdf_filename}' "
            f"href='data:application/pdf;base64,{pdf_b64}' data-i18n='download_pdf'>⬇ Download PDF</a>"
        )

    decision_default = DECISION_LABELS.get(decision, {"en": decision}).get("en", decision)
    score_color, score_tier = _score_tier(website_score)

    # Score ring + category bars aren't per-language text, so render once.
    score_section_html = ""
    if website_score is not None:
        score_section_html = f"""
        <div class="card score-card">
          <h3 data-i18n="score_title">Website Health Score</h3>
          <div class="score-flex">
            <div class="score-ring">{_score_ring_svg(website_score, score_color)}</div>
            <div class="cat-bars">{_category_bars_html(quality_breakdown, 'en')}</div>
          </div>
        </div>"""

    # Pros/cons blocks pre-rendered per language, toggled client-side.
    pros_cons_html = ""
    if pros or cons:
        pc_blocks = "".join(
            f"""<div class='lang-block' data-lang-block='pc' data-lang='{lang}' style='display:{'grid' if lang == 'en' else 'none'};'>
                  <div><h4 data-i18n='working_title'>What's Working</h4>{_pros_cons_html(i18n_payload[lang]['pros'], 'pro')}</div>
                  <div><h4 data-i18n='attention_title'>Needs Attention</h4>{_pros_cons_html(i18n_payload[lang]['cons'], 'con')}</div>
                </div>"""
            for lang in LANGUAGES
        )
        pros_cons_html = f"""
        <div class="card pros-cons-card">
          <div class="pros-cons-grid-wrap">{pc_blocks}</div>
        </div>"""

    # Compact trust strip + services chips (not a copy of any brochure
    # template — just short badges, not full descriptive cards).
    why_chips = "".join(f"<span class='chip'>{item}</span>" for item in WHY_CHOOSE_ITEMS["en"])
    service_chips = "".join(f"<span class='chip chip-alt'>{item}</span>" for item in SERVICES["en"])
    why_blocks = "".join(
        f"<div class='lang-block' data-lang-block='why' data-lang='{lang}' style='display:{'flex' if lang == 'en' else 'none'};'>"
        + "".join(f"<span class='chip'>{item}</span>" for item in WHY_CHOOSE_ITEMS.get(lang, WHY_CHOOSE_ITEMS['en']))
        + "</div>"
        for lang in LANGUAGES
    )
    service_blocks = "".join(
        f"<div class='lang-block' data-lang-block='services' data-lang='{lang}' style='display:{'flex' if lang == 'en' else 'none'};'>"
        + "".join(f"<span class='chip chip-alt'>{item}</span>" for item in SERVICES.get(lang, SERVICES['en']))
        + "</div>"
        for lang in LANGUAGES
    )

    full_html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{safe_name + ' — ' if safe_name else ''}Website Report · LeoAxis Technologies</title>
<style>
  body {{ margin:0; padding:0; background:#f4f2f9; font-family:'Segoe UI',Helvetica,Arial,sans-serif; color:#1c1c24; }}
  .wrap {{ max-width:720px; margin:0 auto; padding:0 0 40px 0; }}
  .topbar {{ display:flex; align-items:center; justify-content:space-between; gap:12px; padding:16px 18px; }}
  .brand {{ display:flex; align-items:center; gap:10px; }}
  .brand img {{ width:32px; height:32px; object-fit:contain; background:#fff; border-radius:8px; padding:3px; }}
  .brand span {{ font-weight:700; letter-spacing:0.4px; color:#4B2E83; font-size:13px; }}
  .lang-select {{ font-family:inherit; font-size:13px; padding:5px 9px; border-radius:8px; border:1px solid rgba(75,46,131,0.25); background:#fff; color:#4B2E83; }}

  .hero {{ background:linear-gradient(135deg,#2c1a52,#4B2E83 60%,#6b4aa8); color:#fff; padding:26px 24px 24px 24px; margin:0 18px 14px 18px; border-radius:14px; text-align:center; }}
  .hero h1 {{ margin:0 0 4px 0; font-size:24px; color:#fff; }}
  .hero .business-type {{ color:#d8cdf0; font-size:13px; margin:0 0 12px 0; }}
  .decision-pill {{ display:inline-block; font-weight:700; font-size:12px; letter-spacing:0.4px; padding:5px 13px; border-radius:999px; background:rgba(255,255,255,0.14); color:#f4e4a6; border:1px solid rgba(244,228,166,0.4); }}

  .card {{ background:#fff; border:1px solid rgba(75,46,131,0.12); border-radius:12px; padding:20px 22px; margin:0 18px 14px 18px; }}
  h1, h2, h3, h4 {{ color:#4B2E83; }}
  h3 {{ font-size:16px; margin:0 0 10px 0; }}
  h4 {{ font-size:14px; margin:0 0 8px 0; }}

  .score-flex {{ display:flex; align-items:center; gap:22px; flex-wrap:wrap; }}
  .score-ring {{ flex-shrink:0; }}
  .cat-bars {{ flex:1; min-width:200px; }}
  .cat-row {{ display:flex; align-items:center; gap:8px; margin-bottom:7px; font-size:12.5px; }}
  .cat-label {{ width:110px; color:#5B5A6E; flex-shrink:0; }}
  .cat-track {{ flex:1; height:7px; background:#eee6fb; border-radius:4px; overflow:hidden; }}
  .cat-fill {{ height:100%; background:#7C5CBF; border-radius:4px; }}
  .cat-val {{ width:36px; text-align:right; color:#8a8a99; flex-shrink:0; }}

  .pros-cons-grid-wrap > div {{ display:grid; grid-template-columns:1fr 1fr; gap:18px; }}
  .pro-list, .con-list {{ list-style:none; margin:0; padding:0; font-size:13.5px; line-height:1.6; color:#333; }}
  .pro-list li, .con-list li {{ display:flex; gap:8px; margin-bottom:7px; align-items:flex-start; }}
  .pro-icon {{ background:#DCFCE7; color:#15803D; width:18px; height:18px; border-radius:50%; display:inline-flex; align-items:center; justify-content:center; font-size:11px; font-weight:700; flex-shrink:0; margin-top:1px; }}
  .con-icon {{ background:#FEF3C7; color:#B45309; width:18px; height:18px; border-radius:50%; display:inline-flex; align-items:center; justify-content:center; font-size:11px; font-weight:700; flex-shrink:0; margin-top:1px; }}

  .cta-row {{ display:flex; gap:10px; flex-wrap:wrap; align-items:center; margin-top:12px; padding-top:12px; border-top:1px solid rgba(75,46,131,0.1); }}
  .cta-line {{ width:100%; color:#5B5A6E; font-size:13.5px; margin-bottom:2px; }}
  .btn {{ display:inline-flex; align-items:center; gap:6px; text-decoration:none; font-size:13.5px; font-weight:600; padding:8px 15px; border-radius:9px; }}
  .btn-primary {{ background:#25D366; color:#ffffff; }}
  .btn-secondary {{ background:#4B2E83; color:#ffffff; }}
  .btn-ghost {{ background:#fff; color:#4B2E83; border:1px solid rgba(75,46,131,0.3); }}

  .trust-strip {{ display:flex; align-items:center; gap:14px; flex-wrap:wrap; margin:0 18px 14px 18px; padding:12px 16px; background:#faf8ff; border-radius:10px; }}
  .trust-strip .strip-title {{ font-size:11.5px; font-weight:700; color:#7C5CBF; text-transform:uppercase; letter-spacing:0.4px; margin-right:2px; }}
  .chip {{ background:#fff; border:1px solid rgba(75,46,131,0.2); color:#4B2E83; font-size:11.5px; padding:4px 10px; border-radius:999px; white-space:nowrap; }}
  .chip-alt {{ background:#4B2E83; color:#fff; border:none; }}
  .lang-block[data-lang-block='why'], .lang-block[data-lang-block='services'] {{ display:flex; gap:8px; flex-wrap:wrap; }}

  .timeline {{ display:flex; gap:12px; flex-wrap:wrap; margin-top:6px; }}
  .timeline .step {{ flex:1; min-width:140px; background:#faf9ff; border:1px solid rgba(75,46,131,0.1); border-radius:10px; padding:12px 13px; }}
  .timeline .num {{ display:inline-flex; align-items:center; justify-content:center; width:22px; height:22px; border-radius:50%; background:#7C5CBF; color:#fff; font-size:11px; font-weight:700; margin-bottom:6px; }}

  .contact-strip {{ display:flex; flex-wrap:wrap; gap:16px; justify-content:center; font-size:12.5px; color:#5B5A6E; margin:0 18px 8px 18px; padding:14px 16px; }}
  .contact-strip a {{ color:#7C5CBF; text-decoration:none; }}
  .contact-strip span {{ white-space:nowrap; }}

  footer {{ text-align:center; color:#8a8a99; font-size:11.5px; margin-top:4px; padding:0 18px; }}
  a {{ color:#7C5CBF; }}
  @media (max-width:480px) {{
    .timeline {{ flex-direction:column; }}
    .pros-cons-grid-wrap > div {{ grid-template-columns:1fr; }}
    .score-flex {{ flex-direction:column; align-items:flex-start; }}
  }}
</style>
</head>
<body>
<div class="wrap">
  <div class="topbar">
    <div class="brand">{logo_html}<span>LEOAXIS TECHNOLOGIES</span></div>
    <select class="lang-select" id="langSelect">{lang_options_html}</select>
  </div>

  <div class="hero">
    <h1>{safe_name or 'Your Business'}</h1>
    <p class="business-type" data-i18n="business_type">{business_type}</p>
    <div class="decision-pill" data-i18n="decision">{decision_default}</div>
  </div>

  {score_section_html}

  {pros_cons_html}

  <div class="card">
    <h3 data-i18n="buy_analysis">Our Assessment</h3>
    <p style="color:#333;line-height:1.6;font-size:14px;" data-i18n="executive_summary">{executive_summary}</p>

    <div class="cta-row">
      <div class="cta-line" data-i18n="cta_line">Interested in improving this? Let's talk — no obligation.</div>
      <a class="btn btn-primary" href="{wa_link}" target="_blank" data-i18n="whatsapp_us">💬 WhatsApp Us</a>
      <a class="btn btn-secondary" href="{tel_link}" data-i18n="call_now">📞 Call Now</a>
      {pdf_button_html}
    </div>
  </div>

  {html_body}

  <div class="card">
    <h3 data-i18n="next_steps_title">What happens next</h3>
    <div class="timeline">
      <div class="step"><span class="num">1</span><div data-i18n="step1">We review this together</div></div>
      <div class="step"><span class="num">2</span><div data-i18n="step2">Free consultation call</div></div>
      <div class="step"><span class="num">3</span><div data-i18n="step3">Get started</div></div>
    </div>
  </div>

  <div class="trust-strip">
    <span class="strip-title" data-i18n="why_choose_title">Why LeoAxis</span>
    {why_blocks}
  </div>
  <div class="trust-strip">
    <span class="strip-title" data-i18n="services_title">What We Do</span>
    {service_blocks}
  </div>

  <div class="contact-strip">
    <span>✉ <a href="mailto:{LEOAXIS_EMAIL}">{LEOAXIS_EMAIL}</a></span>
    <span>📞 {LEOAXIS_PHONE_DISPLAY}</span>
    <span>🌐 <a href="https://{LEOAXIS_WEBSITE}" target="_blank">{LEOAXIS_WEBSITE}</a></span>
    <span>📍 {LEOAXIS_ADDRESS}</span>
  </div>

  <footer data-i18n="footer">Prepared by LeoAxis Technologies &middot; This is a shared, read-only report link.</footer>
</div>

<script id="report-i18n-data" type="application/json">{i18n_json}</script>
<script>
(function() {{
  var data = JSON.parse(document.getElementById('report-i18n-data').textContent);
  var select = document.getElementById('langSelect');
  function applyLang(lang) {{
    var strings = data[lang] || data['en'];
    if (!strings) return;
    document.querySelectorAll('[data-i18n]').forEach(function(el) {{
      var key = el.getAttribute('data-i18n');
      if (strings[key] !== undefined) {{ el.textContent = strings[key]; }}
    }});
    var pdfBtn = document.querySelector('[download]');
    if (pdfBtn && strings.download_pdf) {{ pdfBtn.textContent = '⬇ ' + strings.download_pdf; }}
    document.querySelectorAll('[data-lang-block]').forEach(function(el) {{
      var isMatch = (el.getAttribute('data-lang') === lang);
      var kind = el.getAttribute('data-lang-block');
      var displayVal = (kind === 'pc') ? 'grid' : 'flex';
      el.style.display = isMatch ? displayVal : 'none';
    }});
  }}
  select.addEventListener('change', function() {{ applyLang(this.value); }});
}})();
</script>
</body>
</html>"""

    path = os.path.join(SHARED_DIR, f"{report_id}.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(full_html)

    _save_meta(report_id, {
        "report_id": report_id,
        "company_name": company_name,
        "created_at": datetime.now().isoformat(),
        "view_count": 0,
        "first_viewed_at": None,
        "last_viewed_at": None,
    })

    return report_id


def load_shared_report(report_id: str) -> str:
    report_id = re.sub(r"[^A-Za-z0-9]", "", report_id or "")
    if not report_id:
        return None
    path = os.path.join(SHARED_DIR, f"{report_id}.html")
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


# ---------------------------------------------------------------------------
# VIEW TRACKING — a "viewed" timestamp for real prospect engagement, so lead
# scoring/prioritizing isn't based purely on the website's technical score.
# ---------------------------------------------------------------------------

def _meta_path(report_id: str) -> str:
    return os.path.join(SHARED_DIR, f"{report_id}.meta.json")


def _save_meta(report_id: str, meta: dict) -> None:
    try:
        with open(_meta_path(report_id), "w", encoding="utf-8") as f:
            json.dump(meta, f)
    except Exception:
        pass


def get_report_meta(report_id: str) -> dict:
    report_id = re.sub(r"[^A-Za-z0-9]", "", report_id or "")
    path = _meta_path(report_id)
    if not report_id or not os.path.exists(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def record_view(report_id: str) -> dict:
    report_id = re.sub(r"[^A-Za-z0-9]", "", report_id or "")
    if not report_id:
        return None

    now_iso = datetime.now().isoformat()
    now_display = datetime.now().strftime("%d %b %Y %I:%M %p")

    meta = get_report_meta(report_id) or {
        "report_id": report_id, "company_name": "", "created_at": now_iso,
        "view_count": 0, "first_viewed_at": None, "last_viewed_at": None,
    }

    meta["view_count"] = meta.get("view_count", 0) + 1
    if not meta.get("first_viewed_at"):
        meta["first_viewed_at"] = now_iso
    meta["last_viewed_at"] = now_iso
    _save_meta(report_id, meta)

    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(VIEWS_LOG_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps({
                "report_id": report_id,
                "company_name": meta.get("company_name", ""),
                "viewed_at": now_display,
                "date": datetime.now().strftime("%Y-%m-%d"),
            }) + "\n")
    except Exception:
        pass

    return meta