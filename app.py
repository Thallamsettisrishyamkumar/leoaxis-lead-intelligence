import json
import os
import re
import time
from datetime import datetime
from urllib.parse import quote as requests_quote

import streamlit as st

from tools.website import analyze_website
from tools.recommendation import generate_recommendation
from tools.pitch_generator import generate_pitch
from tools.followup import generate_followup, suggest_next_action
from tools.ai_client import is_live
from tools.auth import register_user, authenticate, user_exists, issue_token, verify_token
from tools.buy_advisor import get_buy_recommendation, rank_leads
from tools.pdf_report import build_pdf_report
from tools.analytics import log_page_view, get_admin_summary
from tools.nearby_finder import find_nearby_businesses
from tools.chatbot import ask_assistant
from tools.config import get_secret
from tools.admin_store import load_added_admins, add_admin, remove_admin
from tools.roi_estimator import estimate_roi
from tools.competitor_analysis import compare_competitors
from tools.mockup_generator import generate_mockup
from tools.mailer import send_email_report, is_configured as email_is_configured
from tools.whatsapp_sender import send_whatsapp_message, is_configured as whatsapp_is_configured
from tools.share_report import save_shared_report, load_shared_report, record_view, get_report_meta
from tools.i18n import LANGUAGES, translate_text
from tools.leads_store import (
    save_history_record, load_all_leads, find_recent_duplicate,
    update_status, followups_due, export_csv, STATUS_OPTIONS,
)

import base64

_LOGO_PATH = os.path.join(os.path.dirname(__file__), "assets", "leoaxis_logo.png")
_logo_data_uri_cache = None


def get_logo_data_uri():
    """Base64 data-URI of the LeoAxis logo, cached after first read. Using
    a data URI (rather than a plain file path) is what lets the logo be
    embedded inline inside custom HTML — a bare local path only works
    with st.image(), not inside an <img> tag in st.markdown HTML."""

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


def brand_mark(size=60, radius=18):
    """The LeoAxis logo in a white rounded card — the logo itself has a
    white background, so this avoids it looking like a stray rectangle
    against the app's dark theme."""

    data_uri = get_logo_data_uri()

    if not data_uri:
        return ""  # falls back to nothing rather than a broken image icon

    return (
        f"<div style='display:inline-flex;align-items:center;justify-content:center;"
        f"width:{size}px;height:{size}px;border-radius:{radius}px;background:#ffffff;"
        f"border:1px solid var(--border-gold);box-shadow:0 8px 28px rgba(124,58,237,0.35);"
        f"padding:{max(4, size // 10)}px;box-sizing:border-box;'>"
        f"<img src='{data_uri}' style='width:100%;height:100%;object-fit:contain;' /></div>"
    )


st.set_page_config(
    page_title="LeoAxis Lead Intelligence",
    page_icon=_LOGO_PATH if os.path.exists(_LOGO_PATH) else "◆",
    layout="wide"
)


def cached_translate(text: str, lang: str) -> str:
    """translate_text() wrapped with a session cache, so re-rendering the
    same report (e.g. after an unrelated widget interaction elsewhere on
    the page) doesn't re-fire an AI translation call every rerun."""

    if not text or lang == "en":
        return text

    cache = st.session_state.setdefault("_translation_cache", {})
    cache_key = f"{lang}:{hash(text)}"

    if cache_key not in cache:
        cache[cache_key] = translate_text(text, lang)

    return cache[cache_key]

# ---------------------------------------------------------------------------
# SHAREABLE REPORT ROUTE — ?report=<id> renders a read-only report page for
# an external prospect, with no login required. Must run before any auth
# logic so a client clicking an emailed/WhatsApp'd link never hits a
# sign-in wall. Ends execution immediately (st.stop()) when this route
# matches, so nothing else on the page renders underneath it.
# ---------------------------------------------------------------------------

_shared_report_id = st.query_params.get("report")
if _shared_report_id:
    _shared_html = load_shared_report(_shared_report_id)
    if _shared_html:
        record_view(_shared_report_id)  # logs a "viewed" timestamp for real engagement tracking
        st.components.v1.html(_shared_html, height=900, scrolling=True)
    else:
        st.error("This report link is invalid or has expired.")
    st.stop()

if "theme" not in st.session_state:
    st.session_state.theme = "dark"

# ---------------------------------------------------------------------------
# ICONS — minimal line-icon set used instead of emoji throughout the app
# ---------------------------------------------------------------------------

ICONS = {
    "brain": "<path d='M9 3a3 3 0 0 0-3 3v1a3 3 0 0 0-1 5.6V15a3 3 0 0 0 3 3v1a2 2 0 0 0 4 0V6a3 3 0 0 0-3-3z'/><path d='M15 3a3 3 0 0 1 3 3v1a3 3 0 0 1 1 5.6V15a3 3 0 0 1-3 3v1a2 2 0 0 1-4 0V6a3 3 0 0 1 3-3z'/>",
    "globe": "<circle cx='12' cy='12' r='9'/><ellipse cx='12' cy='12' rx='4' ry='9'/><path d='M3 12h18'/>",
    "shield": "<path d='M12 3l7 3v6c0 4.5-3 7.5-7 9-4-1.5-7-4.5-7-9V6l7-3z'/><path d='M9 12l2 2 4-4'/>",
    "bolt": "<polygon points='13 2 4 14 11 14 10 22 20 9 13 9 13 2' fill='currentColor' stroke='none'/>",
    "target": "<circle cx='12' cy='12' r='9'/><circle cx='12' cy='12' r='5'/><circle cx='12' cy='12' r='1.4' fill='currentColor'/>",
    "building": "<rect x='4' y='3' width='16' height='18' rx='1'/><path d='M8 7h2M14 7h2M8 11h2M14 11h2M8 15h2M14 15h2'/>",
    "star": "<polygon points='12 2 15 9 22 9.5 17 14.5 18.5 22 12 18 5.5 22 7 14.5 2 9.5 9 9' fill='currentColor' stroke='none'/>",
    "mail": "<rect x='3' y='5' width='18' height='14' rx='2'/><path d='M3 7l9 6 9-6'/>",
    "phone": "<path d='M6 3h3l2 5-2.5 1.5a12 12 0 0 0 6 6L16 13l5 2v3a2 2 0 0 1-2 2C10.5 20 4 13.5 4 5a2 2 0 0 1 2-2z'/>",
    "share": "<circle cx='6' cy='12' r='2.3'/><circle cx='18' cy='6' r='2.3'/><circle cx='18' cy='18' r='2.3'/><path d='M8.2 10.8l7.4-4.4M8.2 13.2l7.4 4.4'/>",
    "file": "<path d='M6 2h9l5 5v15H6z'/><path d='M15 2v5h5'/><path d='M9 13h6M9 17h6'/>",
    "briefcase": "<rect x='3' y='7' width='18' height='13' rx='2'/><path d='M8 7V5a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2'/><path d='M3 12h18'/>",
    "heart": "<path d='M12 21s-8-4.5-8-11a5 5 0 0 1 9-3 5 5 0 0 1 9 3c0 6.5-8 11-8 11z'/>",
    "chart": "<rect x='4' y='11' width='3.5' height='9' fill='currentColor' stroke='none'/><rect x='10.25' y='6' width='3.5' height='14' fill='currentColor' stroke='none'/><rect x='16.5' y='14' width='3.5' height='6' fill='currentColor' stroke='none'/>",
    "clipboard": "<rect x='5' y='4' width='14' height='17' rx='2'/><rect x='9' y='2' width='6' height='4' rx='1'/><path d='M8 11h8M8 15h5'/>",
    "sparkles": "<path d='M12 2l1.8 4.8L18 8.6l-4.2 1.8L12 15l-1.8-4.6L6 8.6l4.2-1.8z' fill='currentColor' stroke='none'/><path d='M19 15l.9 2.4 2.1.9-2.1.9-.9 2.4-.9-2.4-2.1-.9 2.1-.9z' fill='currentColor' stroke='none'/>",
    "megaphone": "<path d='M3 10v4a1 1 0 0 0 1 1h2l6 4V5l-6 4H4a1 1 0 0 0-1 1z'/><path d='M17 8a5 5 0 0 1 0 8'/><path d='M20 5a9 9 0 0 1 0 14'/>",
    "message": "<path d='M4 4h16v12H8l-4 4z'/>",
    "download": "<path d='M12 3v12'/><path d='M7 10l5 5 5-5'/><path d='M4 21h16'/>",
    "lock": "<rect x='5' y='11' width='14' height='9' rx='2'/><path d='M8 11V7a4 4 0 0 1 8 0v4'/>",
    "user": "<circle cx='12' cy='8' r='4'/><path d='M4 21c0-4 4-6 8-6s8 2 8 6'/>",
    "check": "<circle cx='12' cy='12' r='9'/><path d='M8 12.5l2.5 2.5L16 9.5'/>",
    "alert": "<path d='M12 3l10 18H2z'/><path d='M12 10v4'/><circle cx='12' cy='17' r='0.6' fill='currentColor' stroke='none'/>",
    "rocket": "<path d='M14 3c3 0 6 3 6 6-3 0-4 1-6 3l-3-3c2-2 3-3 3-6z'/><path d='M9 15l-4 1 1-4'/><path d='M5 19l2-2'/>",
    "map": "<path d='M12 21s-6-5.5-6-10a6 6 0 0 1 12 0c0 4.5-6 10-6 10z'/><circle cx='12' cy='11' r='2'/>",
    "logout": "<path d='M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4'/><path d='M16 17l5-5-5-5'/><path d='M21 12H9'/>",
}


def icon(name, size=20, color="var(--accent-gold)", stroke=1.7):
    body = ICONS.get(name, ICONS["star"])
    return (
        f"<span style='display:inline-flex;align-items:center;color:{color};"
        f"flex-shrink:0;'>"
        f"<svg width='{size}' height='{size}' viewBox='0 0 24 24' fill='none' "
        f"stroke='currentColor' stroke-width='{stroke}' stroke-linecap='round' "
        f"stroke-linejoin='round'>{body}</svg></span>"
    )


def icon_badge(name, size=20, color="var(--accent-gold)", bg=None):
    """Icon rendered inside a soft rounded chip — the app's signature visual
    treatment for headings, giving it a distinct look instead of bare line icons."""
    pad = max(6, round(size * 0.4))
    bg_style = bg or f"rgba(6,182,212,0.14); background:color-mix(in srgb, {color} 16%, transparent)"
    return (
        f"<span class='icon-badge-chip' style='display:inline-flex;align-items:center;justify-content:center;"
        f"background:{bg_style};border-radius:10px;padding:{pad}px;flex-shrink:0;'>"
        f"{icon(name, size=size, color=color, stroke=1.8)}</span>"
    )


def priority_badge(priority: str) -> str:
    """Color-codes a priority label so High/Medium/Low read at a glance
    instead of every priority level looking the same."""
    css_class = {"High": "badge-coral", "Medium": "badge-sky", "Low": "badge-teal"}.get(priority, "badge")
    return f'<span class="badge {css_class}">{priority} Priority</span>'


def render_ticker(items):
    """Continuous horizontal-scroll ticker — a second slideshow mechanic
    distinct from rotating_subtitle's crossfade, used for quick feature
    highlights. Items are duplicated once so the loop is seamless."""
    dots = "".join(f"<span class='ticker-item'><span class='ticker-dot'></span>{it}</span>" for it in items)
    st.markdown(f"""
    <div class="ticker-wrap">
      <div class="ticker-track">{dots}{dots}</div>
    </div>
    """, unsafe_allow_html=True)


def heading(name, text, level="h2", color="var(--accent-gold)", size=26, show_icon=True):
    badge_size = round(size * 0.72)
    badge_html = icon_badge(name, size=badge_size, color=color) if show_icon else ""
    return (
        f"<{level} class='gold-heading' style='font-size:{size}px;margin:0 0 4px 0;"
        f"display:flex;align-items:center;gap:12px;'>"
        f"{badge_html}"
        f"<span class='gh-text'>{text}</span></{level}>"
    )


def anchor(id_):
    st.markdown(f"<div id='{id_}' class='section-anchor'></div>", unsafe_allow_html=True)


def rotating_subtitle(phrases):
    """Renders a small pure-CSS crossfade 'slideshow' of 2-3 rotating phrases
    under a page heading, instead of one static sentence."""
    phrases = list(phrases)[:3]
    while len(phrases) < 3:
        phrases.append(phrases[-1])
    spans = "".join(f"<span>{p}</span>" for p in phrases)
    st.markdown(f"<div class='rotating-subtitle'>{spans}</div>", unsafe_allow_html=True)


LEOAXIS_PHONE_DISPLAY = "+91 96180 76715"
LEOAXIS_PHONE_WA = "919618076715"
LEOAXIS_EMAIL = "info@leoaxis.com"


def render_buy_analysis_card(buy_rec: dict, scenario_icon: str = "globe", compact: bool = False):
    """Shared Buy Analysis card renderer — used by both analysis scenarios
    and the Nearby Business Finder, so the priority call always looks and
    reads the same way regardless of where the lead came from."""

    pros_html = "".join(f"<li>{p}</li>" for p in buy_rec["pros"])
    cons_html = "".join(f"<li>{c}</li>" for c in buy_rec["cons"])

    confidence_colors = {"High": "var(--success)", "Medium": "var(--warning)", "Low": "var(--text-muted)"}
    confidence_color = confidence_colors.get(buy_rec.get("confidence", "Medium"), "var(--text-muted)")

    title_html = "" if compact else heading('target', 'Buy Analysis', size=22)

    wa_text = f"Hi LeoAxis, I'd like to discuss {buy_rec.get('company_name') or 'a lead'} — Buy Analysis result: {buy_rec['decision']}."
    wa_link = f"https://wa.me/{LEOAXIS_PHONE_WA}?text={requests_quote(wa_text)}"

    st.markdown(f"""
    <div class="info-card" style="border-color:{buy_rec['color']};">
    {title_html}
    <p style="margin:6px 0 0 0;color:var(--text-secondary);">Detected scenario:</p>
    <span class="badge badge-teal" style="margin-top:4px;">{icon(scenario_icon, size=12)} {buy_rec['scenario']}</span>
    <h2 style="color:{buy_rec['color']};margin:12px 0 6px 0;">{buy_rec['decision']}</h2>
    <p style="margin:0 0 10px 0;display:flex;gap:16px;flex-wrap:wrap;">
      <span style="color:var(--text-secondary);font-size:14px;"><b>Next Step:</b> {buy_rec.get('next_step', '—')}</span>
      <span style="color:{confidence_color};font-size:14px;"><b>Confidence:</b> {buy_rec.get('confidence', '—')}</span>
    </p>
    <p style="margin-bottom:2px;"><b>Why this lead is worth pursuing:</b></p>
    <ul style="color:var(--text-secondary);margin-top:2px;">{pros_html}</ul>
    <p style="margin-bottom:2px;"><b>Points to consider:</b></p>
    <ul style="color:var(--text-secondary);margin-top:2px;margin-bottom:0;">{cons_html}</ul>
    <div style="margin-top:16px;padding-top:14px;border-top:1px solid var(--border-soft);
                display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px;">
      <span style="color:var(--text-secondary);font-size:14px;">Ready to move forward on this? Talk to LeoAxis directly:</span>
      <span style="display:flex;gap:8px;flex-wrap:wrap;">
        <a href="{wa_link}" target="_blank" style="text-decoration:none;">
          <span class="badge badge-teal" style="cursor:pointer;">{icon('phone', size=13)} WhatsApp {LEOAXIS_PHONE_DISPLAY}</span>
        </a>
        <a href="tel:+{LEOAXIS_PHONE_WA}" style="text-decoration:none;">
          <span class="badge" style="cursor:pointer;">{icon('phone', size=13)} Call Now</span>
        </a>
      </span>
    </div>
    </div>
    """, unsafe_allow_html=True)


APP_BASE_URL = get_secret("APP_BASE_URL", "")


def render_growth_toolkit(info: dict, buy_rec: dict, pdf_bytes: bytes, key_prefix: str,
                           contact_email: str = "", contact_phone: str = "",
                           executive_summary: str = "") -> None:
    """Shared add-on panel used by both single-lead analysis pages and the
    Nearby Business Finder batch results: revenue/ROI estimate, competitor
    comparison, an AI-generated homepage mockup, one-click email/WhatsApp
    delivery, and a shareable read-only report link. `key_prefix` must be
    unique per call site (e.g. the lead's rank or a page name) so widget
    state doesn't collide when this is rendered multiple times in a loop."""

    st.divider()
    st.markdown(heading('sparkles', 'Growth Toolkit', size=24), unsafe_allow_html=True)

    company = info.get("company_name") or "This business"

    tab_roi, tab_comp, tab_mock, tab_send, tab_share, tab_lang = st.tabs([
        "ROI Estimate", "Competitors", "AI Mockup", "Send Report", "Share Link", "Language",
    ])

    # --- ROI / Revenue Estimate -------------------------------------------------
    with tab_roi:
        roi = estimate_roi(info)
        c1, c2, c3 = st.columns(3)
        c1.metric("Est. Added Customers/mo", roi["estimated_added_customers_monthly"])
        c2.metric("Est. Added Revenue/mo", f"₹{roi['estimated_added_revenue_monthly_low']:,}–₹{roi['estimated_added_revenue_monthly_high']:,}")
        c3.metric("Est. Added Revenue/yr", f"₹{roi['estimated_added_revenue_annual_low']:,}–₹{roi['estimated_added_revenue_annual_high']:,}")
        for a in roi["assumptions"]:
            st.caption("• " + a)

    # --- Competitor Comparison ---------------------------------------------------
    with tab_comp:
        st.caption("Compare this lead's site against up to 3 competitor URLs, scored with the same engine.")
        comp_urls_raw = st.text_area(
            "Competitor URLs (one per line)", key=f"{key_prefix}_comp_urls",
            placeholder="https://competitor1.com\nhttps://competitor2.com", height=90,
        )
        if st.button("Compare", key=f"{key_prefix}_comp_btn"):
            urls = [u for u in comp_urls_raw.splitlines() if u.strip()]
            if not urls:
                st.warning("Enter at least one competitor URL.")
            else:
                with st.spinner("Scanning competitor sites..."):
                    st.session_state[f"{key_prefix}_comp_result"] = compare_competitors(info, urls)

        comp_result = st.session_state.get(f"{key_prefix}_comp_result")
        if comp_result:
            st.info(comp_result["summary"])
            for c in comp_result["competitors"]:
                if c["success"]:
                    st.markdown(f"**{c['name']}** — {c['score']}/100 (Grade {c['grade']}) · [{c['url']}]({c['url']})")
                else:
                    st.markdown(f"**{c['name']}** — couldn't scan ({c['error']})")

    # --- AI Website Mockup --------------------------------------------------------
    with tab_mock:
        if st.button("Generate AI Mockup", key=f"{key_prefix}_mock_btn"):
            with st.spinner("Generating homepage concept..."):
                st.session_state[f"{key_prefix}_mockup"] = generate_mockup(company, info.get("business_type", "Other"))

        mockup = st.session_state.get(f"{key_prefix}_mockup")
        if mockup:
            st.components.v1.html(mockup["html"], height=560, scrolling=True)
            st.caption("AI-generated concept — for pitching purposes, not a final design.")

    # --- Send Report (Email / WhatsApp) -------------------------------------------
    with tab_send:
        send_email_addr = st.text_input("Email address", value=contact_email, key=f"{key_prefix}_email_addr")
        if st.button("Send via Email", key=f"{key_prefix}_send_email_btn", use_container_width=True):
            if not email_is_configured():
                st.warning("Email isn't set up yet — add SMTP_HOST / SMTP_USER / SMTP_PASSWORD to your .env file.")
            else:
                res = send_email_report(
                    send_email_addr,
                    subject=f"Website Report for {company} — LeoAxis Technologies",
                    body_text=(
                        f"Hi,\n\nPlease find attached a complimentary website report for {company}, "
                        f"prepared by LeoAxis Technologies.\n\n{executive_summary}\n\nBest,\nLeoAxis Technologies"
                    ),
                    pdf_bytes=pdf_bytes,
                    pdf_filename=f"LeoAxis_Report_{company}.pdf",
                )
                st.success(f"Report emailed to {send_email_addr}.") if res["success"] else st.error(res["error"])

        st.write("")

        wa_number = st.text_input("WhatsApp number (with country code)", value=contact_phone, key=f"{key_prefix}_wa_number")
        if st.button("Send via WhatsApp", key=f"{key_prefix}_send_wa_btn", use_container_width=True):
            if not whatsapp_is_configured():
                st.warning("WhatsApp isn't set up yet — add TWILIO_ACCOUNT_SID / TWILIO_AUTH_TOKEN / TWILIO_WHATSAPP_FROM to your .env file.")
            else:
                share_id = st.session_state.get(f"{key_prefix}_share_id")
                message = f"Hi, this is LeoAxis Technologies. We've prepared a free website report for {company}."
                if share_id:
                    link = f"{APP_BASE_URL}?report={share_id}" if APP_BASE_URL else f"(open the app and add ?report={share_id} to the URL)"
                    message += f" View it here: {link}"
                else:
                    message += " Generate a Shareable Link first so we can include it in the message."
                res = send_whatsapp_message(wa_number, message)
                st.success(f"WhatsApp message sent to {wa_number}.") if res["success"] else st.error(res["error"])

    # --- Shareable Link -------------------------------------------------------------
    with tab_share:
        st.caption(
            "A read-only page, safe to text, email, or WhatsApp — no login required to view it. "
            "Includes real branding, one-tap Call/WhatsApp buttons, a PDF download, and a language "
            "toggle (English/Hindi/Telugu) the client can switch themselves."
        )
        if st.button("Generate Shareable Link", key=f"{key_prefix}_share_btn", use_container_width=True):
            with st.spinner("Building the branded report page..."):
                st.session_state[f"{key_prefix}_share_id"] = save_shared_report(
                    company_name=company,
                    business_type=info.get("business_type", ""),
                    decision=buy_rec.get("decision", ""),
                    executive_summary=executive_summary,
                    pdf_bytes=pdf_bytes,
                    website_score=info.get("website_quality_score"),
                    quality_breakdown=info.get("quality_breakdown"),
                    pros=buy_rec.get("pros"),
                    cons=buy_rec.get("cons"),
                )

        share_id = st.session_state.get(f"{key_prefix}_share_id")
        if share_id:
            full_link = f"{APP_BASE_URL}?report={share_id}" if APP_BASE_URL else f"?report={share_id}"
            st.success("Link ready:")
            st.code(full_link, language=None)
            if not APP_BASE_URL:
                st.caption("Set APP_BASE_URL in your .env to get a full, clickable link here instead of just the query fragment.")

            # --- Engagement: has the prospect actually opened it? ---------------
            meta = get_report_meta(share_id)
            if meta and meta.get("view_count"):
                st.info(
                    f"👀 Viewed {meta['view_count']}x — first opened {meta['first_viewed_at'][:16].replace('T', ' ')}, "
                    f"last opened {meta['last_viewed_at'][:16].replace('T', ' ')}."
                )
            else:
                st.caption("⏳ Not opened yet — this updates automatically once the client views the link.")

    # --- Language preview -------------------------------------------------------------
    with tab_lang:
        st.caption("Preview this report's executive summary in another language (translated on the fly).")
        lang_choice = st.selectbox(
            "Language", options=list(LANGUAGES.keys()), format_func=lambda k: LANGUAGES[k],
            key=f"{key_prefix}_lang_choice",
        )
        if executive_summary:
            st.write(translate_text(executive_summary, lang_choice))
        else:
            st.caption("No summary available to translate for this lead.")


# ---------------------------------------------------------------------------
# STYLES
# ---------------------------------------------------------------------------

st.markdown("""
<style>

@import url('https://fonts.googleapis.com/css2?family=Cormorant+Garamond:ital,wght@0,600;0,700;1,600&family=Inter:wght@300;400;500;600;700&display=swap');

:root{
  /* ---- PREVIOUS PALETTE (kept here for instant revert if requested) ----
  --bg-deep:#0d0e12;
  --bg-panel:#15161c;
  --bg-input:#1b1c24;
  --bg-panel-hover:#20212b;
  --border-gold:rgba(167,139,250,0.20);
  --border-soft:rgba(255,255,255,0.08);
  --border-subtle:rgba(255,255,255,0.05);
  --accent-gold:#2DD4BF;
  --accent-gold-bright:#5EEAD4;
  --accent-gold-dim:rgba(45,212,191,0.12);
  --accent-purple:#7C3AED;
  --accent-purple-light:#A78BFA;
  --accent-teal:#14B8A6;
  --accent-teal-bright:#2DD4BF;
  --accent-teal-dim:rgba(20,184,166,0.14);
  --accent-coral:#FB7185;
  --accent-coral-bright:#FDA4AF;
  --accent-coral-dim:rgba(251,113,133,0.12);
  --accent-sky:#38BDF8;
  --accent-sky-bright:#7DD3FC;
  --accent-sky-dim:rgba(56,189,248,0.12);
  --text-primary:#F4F4F5;
  --text-secondary:#A1A1AA;
  --text-muted:#71717A;
  --success:#10b981;
  --success-dim:rgba(16,185,129,0.12);
  --warning:#f59e0b;
  --warning-dim:rgba(245,158,11,0.12);
  --danger:#ef4444;
  --danger-dim:rgba(239,68,68,0.12);
  ---------------------------------------------------------------------- */

  /* ---- ACTIVE PALETTE: True Black / Vivid Cyan / Neon Data Accents ---- */
  --bg-deep:#0A0A0C;
  --bg-panel:#17171B;
  --bg-input:#1E1E23;
  --bg-panel-hover:#232329;
  --border-gold:rgba(148,163,184,0.16);
  --border-soft:rgba(248,250,252,0.07);
  --border-subtle:rgba(248,250,252,0.04);
  --accent-gold:#06B6D4;
  --accent-gold-bright:#22D3EE;
  --accent-gold-dim:rgba(6,182,212,0.14);
  --accent-purple:#0E7490;
  --accent-purple-light:#22D3EE;
  --accent-teal:#22C55E;
  --accent-teal-bright:#4ADE80;
  --accent-teal-dim:rgba(34,197,94,0.14);
  --accent-coral:#F97316;
  --accent-coral-bright:#FB923C;
  --accent-coral-dim:rgba(249,115,22,0.14);
  --accent-sky:#0891B2;
  --accent-sky-bright:#22D3EE;
  --accent-sky-dim:rgba(8,145,178,0.14);
  --text-primary:#F8FAFC;
  --text-secondary:#9CA3AF;
  --text-muted:#6B7280;
  --success:#22C55E;
  --success-dim:rgba(34,197,94,0.12);
  --warning:#F97316;
  --warning-dim:rgba(249,115,22,0.12);
  --danger:#EF4444;
  --danger-dim:rgba(239,68,68,0.12);
  --radius-sm:6px;
  --radius-md:10px;
  --radius-lg:14px;
  --radius-xl:20px;
}

html{ scroll-behavior:smooth; }

.stApp{
background:
radial-gradient(circle at 10% 8%, rgba(6,182,212,0.03) 0%, transparent 30%),
linear-gradient(165deg,#08080A 0%,#0A0A0C 45%,#09090B 100%) !important;
color:var(--text-primary);
font-family:'Inter',sans-serif;
}

h1,h2,h3,.gold-heading{ font-family:'Inter',sans-serif; }

p,span,div,label,li{ font-family:'Inter',sans-serif; }

.gold-heading{
display:flex;
align-items:center;
gap:10px;
font-weight:700;
color:var(--text-primary);
letter-spacing:-0.01em;
}

.main-title{
font-size:52px;
font-weight:700;
color:var(--text-primary);
margin-top:10px;
margin-bottom:0px;
}

.sub-title{
font-size:17px;
text-align:left;
color:var(--text-secondary);
margin-bottom:30px;
font-family:'Inter',sans-serif;
font-weight:400;
letter-spacing:0.01em;
}

.block-container{
padding-top:1.5rem !important;
padding-bottom:3rem;
padding-left:3.5rem;
padding-right:3.5rem;
max-width:1400px;
}

/* ---- Metrics ---- */
div[data-testid="stMetric"]{
background:var(--bg-panel);
border:1px solid var(--border-subtle);
border-top:2px solid var(--accent-teal-bright);
padding:20px 18px;
border-radius:var(--radius-md);
transition:transform .2s ease, box-shadow .2s ease;
}

div[data-testid="stMetric"]:hover{
transform:translateY(-2px);
box-shadow:0 8px 24px rgba(0,0,0,.3);
}

div[data-testid="stMetricLabel"] p{
color:var(--text-secondary) !important;
font-size:12px;
font-weight:600;
letter-spacing:0.08em;
text-transform:uppercase;
}

div[data-testid="stMetricValue"] p{
color:var(--text-primary) !important;
font-size:28px;
font-weight:700;
}

/* ---- Buttons ---- */
div[data-testid="stButton"] button,
div[data-testid="stFormSubmitButton"] button {
  background: var(--accent-gold) !important;
  color: #ffffff !important;
  border: 1px solid var(--accent-gold) !important;
  height: 44px;
  border-radius: var(--radius-sm);
  font-size: 14px;
  font-weight: 500;
  font-family: 'Inter', sans-serif;
  letter-spacing: 0.01em;
  transition: all 0.2s ease;
  box-shadow: none !important;
}

div[data-testid="stButton"] button:hover,
div[data-testid="stFormSubmitButton"] button:hover {
  background: var(--accent-gold-bright) !important;
  border-color: var(--accent-gold-bright) !important;
  transform: translateY(-1px);
  box-shadow: 0 4px 12px rgba(59, 130, 246, 0.15) !important;
}

/* ---- Sidebar nav: only the ACTIVE page is bright-filled; the rest stay
   neutral so the sidebar isn't a stack of solid bright buttons ---- */
section[data-testid="stSidebar"] div[data-testid="stButton"] button[kind="secondary"]{
  background:transparent !important;
  color:var(--text-secondary) !important;
  border:1px solid transparent !important;
  text-align:left;
  justify-content:flex-start;
  font-weight:500;
  box-shadow:none !important;
}

section[data-testid="stSidebar"] div[data-testid="stButton"] button[kind="secondary"]:hover{
  background:rgba(148,163,184,0.08) !important;
  color:var(--text-primary) !important;
  border-color:var(--border-soft) !important;
  transform:none;
  box-shadow:none !important;
}

section[data-testid="stSidebar"] div[data-testid="stButton"] button[kind="primary"]{
  text-align:left;
  justify-content:flex-start;
}

/* ---- Inputs ---- */
div[data-testid="stTextInput"] input,
div[data-testid="stNumberInput"] input,
div[data-testid="stSelectbox"] div[data-baseweb="select"],
div[data-testid="stTextArea"] textarea {
background:var(--bg-input) !important;
border-radius:var(--radius-sm) !important;
border:1px solid var(--border-soft) !important;
color:var(--text-primary) !important;
font-family:'Inter',sans-serif;
font-size:14px;
padding:10px 14px;
transition:border-color .2s ease;
}

div[data-testid="stTextInput"] input:focus,
div[data-testid="stNumberInput"] input:focus,
div[data-testid="stTextArea"] textarea:focus {
border-color:var(--accent-teal) !important;
box-shadow:0 0 0 3px rgba(23,168,150,0.12) !important;
}

label[data-testid="stWidgetLabel"] p,
div[data-testid="stWidgetLabel"] p {
color:var(--text-primary) !important;
font-weight:500 !important;
font-size:14px !important;
}

/* ---- Sidebar ---- */
section[data-testid="stSidebar"]{
background:linear-gradient(180deg,#08080A 0%,#0A0A0C 50%,#08080A 100%) !important;
border-right:1px solid var(--border-gold);
}

section[data-testid="stSidebar"] .block-container{
padding-left:1.5rem !important;
padding-right:1.5rem !important;
}

hr{
border:none;
border-top:1px solid var(--border-subtle);
margin:12px 0;
}

/* ---- Nav pills ---- */
.nav-pill{
display:inline-flex;
align-items:center;
gap:6px;
background:rgba(15,16,35,0.7);
border:1px solid rgba(54,212,192,0.25);
color:var(--text-primary) !important;
padding:6px 13px;
border-radius:999px;
text-decoration:none !important;
font-size:13px;
font-weight:500;
margin:4px 6px 4px 0;
transition:all .2s ease;
}

.nav-pill:hover{
background:rgba(23,168,150,0.2);
border-color:var(--accent-teal-bright);
color:var(--accent-teal-bright) !important;
transform:translateY(-1px);
}

.section-anchor{ position:relative; top:-20px; }

/* ---- Info cards ---- */
.info-card{
background:var(--bg-panel);
border:1px solid var(--border-subtle);
border-left:3px solid var(--accent-teal);
border-radius:var(--radius-lg);
padding:22px 24px;
box-shadow:0 2px 12px rgba(0,0,0,.18);
transition:transform .2s ease, box-shadow .2s ease, border-color .2s ease;
}

.info-card:hover{
transform:translateY(-3px);
box-shadow:0 14px 36px rgba(0,0,0,.32);
border-color:rgba(6,182,212,0.4);
}

.info-card b{ color:var(--accent-gold-bright); }

/* ---- Header banner ---- */
.header-banner{
background:linear-gradient(120deg,#16171C 0%,#1C1D24 30%,#111114 55%,#191A20 80%,#16171C 100%);
background-size:300% 300%;
animation:leoaxis-gradient-shift 18s ease infinite;
padding:28px 32px;
border-radius:var(--radius-lg);
border:1px solid rgba(6,182,212,0.15);
margin-bottom:22px;
box-shadow:0 4px 32px rgba(0,0,0,.35);
}

@keyframes leoaxis-gradient-shift{
0%{ background-position:0% 50%; }
50%{ background-position:100% 50%; }
100%{ background-position:0% 50%; }
}

/* ---- Badges ---- */
.badge{
display:inline-flex;
align-items:center;
gap:5px;
background:rgba(148,163,184,0.10);
border:1px solid rgba(148,163,184,0.25);
color:var(--text-secondary);
padding:4px 11px;
border-radius:999px;
font-size:12px;
font-weight:600;
white-space:nowrap;
letter-spacing:0.03em;
}

.badge-teal{
background:rgba(54,212,192,0.10);
border:1px solid rgba(54,212,192,0.30);
color:var(--accent-teal-bright);
}

.badge-coral{
background:var(--accent-coral-dim);
border:1px solid rgba(251,113,133,0.35);
color:var(--accent-coral-bright);
}

.badge-sky{
background:var(--accent-sky-dim);
border:1px solid rgba(56,189,248,0.35);
color:var(--accent-sky-bright);
}

/* ---- Hide Streamlit's "Press Enter to submit form" hint ---- */
div[data-testid="InputInstructions"]{
display:none !important;
}

/* ---- Keep short UI chrome on a single line ---- */
div[data-testid="stButton"] button,
div[data-testid="stFormSubmitButton"] button,
.gold-heading,
.badge,
.nav-pill,
div[data-testid="stMetricLabel"],
div[data-testid="stMetricValue"],
.stTabs [data-baseweb="tab"] p{
white-space:nowrap;
}

/* ---- Tabs ---- */
.stTabs [data-baseweb="tab-list"]{
gap:2px;
border-bottom:1px solid var(--border-subtle);
padding-bottom:0;
}

.stTabs [data-baseweb="tab"]{
color:var(--text-secondary);
font-weight:500;
font-size:14px;
padding:10px 16px;
border-radius:var(--radius-sm) var(--radius-sm) 0 0;
transition:color .2s ease, background .2s ease;
}

.stTabs [data-baseweb="tab"]:hover{
color:var(--text-primary);
background:rgba(255,255,255,0.04);
}

.stTabs [aria-selected="true"]{
color:var(--accent-gold-bright) !important;
}

.stTabs [data-baseweb="tab-highlight"]{
background-color:var(--accent-gold) !important;
height:2px;
}

.stTabs [data-baseweb="tab-border"]{
background-color:var(--border-subtle) !important;
}

/* ---- Alerts ---- */
div[data-testid="stAlert"]{
background:var(--bg-panel) !important;
border:1px solid var(--border-subtle) !important;
border-radius:var(--radius-md) !important;
font-family:'Inter',sans-serif;
}

div[data-testid="stAlert"] p{
color:var(--text-primary);
}

/* ---- Dataframe / table ---- */
div[data-testid="stDataFrame"]{
border:1px solid var(--border-subtle);
border-radius:var(--radius-md);
overflow:hidden;
}

/* ---- Dividers ---- */
[data-testid="stDivider"]{
border-color:var(--border-subtle) !important;
margin:20px 0;
}

/* ---- Live-status pulse dot ---- */
.pulse-dot{
display:inline-block;
width:7px;
height:7px;
border-radius:50%;
background:var(--success);
margin-right:5px;
animation:leoaxis-pulse 1.8s ease-in-out infinite;
}

@keyframes leoaxis-pulse{
0%{ box-shadow:0 0 0 0 rgba(45,158,104,.60); }
70%{ box-shadow:0 0 0 6px rgba(45,158,104,0); }
100%{ box-shadow:0 0 0 0 rgba(45,158,104,0); }
}

/* ---- Gentle fade-in for page content ---- */
.block-container{
animation:leoaxis-fade-in .4s ease-out;
}

@keyframes leoaxis-fade-in{
from{ opacity:0; transform:translateY(8px); }
to{ opacity:1; transform:translateY(0); }
}

/* ---- Icon badge: entrance pop-in + tactile hover (scale, tilt, glow) ---- */
.icon-badge-chip{
transition:transform .28s cubic-bezier(.34,1.56,.64,1), box-shadow .28s ease;
animation:leoaxis-badge-pop .45s cubic-bezier(.34,1.56,.64,1);
}

@keyframes leoaxis-badge-pop{
from{ transform:scale(0.55); opacity:0; }
to{ transform:scale(1); opacity:1; }
}

.gold-heading:hover .icon-badge-chip{
transform:scale(1.12) rotate(-6deg);
box-shadow:0 0 20px 3px rgba(6,182,212,0.30);
}

/* ---- Marquee ticker — a second, distinct slideshow mechanic (continuous
   horizontal scroll) alongside the crossfade rotating-subtitle, so not
   every moving element on the page behaves the same way ---- */
.ticker-wrap{
overflow:hidden;
white-space:nowrap;
position:relative;
mask-image:linear-gradient(90deg,transparent,#000 6%,#000 94%,transparent);
-webkit-mask-image:linear-gradient(90deg,transparent,#000 6%,#000 94%,transparent);
}

.ticker-track{
display:inline-flex;
gap:28px;
animation:leoaxis-ticker-scroll 26s linear infinite;
padding-right:28px;
}

.ticker-wrap:hover .ticker-track{
animation-play-state:paused;
}

@keyframes leoaxis-ticker-scroll{
0%{ transform:translateX(0); }
100%{ transform:translateX(-50%); }
}

.ticker-item{
display:inline-flex;
align-items:center;
gap:7px;
color:var(--text-secondary);
font-size:13px;
white-space:nowrap;
}

.ticker-dot{
width:5px;
height:5px;
border-radius:50%;
background:var(--accent-teal-bright);
flex-shrink:0;
}

/* ============================================================
   LOGIN PAGE
   ============================================================ */

.login-page-wrap{
display:flex;
align-items:stretch;
min-height:calc(100vh - 100px);
gap:0;
}

.login-left{
flex:1.15;
padding-right:0;
}

.login-right{
flex:1;
padding-left:0;
}

.auth-branding{
text-align:center;
padding:20px 10px 28px 10px;
}

.auth-branding .brand-logo{
width:56px;
height:56px;
border-radius:16px;
background:linear-gradient(135deg,var(--accent-purple),var(--accent-teal));
border:1px solid rgba(6,182,212,0.3);
display:inline-flex;
align-items:center;
justify-content:center;
margin-bottom:14px;
box-shadow:0 8px 24px rgba(61,34,112,0.4);
}

.auth-branding h1{
font-size:28px;
font-weight:700;
color:var(--text-primary);
margin:0 0 6px 0;
letter-spacing:-0.02em;
}

.auth-branding p{
font-size:14px;
color:var(--text-secondary);
margin:0;
}

.auth-form-card{
background:var(--bg-panel);
border:1px solid var(--border-soft);
border-radius:var(--radius-lg);
padding:32px 30px;
}

.auth-slideshow{
position:relative;
min-height:460px;
border-radius:var(--radius-lg);
overflow:hidden;
border:1px solid var(--border-soft);
background:var(--bg-panel);
}

.auth-slide{
position:absolute;
inset:0;
display:flex;
flex-direction:column;
justify-content:center;
align-items:flex-start;
gap:14px;
padding:44px;
opacity:0;
animation:leoaxis-slide-cycle 16s infinite;
}

.auth-slide:nth-child(1){ animation-delay:0s; }
.auth-slide:nth-child(2){ animation-delay:4s; }
.auth-slide:nth-child(3){ animation-delay:8s; }
.auth-slide:nth-child(4){ animation-delay:12s; }

@keyframes leoaxis-slide-cycle{
0%{ opacity:0; }
3%{ opacity:1; }
22%{ opacity:1; }
27%{ opacity:0; }
100%{ opacity:0; }
}

.auth-slide-icon{
width:48px;
height:48px;
border-radius:12px;
background:rgba(6,182,212,0.12);
border:1px solid rgba(6,182,212,0.35);
display:flex;
align-items:center;
justify-content:center;
}

.auth-slide h3{
margin:0;
color:var(--text-primary);
font-size:24px;
font-family:'Cormorant Garamond',serif;
font-weight:700;
line-height:1.3;
}

.auth-slide p{
margin:0;
color:var(--text-secondary);
font-size:14px;
max-width:320px;
line-height:1.6;
}

.auth-slide-dots{
position:absolute;
bottom:18px;
right:22px;
display:flex;
gap:6px;
}

.auth-slide-dot{
width:6px;
height:6px;
border-radius:50%;
background:rgba(255,255,255,0.25);
transition:background .3s;
}

.auth-slide-gradient-overlay{
position:absolute;
bottom:0;
left:0;
right:0;
height:35%;
background:linear-gradient(to top, rgba(8,7,18,0.55) 0%, transparent 100%);
pointer-events:none;
}

/* ============================================================
   DASHBOARD HEADER
   ============================================================ */

.dashboard-header-inner{
display:flex;
justify-content:space-between;
align-items:center;
flex-wrap:wrap;
gap:16px;
}

.dashboard-header-left{}

.dashboard-header-right{
display:flex;
align-items:center;
gap:10px;
flex-wrap:wrap;
}

.dashboard-nav-btn{
display:inline-flex;
align-items:center;
gap:7px;
background:rgba(61,34,112,0.5);
border:1px solid rgba(107,71,184,0.45);
color:var(--text-primary);
padding:8px 18px;
border-radius:var(--radius-sm);
font-size:13px;
font-weight:600;
letter-spacing:0.03em;
cursor:pointer;
transition:all .2s ease;
text-decoration:none;
}

.dashboard-nav-btn:hover{
background:rgba(107,71,184,0.6);
border-color:var(--accent-teal-bright);
transform:translateY(-1px);
box-shadow:0 6px 16px rgba(54,212,192,.18);
}

/* ---- Heading text styling ---- */
.gold-heading .gh-text{
  color: var(--text-primary) !important;
  position:relative;
  display:inline-block;
}

.gold-heading .gh-text::after{
  content:"";
  position:absolute;
  left:0;
  bottom:-4px;
  height:2px;
  width:0;
  background:linear-gradient(90deg,var(--accent-gold),var(--accent-teal));
  transition:width .35s ease;
}

.gold-heading:hover .gh-text::after{
  width:100%;
}

/* ---- Card layouts ---- */
.header-banner,
.info-card,
.auth-slideshow,
.auth-form-card{
  position:relative;
  overflow:hidden;
}

/* ---- Rotating subtitle ---- */
.rotating-subtitle{
position:relative;
min-height:28px;
margin-bottom:24px;
}

.rotating-subtitle span{
position:absolute;
left:0; top:0;
width:100%;
font-size:16px;
color:var(--text-secondary);
font-family:'Inter',sans-serif;
font-weight:400;
opacity:0;
animation:leoaxis-subtitle-cycle 9s infinite;
}

.rotating-subtitle span:nth-child(1){ animation-delay:0s; }
.rotating-subtitle span:nth-child(2){ animation-delay:3s; }
.rotating-subtitle span:nth-child(3){ animation-delay:6s; }

@keyframes leoaxis-subtitle-cycle{
0%{ opacity:0; transform:translateY(4px); }
4%{ opacity:1; transform:translateY(0); }
29%{ opacity:1; }
34%{ opacity:0; }
100%{ opacity:0; }
}

/* ---- Sidebar radio nav ---- */
div[data-testid="stSidebarNav"], [data-testid="stSidebarNavItems"]{
display:none !important;
}

/* ---- Progress bar ---- */
div[data-testid="stProgress"] > div > div{
background:linear-gradient(90deg, var(--accent-teal), var(--accent-gold)) !important;
border-radius:999px;
}

div[data-testid="stProgress"] > div{
background:rgba(255,255,255,0.06) !important;
border-radius:999px;
}

/* ---- Theme Toggle Floating Button (below Deploy button) ---- */
div:has(> .toggle-anchor) + div[data-testid="stButton"] {
  position: fixed !important;
  top: 55px !important;
  right: 25px !important;
  z-index: 999999 !important;
}

div:has(> .toggle-anchor) + div[data-testid="stButton"] button {
  background: var(--bg-panel) !important;
  border: 1px solid var(--border-soft) !important;
  color: var(--text-primary) !important;
  border-radius: 50% !important;
  width: 38px !important;
  height: 38px !important;
  font-size: 16px !important;
  display: flex !important;
  align-items: center !important;
  justify-content: center !important;
  box-shadow: 0 4px 12px rgba(0,0,0,0.18) !important;
  cursor: pointer;
  transition: all 0.2s ease !important;
  padding: 0 !important;
}

div:has(> .toggle-anchor) + div[data-testid="stButton"] button:hover {
  transform: scale(1.08) !important;
  border-color: var(--accent-teal-bright) !important;
  box-shadow: 0 6px 16px rgba(54,212,192,.22) !important;
}

</style>
""", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# AUTH — email/password accounts with a JWT session token, plus lead capture
# ---------------------------------------------------------------------------

DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
SIGNUPS_PATH = os.path.join(DATA_DIR, "signups.jsonl")
ENQUIRIES_PATH = os.path.join(DATA_DIR, "enquiries.jsonl")
HISTORY_PATH = os.path.join(DATA_DIR, "history.jsonl")
LEADS_PATH = os.path.join(DATA_DIR, "leads.jsonl")

EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def save_signup(record: dict) -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(SIGNUPS_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")


def save_enquiry(record: dict) -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(ENQUIRIES_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")


def save_history(email: str, info: dict, decision: str) -> dict:
    """Thin wrapper — the actual storage (with id/status/due_date for the
    follow-up queue and pipeline features) lives in tools/leads_store.py."""
    return save_history_record(email, info, decision)


def maybe_alert_admins_pursue_now(record: dict) -> None:
    """Fires an email to every configured admin the moment a lead scores
    PURSUE NOW, so the sales team doesn't rely on someone happening to
    check the dashboard. Silently does nothing if SMTP isn't configured
    or there are no admin emails set — never blocks the analysis flow."""

    if record.get("decision") != "PURSUE NOW":
        return
    if not email_is_configured():
        return

    recipients = sorted(ADMIN_EMAILS | ADDED_ADMIN_EMAILS) if "ADMIN_EMAILS" in globals() else []
    if not recipients:
        return

    company = record.get("company_name") or "A prospect"
    body = (
        f"{company} just scored PURSUE NOW (lead score {record.get('lead_score')}/100).\n\n"
        f"Business type: {record.get('business_type')}\n"
        f"Website quality: {record.get('website_quality_score')}/100\n"
        f"Analyzed by: {record.get('email')}\n"
        f"Analyzed at: {record.get('analyzed_at')}\n\n"
        f"Suggested action: contact within 24-48 hours (see the Admin Dashboard's "
        f"Follow-Up Due queue for the full list).\n\n"
        f"— LeoAxis Lead Intelligence"
    )
    for admin_email in recipients:
        try:
            send_email_report(
                admin_email,
                subject=f"🔥 PURSUE NOW lead: {company}",
                body_text=body,
            )
        except Exception:
            pass  # an alert failure should never break the analysis flow


def save_lead_batch(email: str, batch_id: str, query_type: str, query_location: str, ranked: list) -> None:
    """Persists a Nearby Business Finder batch run — one line per lead —
    so it can be revisited, re-sent, or picked up by the outreach tools
    added in later phases (email/WhatsApp sending, shareable links)."""

    os.makedirs(DATA_DIR, exist_ok=True)
    with open(LEADS_PATH, "a", encoding="utf-8") as f:
        for r in ranked:
            info = r["info"]
            buy_rec = r["buy_rec"]
            record = {
                "batch_id": batch_id,
                "email": email,
                "search_type": query_type,
                "search_location": query_location,
                "rank": r["rank"],
                "company_name": info.get("company_name"),
                "address": info.get("address", ""),
                "phone": info.get("phone_numbers", [None])[0] if info.get("phone_numbers") else "",
                "contact_email": info.get("emails", [None])[0] if info.get("emails") else "",
                "maps_url": info.get("maps_url", ""),
                "has_website": bool(info.get("has_website")),
                "website_url": info.get("website_url", ""),
                "lead_score": buy_rec["lead_score"],
                "website_quality_score": buy_rec["website_quality_score"],
                "decision": buy_rec["decision"],
                "created_at": datetime.now().strftime("%d %b %Y %I:%M %p"),
            }
            f.write(json.dumps(record) + "\n")


def load_history(email: str) -> list:
    """Thin wrapper — see tools/leads_store.py."""
    from tools.leads_store import load_history as _load_history
    return _load_history(email)


def _sign_in(record: dict) -> None:
    """Stores the user in session and puts a JWT in the URL so a refresh / bookmark stays signed in."""
    token = issue_token(record)
    st.session_state.user = record
    st.session_state.token = token
    st.query_params["token"] = token


def _sign_out() -> None:
    for key in (
        "user", "token", "dash_panel", "last_lead",
        "website_cache", "no_website_cache",
        "previous_page", "_last_page", "nav_page",
    ):
        st.session_state.pop(key, None)
    if "token" in st.query_params:
        del st.query_params["token"]


# --- Auto sign-in from a token already in the URL (JWT session persistence) ---
if "user" not in st.session_state:
    url_token = st.query_params.get("token")
    if url_token:
        restored = verify_token(url_token)
        if restored:
            st.session_state.user = restored
            st.session_state.token = url_token


def render_login():

    # ---- Branding strip at the top ----
    st.markdown(f"""
    <div style="text-align:center;padding:32px 0 20px 0;">
      <div style="margin-bottom:16px;">
        {brand_mark(size=60, radius=18)}
      </div>
      <h1 style="font-family:'Inter',sans-serif;font-size:32px;font-weight:700;
                 color:var(--text-primary);margin:0 0 6px 0;letter-spacing:-0.02em;">
        LeoAxis Lead Intelligence
      </h1>
      <p style="color:var(--text-secondary);font-size:15px;margin:0;">
        AI-Powered Business Intelligence &amp; Sales Platform
      </p>
    </div>
    """, unsafe_allow_html=True)

    render_ticker([
        "Auto-Detects Website vs. No-Website Leads",
        "Scores Every Lead Out of 100",
        "Writes the Pitch &amp; Follow-Up Automatically",
        "Ranks Nearby Businesses by Priority",
        "Free Business Search — No API Key Needed",
    ])
    st.write("")

    slide_col, form_col = st.columns([1.15, 1], gap="large")

    with slide_col:
        st.markdown(f"""
        <div class="auth-slideshow">
          <div class="auth-slide-gradient-overlay"></div>
          <div class="auth-slide">
            <div class="auth-slide-icon">{icon('globe', size=24)}</div>
            <h3>Website Analysis, Instantly</h3>
            <p>Point LeoAxis AI at any business website and get an SEO, speed, and
            contactability breakdown in seconds.</p>
          </div>
          <div class="auth-slide">
            <div class="auth-slide-icon">{icon('target', size=24)}</div>
            <h3>Automatic Scenario Detection</h3>
            <p>The AI first detects whether a prospect already has a website, then
            routes it through the right lead-generation path automatically.</p>
          </div>
          <div class="auth-slide">
            <div class="auth-slide-icon">{icon('sparkles', size=24)}</div>
            <h3>Lead Priority at a Glance</h3>
            <p>Every lead gets a clear priority call — Pursue Now, Nurture, or
            Long-Term Watch — with the reasons spelled out.</p>
          </div>
          <div class="auth-slide">
            <div class="auth-slide-icon">{icon('download', size=24)}</div>
            <h3>Client-Ready Reports</h3>
            <p>Export every analysis as a polished PDF or Markdown report to hand
            straight to the sales team.</p>
          </div>
        </div>
        """, unsafe_allow_html=True)

    with form_col:
        form_card = st.container(border=True)

        with form_card:

            tab_login, tab_register = st.tabs(["  Sign In  ", "  Create Account  "])

            # -------------------- SIGN IN (returning users) --------------------
            with tab_login:
                st.markdown('<div style="padding:8px 0 4px 0;"></div>', unsafe_allow_html=True)

                with st.form("login_form"):

                    email = st.text_input("Email address", placeholder="you@company.com", key="login_email")
                    password = st.text_input("Password", type="password", key="login_password")

                    st.markdown('<div style="height:4px;"></div>', unsafe_allow_html=True)
                    submitted = st.form_submit_button("Sign In  →", use_container_width=True)

                    if submitted:

                        if not email.strip() or not password:
                            st.warning("Please enter your email and password.")
                        else:
                            record = authenticate(email, password)

                            if record:
                                _sign_in(record)
                                st.rerun()
                            else:
                                st.error("Incorrect email or password. New here? Use the Create Account tab.")

            # -------------------- CREATE ACCOUNT (first-time users) --------------------
            with tab_register:
                st.markdown('<div style="padding:8px 0 4px 0;"></div>', unsafe_allow_html=True)

                with st.form("register_form"):

                    full_name = st.text_input("Full Name", placeholder="Jane Doe")
                    age = st.number_input("Age", min_value=13, max_value=100, value=25, step=1)
                    email_r = st.text_input("Email address", placeholder="you@company.com", key="reg_email")
                    password_r = st.text_input("Password", type="password", key="reg_password", help="Minimum 6 characters.")
                    password_confirm = st.text_input("Confirm Password", type="password", key="reg_password_confirm")

                    st.markdown('<div style="height:4px;"></div>', unsafe_allow_html=True)
                    submitted_r = st.form_submit_button("Create Account & Enter  →", use_container_width=True)

                    if submitted_r:

                        if not full_name.strip():
                            st.warning("Please enter your full name.")
                        elif not EMAIL_PATTERN.match(email_r.strip()):
                            st.warning("Please enter a valid email address.")
                        elif len(password_r) < 6:
                            st.warning("Password must be at least 6 characters.")
                        elif password_r != password_confirm:
                            st.warning("Passwords do not match.")
                        elif user_exists(email_r):
                            st.warning("An account with this email already exists — please use Sign In instead.")
                        else:

                            record = register_user(full_name, age, email_r, password_r)

                            try:
                                save_signup({**record, "signed_in_at": datetime.now().strftime("%d %b %Y %I:%M %p")})
                            except Exception:
                                pass  # non-fatal — sign-in still proceeds even if the log write fails

                            _sign_in(record)
                            st.rerun()

    # ---- Trust bar at the bottom of login ----
    st.markdown(f"""
    <div style="display:flex;justify-content:center;gap:28px;flex-wrap:wrap;
                padding:20px 0 8px 0;border-top:1px solid rgba(255,255,255,0.06);margin-top:24px;">
      <span style="color:#5a576e;font-size:13px;display:flex;align-items:center;gap:6px;">
        {icon('shield', size=14, color='#5a576e')} Salted password hashing
      </span>
      <span style="color:#5a576e;font-size:13px;display:flex;align-items:center;gap:6px;">
        {icon('lock', size=14, color='#5a576e')} JWT session tokens
      </span>
      <span style="color:#5a576e;font-size:13px;display:flex;align-items:center;gap:6px;">
        {icon('sparkles', size=14, color='#5a576e')} AI-Powered Analysis
      </span>
    </div>
    """, unsafe_allow_html=True)


if "user" not in st.session_state:
    render_login()
    st.stop()


user = st.session_state.user

# Floating Theme Toggle Button using adjacent sibling CSS targeting
st.markdown('<div class="toggle-anchor"></div>', unsafe_allow_html=True)
theme_icon = "☀️" if st.session_state.theme == "dark" else "🌙"
if st.button(theme_icon, key="theme_toggle_btn"):
    st.session_state.theme = "light" if st.session_state.theme == "dark" else "dark"
    st.rerun()


# ---------------------------------------------------------------------------
# HEADER
# ---------------------------------------------------------------------------

live_badge = "AI: Live" if is_live() else "AI: Offline"

_pulse = "<span class='pulse-dot'></span>" if is_live() else ""

st.markdown(f"""
<div class="header-banner">
  <div class="dashboard-header-inner">
    <div class="dashboard-header-left" style="display:flex;align-items:flex-start;gap:14px;">
      <div style="flex-shrink:0;margin-top:2px;">{brand_mark(size=48, radius=14)}</div>
      <div style="min-width:0;">
        {heading('brain', 'LeoAxis Lead Intelligence', size=38, show_icon=False)}
        <div class="rotating-subtitle" style="min-height:24px;margin-bottom:0;margin-top:4px;">
          <span>AI Powered Business Intelligence &amp; Lead Analysis Platform</span>
          <span>Detects the Scenario. Scores the Lead. Writes the Pitch.</span>
          <span>From First Click to Client-Ready Report — Automatically.</span>
        </div>
      </div>
    </div>
    <div class="dashboard-header-right">
      <span class="badge">{icon('user', size=13)} {user['full_name']}</span>
      <span class="badge badge-teal">{_pulse}{icon('sparkles', size=13)} {live_badge}</span>
    </div>
  </div>
  <div style="margin-top:14px;padding-top:14px;border-top:1px solid var(--border-soft);
              display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
    <span style="color:var(--text-secondary);font-size:13px;font-weight:600;
                 text-transform:uppercase;letter-spacing:0.04em;">Talk to LeoAxis:</span>
    <a href="https://wa.me/{LEOAXIS_PHONE_WA}?text={requests_quote('Hi LeoAxis, I have a question about Lead Intelligence.')}"
       target="_blank" style="text-decoration:none;">
      <span class="badge badge-teal" style="cursor:pointer;font-weight:600;">
        {icon('phone', size=13)} WhatsApp {LEOAXIS_PHONE_DISPLAY}
      </span>
    </a>
    <a href="tel:+{LEOAXIS_PHONE_WA}" style="text-decoration:none;">
      <span class="badge" style="cursor:pointer;font-weight:600;">{icon('phone', size=13)} Call</span>
    </a>
    <a href="mailto:{LEOAXIS_EMAIL}" style="text-decoration:none;">
      <span class="badge" style="cursor:pointer;font-weight:600;">{icon('mail', size=13)} Email</span>
    </a>
  </div>
  <div style="margin-top:12px;">
    <div class="ticker-wrap">
      <div class="ticker-track">
        <span class="ticker-item"><span class="ticker-dot"></span>Auto-Detects Website vs. No-Website Leads</span>
        <span class="ticker-item"><span class="ticker-dot"></span>Scores Every Lead Out of 100</span>
        <span class="ticker-item"><span class="ticker-dot"></span>Writes the Pitch &amp; Follow-Up Automatically</span>
        <span class="ticker-item"><span class="ticker-dot"></span>Ranks Nearby Businesses by Priority</span>
        <span class="ticker-item"><span class="ticker-dot"></span>Free Business Search — No API Key Needed</span>
        <span class="ticker-item"><span class="ticker-dot"></span>Auto-Detects Website vs. No-Website Leads</span>
        <span class="ticker-item"><span class="ticker-dot"></span>Scores Every Lead Out of 100</span>
        <span class="ticker-item"><span class="ticker-dot"></span>Writes the Pitch &amp; Follow-Up Automatically</span>
        <span class="ticker-item"><span class="ticker-dot"></span>Ranks Nearby Businesses by Priority</span>
        <span class="ticker-item"><span class="ticker-dot"></span>Free Business Search — No API Key Needed</span>
      </div>
    </div>
  </div>
</div>
""", unsafe_allow_html=True)

st.sidebar.markdown(f"""
<div style="padding:18px 4px 10px 4px;text-align:center;">
  <div style="margin-bottom:10px;">
    {brand_mark(size=44, radius=12)}
  </div>
  <div style="font-family:'Inter',sans-serif;font-size:20px;font-weight:700;
              color:var(--accent-gold-bright);letter-spacing:-0.01em;">LeoAxis</div>
  <div style="font-size:11px;color:var(--text-muted);margin-top:2px;letter-spacing:0.06em;
              text-transform:uppercase;">Lead Intelligence</div>
</div>
""", unsafe_allow_html=True)

st.sidebar.markdown("---")

st.sidebar.markdown(f"""
<div style="background:rgba(15,16,35,0.6);border:1px solid rgba(255,255,255,0.06);
            border-radius:10px;padding:12px 14px;margin-bottom:10px;">
  <div style="font-size:11px;color:var(--text-muted);text-transform:uppercase;
              letter-spacing:0.08em;margin-bottom:4px;">Signed in as</div>
  <div style="font-size:14px;color:var(--text-primary);font-weight:600;">{user['full_name']}</div>
  <div style="font-size:12px;color:var(--text-secondary);">{user.get('email','')}</div>
</div>
""", unsafe_allow_html=True)

if st.sidebar.button("Sign Out", use_container_width=True, key="sidebar_logout_btn"):
    _sign_out()
    st.rerun()

st.sidebar.markdown("---")

if st.session_state.theme == "light":
    st.markdown("""
    <style>
    :root{
      --bg-deep:#f4f5f7;
      --bg-panel:#ffffff;
      --bg-input:#f8f9fb;
      --bg-panel-hover:#f0f1f5;
      --border-gold:rgba(124,58,237,0.22);
      --border-soft:rgba(0,0,0,0.10);
      --border-subtle:rgba(0,0,0,0.05);
      --accent-gold:#0d9488;
      --accent-gold-bright:#0f766e;
      --accent-gold-dim:rgba(13,148,136,0.10);
      --accent-purple:#7c3aed;
      --accent-purple-light:#a78bfa;
      --accent-teal:#0d9488;
      --accent-teal-bright:#14b8a6;
      --accent-teal-dim:rgba(13,148,136,0.10);
      --accent-coral:#E11D48;
      --accent-coral-bright:#BE123C;
      --accent-coral-dim:rgba(225,29,72,0.10);
      --accent-sky:#0284C7;
      --accent-sky-bright:#0369A1;
      --accent-sky-dim:rgba(2,132,199,0.10);
      --text-primary:#18181b;
      --text-secondary:#52525b;
      --text-muted:#71717a;
      --success:#15803d;
      --success-dim:rgba(21,128,61,0.12);
      --warning:#b45309;
      --warning-dim:rgba(180,83,9,0.12);
      --danger:#b91c1c;
      --danger-dim:rgba(185,28,28,0.12);
    }
    .stApp{
    background:
      radial-gradient(ellipse at 8% 6%, rgba(13,148,136,0.06) 0%, transparent 36%),
      radial-gradient(ellipse at 94% 8%, rgba(124,58,237,0.07) 0%, transparent 38%),
      linear-gradient(165deg,#f7f8fa 0%,#ffffff 45%,#f4f5f7 100%) !important;
    }
    section[data-testid="stSidebar"]{
    background:linear-gradient(180deg,#ffffff,#f7f8fa,#f4f5f7) !important;
    border-right:1px solid var(--border-gold);
    }
    .header-banner{
    background:linear-gradient(135deg,#ffffff,#f7f8fa) !important;
    }
    </style>
    """, unsafe_allow_html=True)

CATEGORIES = ["Restaurant", "Retail", "Healthcare", "Construction", "Education", "Other"]

# Maps a free-text Nearby Business Finder search term (e.g. "school",
# "dental clinic") onto one of the fixed CATEGORIES used elsewhere in the
# app, so leads found via Maps score consistently with manually-entered
# leads on the other two analysis pages.
_SEARCH_TERM_TO_CATEGORY = {
    "restaurant": "Restaurant", "cafe": "Restaurant", "bakery": "Restaurant",
    "sweets": "Restaurant", "hotel": "Restaurant",
    "supermarket": "Retail", "grocery": "Retail", "electronics store": "Retail",
    "clothing store": "Retail", "salon": "Retail", "spa": "Retail",
    "hospital": "Healthcare", "clinic": "Healthcare", "dental clinic": "Healthcare",
    "dentist": "Healthcare", "pharmacy": "Healthcare", "gym": "Healthcare",
    "fitness centre": "Healthcare",
    "construction": "Construction", "real estate": "Construction",
    "school": "Education", "college": "Education", "university": "Education",
}


def _guess_category(search_term: str) -> str:
    return _SEARCH_TERM_TO_CATEGORY.get(search_term.strip().lower(), "Other")


def _build_synthetic_lead(maps_result: dict, search_term: str) -> dict:
    """Builds the same kind of synthetic info dict as the 'Business Has No
    Website' page, but sourced from a Nearby Business Finder / Maps result
    instead of manual entry — so a Maps lead with no site scores and reads
    exactly like one entered by hand."""

    name = maps_result.get("name", "Unknown Business")
    phone = (maps_result.get("phone") or "").strip()
    category = _guess_category(search_term)

    return {
        "company_name": name,
        "business_type": category,
        "website_quality_score": 0,
        "lead_score": 95 if phone else 80,
        "recommended_service": "Website Development & Digital Launch Package",
        "emails": [],
        "phone_numbers": [phone] if phone else [],
        "contact_page": False,
        "social_media": [],
        "has_website": False,
        "recommendations": [
            f"Build a professional website for {name}.",
            "Set up a Google Business Profile for local search visibility.",
            "Establish a presence on at least one major social platform.",
            "Implement local SEO targeting the business's city.",
        ],
    }

ADMIN_EMAILS = {e.strip().lower() for e in (get_secret("ADMIN_EMAILS", "") or "").split(",") if e.strip()}
ADDED_ADMIN_EMAILS = {a["email"] for a in load_added_admins()}
is_admin = user.get("email", "").strip().lower() in (ADMIN_EMAILS | ADDED_ADMIN_EMAILS)

PAGES = [
    "Smart Analysis", "Business Has Website", "Business Has No Website",
    "Nearby Business Finder", "AI Assistant", "Dashboard", "About LeoAxis",
]
if is_admin:
    PAGES = PAGES + ["Admin Dashboard"]

if "nav_page" not in st.session_state:
    st.session_state.nav_page = PAGES[0]

if "lang" not in st.session_state:
    st.session_state.lang = "en"

if "_pending_nav" in st.session_state:
    st.session_state.nav_page = st.session_state.pop("_pending_nav")


def go_to_page(target_page: str) -> None:
    st.session_state._pending_nav = target_page
    st.rerun()


st.sidebar.markdown("---")

st.sidebar.markdown("""
<div style="margin-bottom:10px;padding:0 4px;">
  <div style="font-size:11px;color:var(--text-muted);text-transform:uppercase;
              letter-spacing:0.08em;font-weight:600;">Navigation</div>
</div>
""", unsafe_allow_html=True)

for p in PAGES:
    is_active = (st.session_state.nav_page == p)
    if st.sidebar.button(p, key=f"nav_btn_{p.replace(' ', '_').lower()}", use_container_width=True, type="primary" if is_active else "secondary"):
        go_to_page(p)

st.sidebar.markdown("---")
st.sidebar.selectbox(
    "Report Language", options=list(LANGUAGES.keys()), format_func=lambda k: LANGUAGES[k],
    key="lang",
)

page = st.session_state.nav_page

if "_last_page" not in st.session_state:
    st.session_state._last_page = page

if page != st.session_state._last_page:
    st.session_state.previous_page = st.session_state._last_page
    st.session_state._last_page = page

# Log this page view once per actual navigation (not on every internal
# rerun/widget interaction within the same page) — feeds the Admin Dashboard.
if "_last_logged_page" not in st.session_state or st.session_state._last_logged_page != page:
    try:
        log_page_view(user.get("email", "unknown"), page)
    except Exception:
        pass
    st.session_state._last_logged_page = page


def render_back_button():
    prev = st.session_state.get("previous_page")
    if prev and prev != page:
        if st.button(f"← Back to {prev}", key=f"back_btn_{page.replace(' ', '_').lower()}"):
            go_to_page(prev)



# ---------------------------------------------------------------------------
# SMART ANALYSIS — auto-detects the scenario and routes automatically
# ---------------------------------------------------------------------------

if page == "Smart Analysis":

    render_back_button()

    st.markdown(heading('sparkles', 'Smart Lead Analysis', size=42), unsafe_allow_html=True)
    rotating_subtitle([
        "Enter a business name or website — LeoAxis AI does the rest.",
        "Detects an existing website vs. no website, automatically.",
        "One click. Right path. No manual scenario picking.",
    ])

    smart_input = st.text_input(
        "Business Name or Website",
        placeholder="e.g. https://example.com   or   Sri Balaji Sweets"
    )

    smart_col1, smart_col2 = st.columns(2)
    with smart_col1:
        smart_city = st.text_input("City (used only if no website is found)", placeholder="e.g. Vijayawada")
    with smart_col2:
        smart_contact = st.text_input("Contact — phone or email (optional)", placeholder="optional")

    if st.button("Detect & Analyze", use_container_width=True):

        candidate = smart_input.strip()

        if not candidate:
            st.warning("Please enter a business name or website.")
            st.stop()

        looks_like_url = "." in candidate and " " not in candidate
        detected_url = None

        if looks_like_url:
            probe_url = candidate if candidate.lower().startswith("http") else f"https://{candidate}"
            with st.spinner("Detecting scenario..."):
                probe = analyze_website(probe_url)
            if probe.get("success"):
                detected_url = probe_url

        if detected_url:
            st.success("Scenario Detected: Existing Website — routing to Website Analysis.")
            st.session_state.auto_prefill_website = detected_url
            go_to_page("Business Has Website")
        else:
            st.success("Scenario Detected: No Active Website — routing to Opportunity Generation.")
            st.session_state.auto_prefill_no_website = {
                "business": candidate,
                "category": "Other",
                "city": smart_city.strip(),
                "contact": smart_contact.strip(),
            }
            go_to_page("Business Has No Website")


# ---------------------------------------------------------------------------
# SCENARIO 1 — Business Has Website
# ---------------------------------------------------------------------------

elif page == "Business Has Website":

    render_back_button()

    st.markdown(heading('globe', 'Business Website Analyzer', size=42), unsafe_allow_html=True)
    rotating_subtitle([
        "Analyze any business website using AI and generate lead intelligence.",
        "SEO, speed, contactability, and social presence — scored in seconds.",
        "Ends with a sales pitch and follow-up email, ready to send.",
    ])

    _auto_website = st.session_state.pop("auto_prefill_website", "")
    if _auto_website:
        st.info("Auto-routed here by Smart Analysis — running the analysis now.")

    website = st.text_input(
        "Enter Business Website",
        value=_auto_website or st.session_state.get("website_cache", {}).get("website", ""),
        placeholder="https://example.com"
    )

    analyze = st.button("Analyze Website", use_container_width=True)

    _cache = st.session_state.get("website_cache")
    run_fresh = analyze or bool(_auto_website)

    if not run_fresh and _cache:
        website = _cache["website"]
        info = _cache["info"]
        ai_recommendation = _cache["ai_recommendation"]
        sales_pitch = _cache["sales_pitch"]
        followup_email = _cache["followup_email"]
        next_action = _cache["next_action"]
        st.info("Showing your last analysis. Click 'Analyze Website' above to run a new one.")

    if run_fresh or _cache:

        if run_fresh:

            if website.strip() == "":
                st.warning("Please enter a website.")
                st.stop()

            with st.spinner("Analyzing..."):
                info = analyze_website(website)

            if not info.get("success"):
                st.error(f"Couldn't reach that website. ({info.get('error', 'Unknown error')})")
                st.info("Double-check the URL and try again.")
                st.stop()

            _dup = find_recent_duplicate(user["email"], info.get("final_url", ""), info.get("company_name", ""))
            if _dup:
                st.warning(
                    f"You already analyzed **{_dup.get('company_name', 'this business')}** on "
                    f"{_dup.get('analyzed_at', 'a previous visit')} — decision was **{_dup.get('decision', 'unknown')}**. "
                    f"Showing a fresh analysis below; check the Dashboard to avoid double-pitching the same lead."
                )

            with st.spinner("Generating AI insights..."):
                ai_recommendation = generate_recommendation(info)
                sales_pitch = generate_pitch(info)
                followup_email = generate_followup(info)
                next_action = suggest_next_action(info)

            st.session_state.website_cache = {
                "website": website,
                "info": info,
                "ai_recommendation": ai_recommendation,
                "sales_pitch": sales_pitch,
                "followup_email": followup_email,
                "next_action": next_action,
            }

        st.success("Analysis Completed Successfully")

        if info.get("limited_scrape"):
            st.warning(
                "This site appears to block automated requests or renders its content "
                "with JavaScript (common for large platforms like Amazon, Google, etc.). "
                "The score below likely understates the real site — treat it as inconclusive."
            )

        # --- Quick nav pills to jump down the page ---
        nav_items = [
            ("chart", "Overview", "overview"),
            ("clipboard", "Summary", "summary"),
            ("heart", "Health", "health"),
            ("building", "Insights", "insights"),
            ("phone", "Contacts", "contacts"),
            ("briefcase", "Recommendation", "recommendation"),
            ("sparkles", "AI Report", "ai-report"),
            ("megaphone", "Pitch", "pitch"),
            ("mail", "Follow-up", "followup"),
        ]

        pills_html = "".join(
            f"<a class='nav-pill' href='#{anchor_id}'>{icon(name, size=14)} {label}</a>"
            for name, label, anchor_id in nav_items
        )

        st.markdown(f"<div style='margin:14px 0 22px 0;'>{pills_html}</div>", unsafe_allow_html=True)

        st.divider()

        anchor("overview")
        st.markdown(heading('chart', 'Website Overview'), unsafe_allow_html=True)
        st.write("")

        col1, col2, col3, col4 = st.columns(4)

        def metric_card(col, icon_name, title, value, caption, value_color="var(--text-primary)"):
            with col:
                col.markdown(f"""
                <div class="info-card" style="text-align:center;">
                {icon(icon_name, size=22)}
                <h4 style="margin:8px 0 4px 0;">{title}</h4>
                <h2 style="margin:0;color:{value_color};">{value}</h2>
                <p style="color:var(--text-secondary);margin-top:4px;">{caption}</p>
                </div>
                """, unsafe_allow_html=True)

        metric_card(col1, "check", "Status", info.get("status"), "Website Online")

        https_status = "Enabled" if info.get("https") else "Disabled"
        metric_card(col2, "shield", "HTTPS", https_status, "Secure Connection")

        metric_card(col3, "bolt", "Speed", info.get("response_time"), "Response Time")

        score = info.get("lead_score", 0)
        color = "var(--success)"
        if score < 80:
            color = "var(--warning)"
        if score < 60:
            color = "var(--danger)"
        metric_card(col4, "target", "Lead Score", score, "Sales Opportunity", color)

        st.divider()

        anchor("summary")
        st.markdown(heading('clipboard', 'Analysis Summary'), unsafe_allow_html=True)
        st.write("")

        left, right = st.columns(2)

        with left:
            st.markdown(f"<div class='info-card'>{heading('building', 'Company', size=18)}<p><b>{info.get('company_name')}</b></p></div>", unsafe_allow_html=True)
            st.write("")
            st.markdown(f"<div class='info-card'>{heading('globe', 'Business', size=18)}<p><b>{info.get('business_type')}</b></p></div>", unsafe_allow_html=True)
            st.write("")
            st.markdown(f"<div class='info-card'>{heading('star', 'Website Quality', size=18)}<p><b>{info.get('website_quality_score')}/100</b></p></div>", unsafe_allow_html=True)

        with right:
            st.markdown(f"<div class='info-card'>{heading('target', 'Lead Score', size=18)}<p><b>{info.get('lead_score')}/100</b></p></div>", unsafe_allow_html=True)
            st.write("")
            st.markdown(f"<div class='info-card'>{heading('briefcase', 'Recommended Service', size=18)}<p><b>{info.get('recommended_service')}</b></p></div>", unsafe_allow_html=True)
            st.write("")
            st.markdown(f"<div class='info-card'>{heading('shield', 'HTTPS', size=18)}<p><b>{'Enabled' if info.get('https') else 'Disabled'}</b></p></div>", unsafe_allow_html=True)

        st.divider()

        anchor("health")
        st.markdown(heading('heart', 'Website Health'), unsafe_allow_html=True)
        st.write("")

        score = info.get("website_quality_score", 0)
        st.progress(score / 100)

        if score >= 90:
            health = "Excellent"
            description = "Highly optimized website with strong business presence."
        elif score >= 75:
            health = "Good"
            description = "Good website with a few improvement opportunities."
        elif score >= 55:
            health = "Average"
            description = "Several improvements can increase online presence."
        else:
            health = "Needs Improvement"
            description = "Significant improvements are recommended."

        left, right = st.columns([1, 2])

        with left:
            st.metric("Website Score", f"{score}/100")

        with right:
            st.markdown(f"""
            <h3 style="margin-bottom:6px;">{health}</h3>
            <p style="color:var(--text-secondary);">{description}</p>
            <p style="margin-top:14px;">The score is calculated using:</p>
            <ul style="color:var(--text-secondary);">
            <li>HTTPS &amp; response speed</li>
            <li>SEO signals (title, meta, structured data)</li>
            <li>Mobile viewport tag</li>
            <li>Contact information &amp; contact page</li>
            <li>Social presence &amp; content depth</li>
            </ul>
            """, unsafe_allow_html=True)

        anchor("insights-info")
        st.markdown(heading('globe', 'Website Information'), unsafe_allow_html=True)
        st.write("")

        left, right = st.columns(2)

        with left:
            st.markdown(f"""
            <div class="info-card">
            {heading('building', 'Company', size=16)}
            <p><b>{info.get("company_name")}</b></p>
            <hr/>
            {heading('globe', 'Business Type', size=16)}
            <p><b>{info.get("business_type")}</b> &nbsp;·&nbsp; Confidence: <b>{info.get("business_confidence", 0)}%</b></p>
            <hr/>
            {heading('file', 'Website Title', size=16)}
            <p>{info.get("title")}</p>
            </div>
            """, unsafe_allow_html=True)

        with right:
            st.markdown(f"""
            <div class="info-card">
            {heading('globe', 'Final URL', size=16)}
            <p><a href="{info.get('final_url')}" style="color:var(--accent-gold-bright);">{info.get("final_url")}</a></p>
            <hr/>
            {heading('map', 'Language', size=16)}
            <p><b>{info.get("language")}</b></p>
            </div>
            """, unsafe_allow_html=True)

            st.write("")

            grade = info.get("grade", "")
            grade_colors = {"A": "var(--success)", "B": "var(--accent-teal-bright)", "C": "var(--warning)", "D": "var(--accent-coral-bright)", "F": "var(--danger)"}
            grade_color = grade_colors.get(grade, "var(--text-secondary)")

            gcol1, gcol2 = st.columns([1, 3])
            with gcol1:
                st.markdown(f"""
                <div style="text-align:center;padding:10px 0;">
                <div style="font-size:52px;font-weight:800;color:{grade_color};line-height:1;">{grade}</div>
                <div style="font-size:11px;color:var(--text-muted);text-transform:uppercase;letter-spacing:0.06em;margin-top:4px;">Grade</div>
                </div>
                """, unsafe_allow_html=True)
            with gcol2:
                st.markdown(heading('star', 'Website Quality', size=16), unsafe_allow_html=True)
                st.progress(info.get("website_quality_score") / 100)
                st.markdown(f"**{info.get('website_quality_score')}/100**")

            breakdown = info.get("quality_breakdown")
            if breakdown:
                st.caption("Scored across design, performance, SEO, UX, and mobile-readiness:")
                for category, points in breakdown.items():
                    bcol1, bcol2 = st.columns([3, 1])
                    with bcol1:
                        st.progress(points / 20)
                    with bcol2:
                        st.caption(f"{category} — {points}/20")

        if info.get("executive_summary"):
            st.write("")
            st.markdown(f"""
            <div class="info-card" style="border-color:{grade_color};">
            <p style="margin:0;color:var(--text-secondary);font-size:13px;text-transform:uppercase;
                      letter-spacing:0.06em;font-weight:600;">Executive Summary</p>
            <p style="margin:8px 0 0 0;font-size:15px;">{info.get("executive_summary")}</p>
            </div>
            """, unsafe_allow_html=True)

        st.divider()

        anchor("insights")
        st.markdown(heading('building', 'Business Insights'), unsafe_allow_html=True)
        st.write("")

        left, right = st.columns(2)

        with left:
            st.markdown(heading('mail', 'Email Addresses', size=18), unsafe_allow_html=True)

            emails = info.get("emails", [])
            if emails:
                for email in emails:
                    st.markdown(f"{icon('mail', size=14)} {email}", unsafe_allow_html=True)
            else:
                st.markdown(f"{icon('alert', size=14, color='var(--danger)')} No email found", unsafe_allow_html=True)

            st.markdown("---")

            st.markdown(heading('phone', 'Phone Numbers', size=18), unsafe_allow_html=True)

            phones = info.get("phone_numbers", [])
            if phones:
                for phone in phones:
                    st.markdown(f"{icon('phone', size=14)} {phone}", unsafe_allow_html=True)
            else:
                st.markdown(f"{icon('alert', size=14, color='var(--danger)')} No phone number found", unsafe_allow_html=True)

        with right:
            st.markdown(heading('share', 'Social Media', size=18), unsafe_allow_html=True)

            social = info.get("social_media", [])
            if social:
                st.markdown(" &nbsp;|&nbsp; ".join([f"**{x}**" for x in social]))
            else:
                st.markdown(f"{icon('alert', size=14, color='var(--danger)')} No social media found", unsafe_allow_html=True)

            st.markdown("---")

            st.markdown(heading('file', 'Contact Page', size=18), unsafe_allow_html=True)

            if info.get("contact_page"):
                st.success("Available")
                st.link_button("Open Contact Page", info.get("contact_page_url"))
            else:
                st.error("Contact page not found")

        st.divider()

        anchor("contacts")
        st.markdown(heading('phone', 'Contact Summary'), unsafe_allow_html=True)
        st.write("")

        contact_col1, contact_col2 = st.columns(2)

        with contact_col1:
            st.write("Email Count :", len(info.get("emails", [])))
            st.write("Phone Count :", len(info.get("phone_numbers", [])))

        with contact_col2:
            st.write("Social Platforms :", len(info.get("social_media", [])))
            st.write("Contact Page :", "Yes" if info.get("contact_page") else "No")

        st.divider()

        anchor("recommendation")
        st.markdown(heading('briefcase', 'LeoAxis Recommendation'), unsafe_allow_html=True)
        st.write("")

        st.markdown("**Recommended Service**")
        st.success(info.get("recommended_service"))

        strengths = info.get("strengths", [])
        issues = info.get("issues", [])

        sev_style = {
            "Critical": ("var(--danger)", "badge-coral"),
            "Important": ("var(--warning)", "badge-sky"),
            "Minor": ("var(--text-muted)", "badge"),
        }

        st_col, is_col = st.columns(2)

        with st_col:
            st.markdown(f"**{icon('check', size=15, color='var(--success)')} What's Working**", unsafe_allow_html=True)
            if strengths:
                for s in strengths:
                    st.markdown(f"""
                    <div style="padding:10px 14px;margin-bottom:8px;border-radius:var(--radius-md);
                                background:var(--success-dim);border-left:3px solid var(--success);
                                font-size:14px;color:var(--text-primary);">{s}</div>
                    """, unsafe_allow_html=True)
            else:
                st.caption("No confirmed strengths detected.")

        with is_col:
            st.markdown(f"**{icon('alert', size=15, color='var(--danger)')} Issues to Fix**", unsafe_allow_html=True)
            if issues:
                for iss in issues:
                    color, badge_cls = sev_style.get(iss["severity"], ("var(--text-muted)", "badge"))
                    st.markdown(f"""
                    <div style="padding:10px 14px;margin-bottom:8px;border-radius:var(--radius-md);
                                background:var(--bg-input);border-left:3px solid {color};font-size:14px;">
                    <span class="badge {badge_cls}" style="margin-bottom:5px;">{iss['severity']}</span>
                    <div style="margin-top:5px;color:var(--text-primary);">{iss['text']}</div>
                    </div>
                    """, unsafe_allow_html=True)
            else:
                st.success("No issues found.")

        st.write("")
        st.markdown("**Suggested Next Action**")
        st.markdown(f"""
        <div class="info-card" style="border-color:var(--border-gold);">
        <p style="margin:0;">{priority_badge(next_action['priority'])}</p>
        <h4 style="margin:10px 0 4px 0;">{next_action['action']}</h4>
        <p style="color:var(--text-secondary);margin:0;">{next_action['detail']}</p>
        </div>
        """, unsafe_allow_html=True)

        st.divider()

        # --- Buy Analysis — rule-based lead priority call ---
        st.session_state.last_lead = info
        buy_rec = get_buy_recommendation(info)
        if run_fresh:
            try:
                _saved_record = save_history(user["email"], info, buy_rec["decision"])
                maybe_alert_admins_pursue_now(_saved_record)
            except Exception:
                pass

        anchor("buy-analysis")
        render_buy_analysis_card(buy_rec, scenario_icon="globe")

        st.divider()

        anchor("ai-report")
        st.markdown(f"""
        <div class="info-card">
        {heading('sparkles', 'Business Intelligence Report', size=22)}
        <p style="color:var(--text-secondary);margin-top:8px;">
        The following recommendations are generated using AI after analyzing
        the business website, SEO, contact information, website quality,
        and overall online presence.
        </p>
        </div>
        """, unsafe_allow_html=True)

        st.write("")
        st.markdown(ai_recommendation)
        st.caption(f"Report Generated: {info.get('generated_at')}")

        st.divider()

        anchor("pitch")
        st.markdown(f"<div class='info-card'>{heading('megaphone', 'Sales Pitch', size=22)}</div>", unsafe_allow_html=True)
        st.write("")
        st.markdown(sales_pitch)

        if st.session_state.lang != "en":
            with st.spinner(f"Translating to {LANGUAGES[st.session_state.lang]}..."):
                translated_pitch = cached_translate(sales_pitch, st.session_state.lang)
            st.markdown(f"**{LANGUAGES[st.session_state.lang]} version — for sending to the vendor:**")
            st.markdown(translated_pitch)

        st.divider()

        anchor("followup")
        st.markdown(f"<div class='info-card'>{heading('mail', 'Follow-up Email', size=22)}</div>", unsafe_allow_html=True)
        st.write("")
        st.code(followup_email)

        if st.session_state.lang != "en":
            with st.spinner(f"Translating to {LANGUAGES[st.session_state.lang]}..."):
                translated_followup = cached_translate(followup_email, st.session_state.lang)
            st.markdown(f"**{LANGUAGES[st.session_state.lang]} version — for sending to the vendor:**")
            st.code(translated_followup)

        report = f"""
## Company
{info.get("company_name")}

## Business Type
{info.get("business_type")}

## Website
{info.get("final_url")}

## Website Quality
{info.get("website_quality_score")}/100

## Lead Score (Sales Opportunity)
{info.get("lead_score")}/100

## Business Confidence
{info.get("business_confidence")}%

## Recommended Service
{info.get("recommended_service")}

## Suggested Next Action
[{next_action['priority']}] {next_action['action']} — {next_action['detail']}

## Buy Analysis
Decision: {buy_rec['decision']}

Pros / advantages if we pursue this lead:
{chr(10).join('- ' + p for p in buy_rec['pros'])}

Points to consider:
{chr(10).join('- ' + c for c in buy_rec['cons'])}

## Business Recommendation
{ai_recommendation}

## Sales Pitch
{sales_pitch}

## Follow-up Email
{followup_email}

Generated by LeoAxis Lead Intelligence
"""

        dl_col1, dl_col2 = st.columns(2)

        with dl_col1:
            st.download_button(
                "Download Report (Markdown)",
                report,
                file_name="LeoAxis_Report.md",
                use_container_width=True
            )

        with dl_col2:
            pdf_bytes = build_pdf_report(
                title="LeoAxis Business Intelligence Report",
                subtitle=f"{info.get('company_name')} · {info.get('business_type')}",
                sections=[
                    ("Website Overview", f"Website: {info.get('final_url')}\nWebsite Quality: {info.get('website_quality_score')}/100\nLead Score: {info.get('lead_score')}/100\nBusiness Confidence: {info.get('business_confidence')}%"),
                    ("Recommended Service", info.get("recommended_service")),
                    ("Suggested Next Action", f"[{next_action['priority']}] {next_action['action']} — {next_action['detail']}"),
                    ("Buy Analysis", f"Decision: {buy_rec['decision']}\n\nPros:\n" + "\n".join(buy_rec['pros']) + "\n\nConsider:\n" + "\n".join(buy_rec['cons'])),
                    ("Business Recommendation", ai_recommendation),
                    ("Sales Pitch", sales_pitch),
                    ("Follow-up Email", followup_email),
                ],
            )
            st.download_button(
                "Download Report (PDF)",
                pdf_bytes,
                file_name="LeoAxis_Report.pdf",
                mime="application/pdf",
                use_container_width=True
            )

        render_growth_toolkit(
            info, buy_rec, pdf_bytes, key_prefix="w",
            contact_email=(info.get("emails") or [""])[0],
            contact_phone=(info.get("phone_numbers") or [""])[0],
            executive_summary=info.get("executive_summary", ""),
        )


# ---------------------------------------------------------------------------
# SCENARIO 2 — Business Has No Website
# ---------------------------------------------------------------------------

elif page == "Business Has No Website":

    render_back_button()

    st.markdown(heading('rocket', 'Business Without a Website', size=42), unsafe_allow_html=True)
    rotating_subtitle([
        "Generate an AI-driven outreach package for a business with no online presence.",
        "No website is a first-mover opportunity — not a dead end.",
        "Pitch, follow-up email, and priority call — all in one click.",
    ])

    _auto_no_website = st.session_state.pop("auto_prefill_no_website", None)
    if _auto_no_website:
        st.info("Auto-routed here by Smart Analysis — generating the opportunity now.")

    _cache2 = st.session_state.get("no_website_cache")
    _prefill = _auto_no_website or (_cache2["form"] if _cache2 else None)

    with st.form("no_website_form"):

        business = st.text_input(
            "Business Name",
            value=_prefill["business"] if _prefill else "",
            placeholder="e.g. Sri Balaji Sweets"
        )

        category = st.selectbox(
            "Category",
            CATEGORIES,
            index=CATEGORIES.index(_prefill["category"]) if _prefill else 0
        )

        city = st.text_input(
            "City",
            value=_prefill["city"] if _prefill else "",
            placeholder="e.g. Vijayawada"
        )

        contact = st.text_input(
            "Contact (phone or email, if known)",
            value=_prefill["contact"] if _prefill else "",
            placeholder="optional"
        )

        generate = st.form_submit_button("Generate Opportunity", use_container_width=True)

    run_fresh2 = generate or bool(_auto_no_website)

    if not run_fresh2 and _cache2:
        synthetic_info = _cache2["synthetic_info"]
        ai_pitch = _cache2["ai_pitch"]
        ai_followup = _cache2["ai_followup"]
        next_action = _cache2["next_action"]
        st.info("Showing your last result. Fill in the form above and click 'Generate Opportunity' to run a new one.")

    if run_fresh2 or _cache2:

        if run_fresh2:

            if not business.strip():
                st.warning("Please enter a business name.")
                st.stop()

            # Build a synthetic info dict so we can reuse the same AI pipeline
            # as Scenario 1 — a business with no website is, by definition,
            # the highest-opportunity lead type.
            synthetic_info = {
                "company_name": business.strip(),
                "business_type": category,
                "website_quality_score": 0,
                "lead_score": 95 if contact.strip() else 80,
                "recommended_service": "Website Development & Digital Launch Package",
                "emails": [contact.strip()] if "@" in contact else [],
                "phone_numbers": [contact.strip()] if contact.strip() and "@" not in contact else [],
                "contact_page": False,
                "social_media": [],
                "recommendations": [
                    f"Build a professional website for {business.strip()}.",
                    "Set up a Google Business Profile for local search visibility.",
                    "Establish a presence on at least one major social platform.",
                    "Implement local SEO targeting the business's city.",
                ],
            }

            with st.spinner("Generating AI outreach package..."):
                ai_pitch = generate_pitch(synthetic_info)
                ai_followup = generate_followup(synthetic_info)
                next_action = suggest_next_action(synthetic_info)

            st.session_state.no_website_cache = {
                "synthetic_info": synthetic_info,
                "ai_pitch": ai_pitch,
                "ai_followup": ai_followup,
                "next_action": next_action,
                "form": {
                    "business": business.strip(),
                    "category": category,
                    "city": city,
                    "contact": contact,
                },
            }

        st.success("Opportunity Generated")

        st.divider()

        col1, col2 = st.columns(2)

        with col1:
            st.markdown(f"""
            <div class="info-card" style="text-align:center;">
            {icon('target', size=22)}
            <h4 style="margin:8px 0 4px 0;">Lead Score</h4>
            <h2 style="margin:0;color:var(--success);">{synthetic_info['lead_score']}</h2>
            <p style="color:var(--text-secondary);">No existing site = high opportunity</p>
            </div>
            """, unsafe_allow_html=True)

        with col2:
            st.markdown(f"""
            <div class="info-card" style="text-align:center;">
            {icon('briefcase', size=22)}
            <h4 style="margin:8px 0 4px 0;">Recommended Service</h4>
            <h3 style="margin:0;">{synthetic_info['recommended_service']}</h3>
            </div>
            """, unsafe_allow_html=True)

        st.divider()

        st.markdown(heading('briefcase', 'Suggested Services'), unsafe_allow_html=True)
        for rec in synthetic_info["recommendations"]:
            st.info(rec)

        st.markdown("**Suggested Next Action**")
        st.markdown(f"""
        <div class="info-card" style="border-color:var(--border-gold);">
        <p style="margin:0;">{priority_badge(next_action['priority'])}</p>
        <h4 style="margin:10px 0 4px 0;">{next_action['action']}</h4>
        <p style="color:var(--text-secondary);margin:0;">{next_action['detail']}</p>
        </div>
        """, unsafe_allow_html=True)

        st.divider()

        # --- Buy Analysis — rule-based lead priority call ---
        st.session_state.last_lead = synthetic_info
        buy_rec = get_buy_recommendation(synthetic_info)
        if run_fresh2:
            try:
                _saved_record2 = save_history(user["email"], synthetic_info, buy_rec["decision"])
                maybe_alert_admins_pursue_now(_saved_record2)
            except Exception:
                pass

        render_buy_analysis_card(buy_rec, scenario_icon="rocket")

        st.divider()

        st.markdown(f"<div class='info-card'>{heading('megaphone', 'Sales Pitch', size=22)}</div>", unsafe_allow_html=True)
        st.write("")
        st.markdown(ai_pitch)

        if st.session_state.lang != "en":
            with st.spinner(f"Translating to {LANGUAGES[st.session_state.lang]}..."):
                translated_ai_pitch = cached_translate(ai_pitch, st.session_state.lang)
            st.markdown(f"**{LANGUAGES[st.session_state.lang]} version — for sending to the vendor:**")
            st.markdown(translated_ai_pitch)

        st.divider()

        st.markdown(f"<div class='info-card'>{heading('mail', 'Follow-up / Outreach Email', size=22)}</div>", unsafe_allow_html=True)
        st.write("")
        st.code(ai_followup)

        if st.session_state.lang != "en":
            with st.spinner(f"Translating to {LANGUAGES[st.session_state.lang]}..."):
                translated_ai_followup = cached_translate(ai_followup, st.session_state.lang)
            st.markdown(f"**{LANGUAGES[st.session_state.lang]} version — for sending to the vendor:**")
            st.code(translated_ai_followup)

        report = f"""
## Business
{synthetic_info['company_name']}

## Category
{category}

## City
{city}

## Contact
{contact if contact.strip() else "Not provided"}

## Lead Score (Sales Opportunity)
{synthetic_info['lead_score']}/100

## Recommended Service
{synthetic_info['recommended_service']}

## Suggested Next Action
[{next_action['priority']}] {next_action['action']} — {next_action['detail']}

## Buy Analysis
Decision: {buy_rec['decision']}

Pros / advantages if we pursue this lead:
{chr(10).join('- ' + p for p in buy_rec['pros'])}

Points to consider:
{chr(10).join('- ' + c for c in buy_rec['cons'])}

## Sales Pitch
{ai_pitch}

## Follow-up / Outreach Email
{ai_followup}

Generated by LeoAxis Lead Intelligence
"""

        dl_col1, dl_col2 = st.columns(2)

        with dl_col1:
            st.download_button(
                "Download Report (Markdown)",
                report,
                file_name="LeoAxis_Opportunity_Report.md",
                use_container_width=True
            )

        with dl_col2:
            pdf_bytes = build_pdf_report(
                title="LeoAxis Opportunity Report",
                subtitle=f"{synthetic_info['company_name']} · {category} · {city or 'Location not provided'}",
                sections=[
                    ("Contact", contact if contact.strip() else "Not provided"),
                    ("Recommended Service", synthetic_info["recommended_service"]),
                    ("Suggested Next Action", f"[{next_action['priority']}] {next_action['action']} — {next_action['detail']}"),
                    ("Buy Analysis", f"Decision: {buy_rec['decision']}\n\nPros:\n" + "\n".join(buy_rec['pros']) + "\n\nConsider:\n" + "\n".join(buy_rec['cons'])),
                    ("Sales Pitch", ai_pitch),
                    ("Follow-up / Outreach Email", ai_followup),
                ],
            )
            st.download_button(
                "Download Report (PDF)",
                pdf_bytes,
                file_name="LeoAxis_Opportunity_Report.pdf",
                mime="application/pdf",
                use_container_width=True
            )

        _no_site_summary = (
            f"{synthetic_info['company_name']} currently has no website — a first-mover opportunity "
            f"in the {category.lower()} space{' in ' + city if city else ''}."
        )
        render_growth_toolkit(
            synthetic_info, buy_rec, pdf_bytes, key_prefix="n",
            contact_email=(contact.strip() if "@" in contact else ""),
            contact_phone=(contact.strip() if contact.strip() and "@" not in contact else ""),
            executive_summary=_no_site_summary,
        )


# ---------------------------------------------------------------------------
# NEARBY BUSINESS FINDER — find & compare real businesses of any type near
# a location (e.g. "schools near Vijayawada"), ranked high-to-low priority
# ---------------------------------------------------------------------------

elif page == "Nearby Business Finder":

    render_back_button()

    st.markdown(heading('map', 'Nearby Business Finder', size=42), unsafe_allow_html=True)
    rotating_subtitle([
        "Find real businesses near any location, listed as found.",
        "Works for any type — schools, restaurants, clinics, gyms, and more.",
        "A simple directory — no scoring, no ranking, just the list.",
    ])

    find_col1, find_col2 = st.columns(2)
    with find_col1:
        business_type_query = st.text_input("Business Type", placeholder="e.g. school, restaurant, gym, dental clinic")
    with find_col2:
        location_query = st.text_input("Location", placeholder="e.g. Vijayawada, Andhra Pradesh")

    if st.button("Find", use_container_width=True):

        if not business_type_query.strip() or not location_query.strip():
            st.warning("Please enter both a business type and a location.")
            st.stop()

        with st.spinner(f"Searching for {business_type_query} near {location_query}..."):
            search_result = find_nearby_businesses(business_type_query, location_query)

        if not search_result.get("success"):
            st.error(f"Search failed: {search_result.get('error')}")
            st.stop()

        results = search_result.get("results", [])

        if not results:
            st.info(
                f"No results found for '{business_type_query}' near '{location_query}' — "
                f"we checked out to a 30km radius. This usually means either the free map "
                f"data (OpenStreetMap) doesn't have this specific place tagged yet, which "
                f"happens more often in smaller towns, or the location name needs to be "
                f"more specific."
            )
            st.markdown("**Try one of these:**")
            st.markdown(
                "- Search the institution's **exact name** instead of a category "
                "(e.g. \"SRM University AP\" instead of \"college\")\n"
                "- Use a **nearby bigger town/city** as the location instead of the village name\n"
                "- If you already know the website, use **Business Has Website** directly instead"
            )
            st.stop()

        st.session_state.nearby_results = results
        st.session_state.nearby_query = (business_type_query, location_query)

    cached_results = st.session_state.get("nearby_results")

    if cached_results:

        q_type, q_location = st.session_state.get("nearby_query", ("", ""))
        st.success(f"Found {len(cached_results)} results for '{q_type}' near '{q_location}'.")
        st.caption("Tick the ones worth pursuing, then run Lead Analysis to score them, get a Buy Analysis call, and save them as a batch you can act on later.")

        sel_col1, sel_col2, _ = st.columns([1, 1, 4])
        with sel_col1:
            if st.button("Select All", key="nearby_select_all", use_container_width=True):
                for i in range(len(cached_results)):
                    st.session_state[f"nearby_pick_{i}"] = True
        with sel_col2:
            if st.button("Select None", key="nearby_select_none", use_container_width=True):
                for i in range(len(cached_results)):
                    st.session_state[f"nearby_pick_{i}"] = False

        for i, r in enumerate(cached_results):
            website = r.get("website", "")
            phone = r.get("phone", "")
            maps_url = r.get("maps_url", "")

            pick_col, card_col = st.columns([0.06, 0.94])
            with pick_col:
                st.checkbox("Select", key=f"nearby_pick_{i}", label_visibility="collapsed")

            website_line = f'<a href="{website}" target="_blank" style="color:var(--accent-gold-bright);">{website}</a>' if website else '<span style="color:var(--text-muted);">No website listed</span>'
            phone_line = f" &nbsp;·&nbsp; {phone}" if phone else ""
            maps_line = f' &nbsp;·&nbsp; <a href="{maps_url}" target="_blank" style="color:var(--text-secondary);">View on Google Maps</a>' if maps_url else ""

            with card_col:
                st.markdown(f"""
                <div class="info-card" style="margin-bottom:12px;">
                <h4 style="margin:0 0 6px 0;">{r.get('name', 'Unknown')}</h4>
                <p style="color:var(--text-secondary);margin:0 0 6px 0;">{r.get('address', 'Address not on file')}{phone_line}{maps_line}</p>
                <p style="margin:0;">{website_line}</p>
                </div>
                """, unsafe_allow_html=True)

        selected_indices = [i for i in range(len(cached_results)) if st.session_state.get(f"nearby_pick_{i}")]

        run_batch = st.button(
            f"Run Lead Analysis on Selected ({len(selected_indices)})",
            use_container_width=True,
            disabled=not selected_indices,
        )

        if run_batch:

            with st.spinner(f"Analyzing {len(selected_indices)} selected businesses..."):

                infos = []

                for i in selected_indices:
                    r = cached_results[i]
                    website = (r.get("website") or "").strip()

                    if website:
                        result = analyze_website(website)
                        if result.get("success"):
                            info = result
                            info["company_name"] = r.get("name") or info.get("company_name")
                            info["has_website"] = True
                        else:
                            # Scrape failed (site down, blocked, etc.) — still a
                            # real lead, treat it like a no-website opportunity
                            # rather than dropping it from the batch silently.
                            info = _build_synthetic_lead(r, q_type)
                            info["notes"] = f"Website listed but couldn't be scanned: {result.get('error', 'unknown error')}"
                    else:
                        info = _build_synthetic_lead(r, q_type)

                    info["address"] = r.get("address", "")
                    info["maps_url"] = r.get("maps_url", "")
                    info["website_url"] = website
                    if r.get("phone") and not info.get("phone_numbers"):
                        info["phone_numbers"] = [r["phone"]]

                    infos.append(info)

                ranked = rank_leads(infos)
                batch_id = f"{int(time.time())}-{len(ranked)}"

                try:
                    save_lead_batch(user["email"], batch_id, q_type, q_location, ranked)
                except Exception:
                    pass

                st.session_state.lead_batch = {
                    "batch_id": batch_id, "query_type": q_type,
                    "query_location": q_location, "ranked": ranked,
                }

        batch = st.session_state.get("lead_batch")

        if batch and batch.get("ranked"):

            st.divider()
            st.markdown(heading('target', f"Lead Analysis — {batch['query_type']} near {batch['query_location']}", size=28), unsafe_allow_html=True)
            st.caption(f"{len(batch['ranked'])} leads ranked high-to-low priority · saved to your lead history")

            batch_sections = []

            for r in batch["ranked"]:
                info, buy_rec, rank = r["info"], r["buy_rec"], r["rank"]

                st.markdown(f"#### #{rank} — {info.get('company_name', 'Unknown')}")
                meta_bits = [b for b in [info.get("address"), info.get("website_url") or "No website"] if b]
                st.caption(" · ".join(meta_bits))
                if info.get("maps_url"):
                    st.markdown(f"[View on Google Maps]({info['maps_url']})")
                if info.get("notes"):
                    st.warning(info["notes"])

                render_buy_analysis_card(buy_rec, scenario_icon=("globe" if info.get("has_website") else "rocket"), compact=True)

                lead_section_text = (
                    f"Address: {info.get('address', 'N/A')}\n"
                    f"Website: {info.get('website_url') or 'None'}\n"
                    f"Lead Score: {buy_rec['lead_score']}/100\n"
                    f"Decision: {buy_rec['decision']}\n"
                    "Pros:\n" + "\n".join("- " + p for p in buy_rec["pros"]) + "\n"
                    "Consider:\n" + "\n".join("- " + c for c in buy_rec["cons"])
                )

                batch_sections.append((f"#{rank} {info.get('company_name', 'Unknown')}", lead_section_text))

                with st.expander(f"Growth Toolkit — {info.get('company_name', 'Unknown')}"):
                    lead_pdf = build_pdf_report(
                        title="LeoAxis Lead Report",
                        subtitle=info.get("company_name", "Unknown"),
                        sections=[("Overview", lead_section_text)],
                    )
                    render_growth_toolkit(
                        info, buy_rec, lead_pdf, key_prefix=f"batch_{batch['batch_id']}_{rank}",
                        contact_email=(info.get("emails") or [""])[0],
                        contact_phone=(info.get("phone_numbers") or [""])[0],
                        executive_summary=info.get("executive_summary", "") or lead_section_text,
                    )

                st.write("")

            dl_col1, dl_col2, dl_col3 = st.columns(3)
            with dl_col1:
                batch_pdf = build_pdf_report(
                    title="LeoAxis Lead Batch Report",
                    subtitle=f"{batch['query_type']} near {batch['query_location']} · {len(batch['ranked'])} leads",
                    sections=batch_sections,
                )
                st.download_button(
                    "Download Batch Report (PDF)", batch_pdf,
                    file_name="LeoAxis_Lead_Batch.pdf", mime="application/pdf",
                    use_container_width=True,
                )
            with dl_col2:
                st.caption("Email / WhatsApp delivery to each lead is coming in the next phase.")
            with dl_col3:
                if st.button("Clear Batch", key="clear_lead_batch", use_container_width=True):
                    st.session_state.pop("lead_batch", None)
                    st.rerun()

        if st.button("Clear Results", key="clear_nearby_results"):
            st.session_state.pop("nearby_results", None)
            st.session_state.pop("nearby_query", None)
            st.session_state.pop("lead_batch", None)
            for i in range(len(cached_results)):
                st.session_state.pop(f"nearby_pick_{i}", None)
            st.rerun()


# ---------------------------------------------------------------------------
# AI ASSISTANT — full-page chat, same nav tier as every other main page
# ---------------------------------------------------------------------------

elif page == "AI Assistant":

    render_back_button()

    st.markdown(heading('sparkles', 'AI Assistant', size=42), unsafe_allow_html=True)
    rotating_subtitle([
        "Ask anything about Lead Score, Buy Analysis, or how to use this platform.",
        "Grounded in what this app actually does — no made-up features.",
        "Every question gets its own answer, not a one-size-fits-all reply.",
    ])

    if "chat_history" not in st.session_state:
        st.session_state.chat_history = []

    chat_container = st.container(height=440, border=True)

    with chat_container:
        if not st.session_state.chat_history:
            st.markdown(f"""
            <div style="text-align:center;padding:40px 20px;color:var(--text-muted);">
            {icon_badge('sparkles', size=28)}
            <p style="margin-top:14px;font-size:15px;">
            Ask me about Lead Score, Buy Analysis, Website Grades, or any page in this app.
            </p>
            </div>
            """, unsafe_allow_html=True)
        for role, msg in st.session_state.chat_history:
            with st.chat_message(role):
                st.markdown(msg)

    chat_input = st.chat_input("Ask about Lead Score, Buy Analysis, contact info...")

    if chat_input:
        st.session_state.chat_history.append(("user", chat_input))

        with st.spinner("Thinking..."):
            answer = ask_assistant(chat_input, context={"Current page": page})

        st.session_state.chat_history.append(("assistant", answer))
        st.rerun()

    st.write("")
    quick_col1, quick_col2, quick_col3, quick_col4 = st.columns(4)
    quick_questions = [
        "What does Lead Score mean?",
        "How does Buy Analysis work?",
        "How do I find nearby businesses?",
        "How do I contact LeoAxis?",
    ]
    for col, q in zip([quick_col1, quick_col2, quick_col3, quick_col4], quick_questions):
        with col:
            if st.button(q, key=f"quick_q_{q}", use_container_width=True):
                st.session_state.chat_history.append(("user", q))
                with st.spinner("Thinking..."):
                    answer = ask_assistant(q, context={"Current page": page})
                st.session_state.chat_history.append(("assistant", answer))
                st.rerun()

    if st.session_state.chat_history and st.button("Clear Chat", key="clear_chat_history_page"):
        st.session_state.chat_history = []
        st.rerun()


# ---------------------------------------------------------------------------
# DASHBOARD — dedicated page with tabs for Buy Analysis, Help and Enquiries
# (plus Profile and Analytics as extra professional touches)
# ---------------------------------------------------------------------------

elif page == "Dashboard":

    render_back_button()

    st.markdown(heading('chart', 'Dashboard', size=42), unsafe_allow_html=True)
    rotating_subtitle([
        "Your account, lead analytics, buy analysis, and support — in one place.",
        "See every lead's priority call and the reasons behind it.",
        "Track history, export reports, and get help — without leaving the page.",
    ])

    # Quick-nav buttons to other sections
    st.markdown("""
    <div style="display:flex;gap:10px;flex-wrap:wrap;margin-bottom:8px;">
      <span style="font-size:12px;color:var(--text-muted);align-self:center;
                   text-transform:uppercase;letter-spacing:0.08em;margin-right:4px;">Jump to:</span>
    </div>
    """, unsafe_allow_html=True)

    back_col1, back_col2, back_col3 = st.columns(3)
    with back_col1:
        if st.button("Smart Analysis", use_container_width=True, key="dash_back_smart"):
            go_to_page("Smart Analysis")
    with back_col2:
        if st.button("Website Analysis", use_container_width=True, key="dash_back_website"):
            go_to_page("Business Has Website")
    with back_col3:
        if st.button("No-Website Opportunity", use_container_width=True, key="dash_back_no_website"):
            go_to_page("Business Has No Website")

    st.write("")

    tab_profile, tab_buy, tab_analytics, tab_help, tab_enquiries = st.tabs(
        ["Profile", "Buy Analysis", "Analytics", "Help", "Enquiries"]
    )

    # ---------------- Profile ----------------
    with tab_profile:
        st.markdown(f"""
        <div class="info-card" style="border-color:var(--accent-gold);">
        {heading('user', 'My Profile', size=22)}
        <p style="margin:10px 0 0 0;"><b>Name:</b> {user.get('full_name')}</p>
        <p><b>Email:</b> {user.get('email', '—')}</p>
        <p><b>Age:</b> {user.get('age', '—')}</p>
        <p style="margin-bottom:0;"><b>Member since:</b> {user.get('created_at', '—')}</p>
        </div>
        """, unsafe_allow_html=True)

    # ---------------- Buy Analysis ----------------
    with tab_buy:
        last_lead = st.session_state.get("last_lead")

        if last_lead:
            rec = get_buy_recommendation(last_lead)
            st.caption(f"Latest lead: **{rec['company_name']}**")
            render_buy_analysis_card(rec, scenario_icon="globe")
        else:
            st.markdown(f"""
            <div class="info-card">
            {heading('target', 'Buy Analysis', size=22)}
            <p style="color:var(--text-secondary);margin-top:10px;">
            Run a Smart Analysis, a website analysis, or generate a no-website opportunity first —
            this tab will then show a priority call for the lead: <b>Pursue Now</b>, <b>Nurture</b>,
            or <b>Long-Term Watch</b>, along with the reasons behind it and the detected scenario
            (existing website vs. no website).</p>
            </div>
            """, unsafe_allow_html=True)

    # ---------------- Analytics ----------------
    with tab_analytics:
        history = load_history(user.get("email", ""))

        if history:
            import pandas as pd

            df = pd.DataFrame(history)

            m1, m2, m3 = st.columns(3)
            m1.metric("Leads Analyzed", len(df))
            m2.metric("Avg. Lead Score", round(df["lead_score"].mean(), 1))
            m3.metric("Pursue Now", int(df["decision"].isin(["PURSUE NOW", "BUY"]).sum()))

            st.write("")
            st.markdown(heading('chart', 'Lead Score by Company', size=20), unsafe_allow_html=True)
            chart_df = df[["company_name", "lead_score"]].set_index("company_name")
            st.bar_chart(chart_df)

            st.write("")
            st.markdown(heading('clipboard', 'Analysis History', size=20), unsafe_allow_html=True)
            st.dataframe(
                df[["analyzed_at", "company_name", "business_type", "lead_score", "decision"]]
                .rename(columns={
                    "analyzed_at": "Date",
                    "company_name": "Company",
                    "business_type": "Type",
                    "lead_score": "Lead Score",
                    "decision": "Decision",
                })
                .iloc[::-1],
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("No analyses yet. Run a Website Analysis or generate a No-Website Opportunity to see charts and history here.")

    # ---------------- Help ----------------
    with tab_help:
        st.markdown(f"""
        <div class="info-card">
        {heading('mail', 'Help', size=22)}
        <p style="color:var(--text-secondary);margin-top:8px;margin-bottom:0;">
        Reach LeoAxis Technologies directly.<br/>
        {icon('phone', size=14)} +91 96180 76715 &nbsp;·&nbsp;
        {icon('mail', size=14)} info@leoaxis.com &nbsp;·&nbsp;
        {icon('globe', size=14)} www.leoaxis.com
        </p>
        </div>
        """, unsafe_allow_html=True)

        st.write("")
        with st.expander("Frequently Asked Questions", expanded=True):
            st.markdown("""
**What does the Lead Score mean?**
It estimates how strong a sales opportunity a business is, from 0–100, based on
website quality, contactability, and business signals.

**What's the difference between the two scenarios?**
"Business Has Website" analyzes an existing site. "Business Has No Website" builds
an outreach package for businesses with no online presence — always treated as a
high-opportunity lead. Smart Analysis detects which one applies automatically.

**How is Buy Analysis calculated?**
It's rule-based, not AI generated. Every lead gets a priority call — Pursue Now,
Nurture, or Long-Term Watch — based on its lead score, along with the specific
reasons behind the call.

**Is my sign-in data safe?**
Passwords are stored as salted hashes, never in plain text, and your session is a
signed token — not your password — kept in the page URL.
""")

    # ---------------- Enquiries ----------------
    with tab_enquiries:
        st.markdown(f"<div class='info-card'>{heading('message', 'Send an Enquiry', size=22)}</div>", unsafe_allow_html=True)
        st.write("")

        with st.form("enquiry_form", clear_on_submit=True):

            enquiry_type = st.selectbox(
                "Enquiry Type",
                ["General Question", "Technical Issue", "Feature Request", "Something Else"]
            )
            message = st.text_area("Message", placeholder="How can we help?")

            send = st.form_submit_button("Send Enquiry", use_container_width=True)

            if send:
                if not message.strip():
                    st.warning("Please write a message before sending.")
                else:
                    try:
                        save_enquiry({
                            "name": user.get("full_name"),
                            "email": user.get("email"),
                            "type": enquiry_type,
                            "message": message.strip(),
                            "submitted_at": datetime.now().strftime("%d %b %Y %I:%M %p"),
                        })
                    except Exception:
                        pass
                    st.success("Your enquiry has been sent. Our team will get back to you shortly.")


# ---------------------------------------------------------------------------
# ABOUT LEOAXIS — company landing/portfolio page, styled distinctly from the
# internal analyzer pages so it reads as a company's product front door,
# not a tool screen. This is what the Shareable Link / outreach messages
# point back to.
#
# NOTE FOR THE TEAM: the real leoaxis.com is JS-rendered and couldn't be
# scraped automatically. The copy below is placeholder structure — swap in
# team bios and portfolio items below as needed.
# ---------------------------------------------------------------------------

elif page == "About LeoAxis":

    render_back_button()

    st.markdown("""
    <style>
    .la-landing { background: linear-gradient(180deg, rgba(75,46,131,0.06), transparent 40%); border-radius:16px; padding: 8px 4px 4px 4px; }
    .la-hero { text-align:center; padding: 40px 20px 30px 20px; }
    .la-hero h1 { font-family:'Cormorant Garamond', Georgia, serif; font-size:46px; margin:0 0 10px 0;
                  background:linear-gradient(90deg,#C9A227,#7C5CBF); -webkit-background-clip:text; -webkit-text-fill-color:transparent; }
    .la-hero p { color:var(--text-secondary); font-size:17px; max-width:620px; margin:0 auto; }
    .la-team-card, .la-work-card { background:var(--bg-panel); border:1px solid var(--border-soft); border-radius:12px;
                                    padding:18px; text-align:center; height:100%; }
    .la-avatar { width:64px; height:64px; border-radius:50%; margin:0 auto 10px auto;
                 background:linear-gradient(135deg,#C9A227,#7C5CBF); display:flex; align-items:center;
                 justify-content:center; color:#fff; font-weight:700; font-size:22px; }
    </style>
    <div class="la-landing">
    <div class="la-hero">
    """, unsafe_allow_html=True)

    if get_logo_data_uri():
        st.markdown(f"<div style='margin-bottom:10px;'>{brand_mark(size=120, radius=28)}</div>", unsafe_allow_html=True)

    st.markdown("""
    <div style="text-align:center;margin-bottom:6px;">
    <span class="badge" style="margin:0 4px;">Hyderabad, India</span>
    <span class="badge" style="margin:0 4px;">MSME Registered</span>
    </div>
    """, unsafe_allow_html=True)

    st.markdown("""
    <h1>LeoAxis Technologies</h1>
    <p>An MSME-registered technology company based in Hyderabad, offering website &amp; app
    development, digital marketing, AI solutions, and IT training &amp; support — helping
    businesses that don't yet have a strong online presence get one, and helping businesses
    that do get more from it. This Lead Intelligence platform is one of our own AI-built
    internal tools.</p>
    </div></div>
    """, unsafe_allow_html=True)

    st.divider()

    st.markdown(heading('briefcase', 'What We Do', size=28), unsafe_allow_html=True)
    what_cols = st.columns(4)
    what_items = [
        ("globe", "Web & App Development", "Professional, fast, mobile-ready websites and applications built for real business outcomes, not just looks."),
        ("share", "Digital Marketing", "SEO, social presence, and campaigns that turn traffic into real leads — not just visits."),
        ("brain", "AI Solutions", "Practical AI tooling — like this lead intelligence platform — built around a business's actual workflow."),
        ("shield", "IT Training & Support", "Hands-on training and reliable ongoing IT support for teams adopting new tools."),
    ]
    for col, (ic, title, body) in zip(what_cols, what_items):
        with col:
            st.markdown(f"""
            <div class="la-work-card">{icon(ic, size=26)}<h4 style="margin:10px 0 6px 0;">{title}</h4>
            <p style="color:var(--text-secondary);font-size:14px;margin:0;">{body}</p></div>
            """, unsafe_allow_html=True)

    st.divider()

    st.markdown(heading('star', 'Past Work', size=28), unsafe_allow_html=True)
    st.caption("A sample of live client projects, from leoaxis.com/portfolio.")

    portfolio_items = [
        ("AAdesigner Studio", "Creative design studio", "Design", "https://aadesignerstudio.com/"),
        ("iFocus Infotech", "IT solutions & consulting", "IT Services", "https://www.ifocusinfosolutions.com/"),
        ("MyCorp Solutions", "Corporate business solutions", "IT Services", "https://www.mycorpsolutions.info/"),
        ("RK Software Solutions", "Software development company", "IT Services", "https://rksoftwaresolutions.in/"),
        ("CA Ghantasala & Co", "Chartered accountancy firm", "Finance", "https://www.caghantasalaandco.com/"),
        ("Pradam Overseas", "Overseas education consultancy", "Education", "https://www.pradamoverseas.in/"),
        ("Ikyata Foundation", "Non-profit social impact", "NGO", "https://ikyatafoundation.org/"),
        ("Saravana Pooja Store", "Online pooja items store", "E-Commerce", "https://saravanapoojastore-production.up.railway.app/"),
        ("5 Star Digitals", "Flex printing & design", "Design", "https://5stardigitals.vercel.app/"),
        ("Roo & Co.", "Fashion clothing brand", "Fashion", "https://rooco.vercel.app/"),
        ("Arunachalam Caterers", "Catering & event food", "Food & Hospitality", None),
        ("The Apex Dental", "Premium dental clinic", "Healthcare", "https://theapexdental.vercel.app/"),
        ("NRI Matrimony", "NRI matrimony platform", "Matrimony", "https://nrimatrimony-production.up.railway.app/"),
        ("Toros Steakhouse", "Restaurant (Australia)", "Food & Hospitality", "https://toros-toros-website.vercel.app/"),
        ("Band Geetham", "Music band & events", "Entertainment", "https://bandgeetam-band-geetham-eta.vercel.app/"),
        ("Zyca Cafe", "Cafe & kitchen", "Food & Hospitality", "https://zyca.vercel.app/"),
        ("Little Stars Playschool", "Playschool & admissions", "Education", "https://playschool-omega.vercel.app/"),
        ("Bright Minds School", "School (Nursery-10th)", "Education", "https://bright-minds-hub-six.vercel.app/"),
        ("Sattva Kidz", "Premium preschool", "Education", "https://satva-eight.vercel.app/"),
        ("Vasista Model School", "Model school", "Education", "https://www.vashistamhs.org/"),
        ("Lawstro Philosophy", "Law and philosophy learning platform", "Education", "https://lawstrophilosophy.vercel.app/"),
        ("Mahesh Family Style", "Family salon & beauty services", "Beauty & Wellness", "https://mahesh-family-style.vercel.app/"),
    ]

    work_cols = st.columns(3)
    for i, (title, body, category, url) in enumerate(portfolio_items):
        visit_html = (
            f'<a href="{url}" target="_blank" style="color:var(--accent-gold-bright);'
            f'font-size:13px;text-decoration:none;float:right;">Visit ↗</a>'
            if url else ""
        )
        with work_cols[i % 3]:
            st.markdown(f"""
            <div class="la-work-card" style="margin-bottom:16px;text-align:left;">
            <span class="badge" style="margin-bottom:8px;">{category}</span>{visit_html}
            <h4 style="margin:8px 0 6px 0;clear:both;">{title}</h4>
            <p style="color:var(--text-secondary);font-size:14px;margin:0;">{body}</p></div>
            """, unsafe_allow_html=True)

    st.divider()

    st.markdown(heading('rocket', 'Demo Projects', size=28), unsafe_allow_html=True)
    st.caption("Sample templates — open any to view the live demo.")

    demo_items = [
        ("Real Estate", "Real Estate", "https://leoaxis01.github.io/RealEstate_Demo/"),
        ("Gym & Fitness", "Health & Fitness", "https://leoaxis01.github.io/gym_website_demo/"),
        ("Saree Collection", "Fashion", "https://leoaxis01.github.io/saree_website_Demo/"),
        ("Cloud Kitchen", "Food & Beverage", "https://leoaxis01.github.io/Kitchen_website_Demo/"),
        ("Retail Store", "E-Commerce", "https://leoaxis01.github.io/Retail_website_Demo/"),
        ("Sports Academy", "Sports", "https://leoaxis01.github.io/Sports_Academy_demo/"),
    ]

    demo_cols = st.columns(3)
    for i, (title, category, url) in enumerate(demo_items):
        with demo_cols[i % 3]:
            st.markdown(f"""
            <div class="la-work-card" style="margin-bottom:16px;text-align:left;">
            <span class="badge" style="margin-bottom:8px;">{category}</span>
            <a href="{url}" target="_blank" style="color:var(--accent-gold-bright);font-size:13px;
            text-decoration:none;float:right;">Visit ↗</a>
            <h4 style="margin:8px 0 0 0;clear:both;">{title}</h4>
            </div>
            """, unsafe_allow_html=True)

    st.divider()

    st.markdown(f"""
    <div class="header-banner" style="text-align:center;">
    <h2 style="margin:0 0 6px 0;">Want a Website Like These?</h2>
    <p class="sub-title" style="margin-bottom:20px;">Get a free consultation today.</p>
    <a href="tel:{LEOAXIS_PHONE_WA}" target="_blank" style="text-decoration:none;margin:0 8px;">
      <span class="badge" style="cursor:pointer;padding:10px 20px;font-size:15px;">
        {icon('phone', size=15)} Call {LEOAXIS_PHONE_DISPLAY}
      </span>
    </a>
    <a href="https://wa.me/{LEOAXIS_PHONE_WA}" target="_blank" style="text-decoration:none;margin:0 8px;">
      <span class="badge badge-teal" style="cursor:pointer;padding:10px 20px;font-size:15px;">
        {icon('phone', size=15)} WhatsApp {LEOAXIS_PHONE_DISPLAY}
      </span>
    </a>
    </div>
    """, unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# ADMIN DASHBOARD — visible only to accounts listed in ADMIN_EMAILS (.env).
# Shows site-wide usage: visits, signups, enquiries, and lead analytics
# across ALL users — not just the signed-in admin's own activity.
# ---------------------------------------------------------------------------

elif page == "Admin Dashboard" and is_admin:

    render_back_button()

    st.markdown(heading('shield', 'Admin Dashboard', size=42), unsafe_allow_html=True)
    rotating_subtitle([
        "Site-wide usage, visible only to admin accounts.",
        "Every signup, visit, and analysis, aggregated in one place.",
        "Not visible to regular users — this is your view alone.",
    ])

    summary = get_admin_summary()

    m1, m2, m3, m4, m5 = st.columns(5)
    m1.metric("Total Page Views", summary["total_views"])
    m2.metric("Unique Visitors", summary["unique_visitors"])
    m3.metric("Signups", summary["total_signups"])
    m4.metric("Analyses Run", summary["total_analyses"])
    m5.metric("Avg. Lead Score", summary["avg_lead_score"])

    st.write("")

    admin_tab_funnel, admin_tab_traffic, admin_tab_leads, admin_tab_pipeline, admin_tab_activity, admin_tab_manage = st.tabs(
        ["Funnel & Leaderboard", "Traffic", "Lead Analytics", "Follow-Ups & Pipeline", "Recent Activity", "Manage Admins"]
    )

    with admin_tab_funnel:

        st.markdown(heading('target', 'Conversion Funnel', size=20), unsafe_allow_html=True)
        st.caption("How many signed-up users go on to actually run an analysis and find a hot lead.")

        funnel = summary["funnel"]
        fcol1, fcol2, fcol3 = st.columns(3)
        fcol1.metric("Signed Up", funnel["Signed Up"])
        fcol2.metric("Ran an Analysis", funnel["Ran an Analysis"], f"{summary['activation_rate']}% activation")
        fcol3.metric("Found a Hot Lead", funnel["Found a Hot Lead"])

        import pandas as pd
        funnel_df = pd.DataFrame(list(funnel.items()), columns=["Stage", "Users"]).set_index("Stage")
        st.bar_chart(funnel_df)

        st.write("")
        acol1, acol2 = st.columns(2)
        acol1.metric("Avg. Website Quality Analyzed", f"{summary['avg_website_quality']}/100")
        acol2.metric("High-Priority Leads Found", summary["pursue_now_count"])

        st.write("")
        st.markdown(heading('star', 'Top Leads Leaderboard', size=20), unsafe_allow_html=True)
        st.caption("The hottest opportunities found across all users, ranked by lead score.")

        if summary["top_leads"]:
            st.dataframe(
                [{"Company": l.get("company_name"), "Type": l.get("business_type"),
                  "Lead Score": l.get("lead_score"), "Priority": l.get("decision"),
                  "Analyzed": l.get("analyzed_at")} for l in summary["top_leads"]],
                use_container_width=True, hide_index=True,
            )
        else:
            st.info("No analyses logged yet.")

    with admin_tab_traffic:

        import pandas as pd

        st.markdown(heading('chart', 'Views by Page', size=20), unsafe_allow_html=True)
        if summary["views_by_page"]:
            views_df = pd.DataFrame(
                list(summary["views_by_page"].items()), columns=["Page", "Views"]
            ).set_index("Page")
            st.bar_chart(views_df)
        else:
            st.info("No page views logged yet.")

        st.write("")
        st.markdown(heading('chart', 'Views Over Time', size=20), unsafe_allow_html=True)
        if summary["views_by_day"]:
            time_df = pd.DataFrame(
                list(summary["views_by_day"].items()), columns=["Date", "Views"]
            ).set_index("Date")
            st.line_chart(time_df)
        else:
            st.info("No view history yet.")

    with admin_tab_leads:

        import pandas as pd

        col_l, col_r = st.columns(2)

        with col_l:
            st.markdown(heading('target', 'Priority Breakdown', size=20), unsafe_allow_html=True)
            if summary["decisions_breakdown"]:
                dec_df = pd.DataFrame(
                    list(summary["decisions_breakdown"].items()), columns=["Priority", "Count"]
                ).set_index("Priority")
                st.bar_chart(dec_df)
            else:
                st.info("No analyses logged yet.")

        with col_r:
            st.markdown(heading('building', 'Business Types Analyzed', size=20), unsafe_allow_html=True)
            if summary["business_type_breakdown"]:
                type_df = pd.DataFrame(
                    list(summary["business_type_breakdown"].items()), columns=["Type", "Count"]
                ).set_index("Type")
                st.bar_chart(type_df)
            else:
                st.info("No analyses logged yet.")

        st.write("")
        st.markdown(heading('mail', 'Enquiry Types', size=20), unsafe_allow_html=True)
        st.caption("What people are actually asking about — useful for spotting recurring pain points.")
        if summary["enquiry_type_breakdown"]:
            enq_df = pd.DataFrame(
                list(summary["enquiry_type_breakdown"].items()), columns=["Type", "Count"]
            ).set_index("Type")
            st.bar_chart(enq_df)
        else:
            st.info("No enquiries logged yet.")

    with admin_tab_pipeline:

        st.markdown(heading('target', 'Follow-Up Queue', size=20), unsafe_allow_html=True)
        st.caption("Leads that are due (or overdue) for the next action, based on the Buy Analysis decision — most overdue first.")

        due_leads = followups_due()
        if due_leads:
            for lead in due_leads:
                days_overdue = (datetime.now().date() - datetime.strptime(lead["due_date"], "%Y-%m-%d").date()).days
                overdue_label = f"{days_overdue} day(s) overdue" if days_overdue > 0 else "Due today"
                lc1, lc2, lc3 = st.columns([3, 2, 2])
                with lc1:
                    st.markdown(f"**{lead.get('company_name', 'Unknown')}** · {lead.get('business_type', '')}")
                    st.caption(f"{lead.get('decision', '')} · Score {lead.get('lead_score', 0)}/100 · {overdue_label}")
                with lc2:
                    st.caption(f"Analyzed by {lead.get('email', '')}")
                    st.caption(f"On {lead.get('analyzed_at', '')}")
                with lc3:
                    if lead.get("id"):
                        new_status = st.selectbox(
                            "Status", STATUS_OPTIONS,
                            index=STATUS_OPTIONS.index(lead.get("status", "New")) if lead.get("status", "New") in STATUS_OPTIONS else 0,
                            key=f"status_{lead['id']}", label_visibility="collapsed",
                        )
                        if new_status != lead.get("status", "New"):
                            if update_status(lead["id"], new_status):
                                st.rerun()
                    else:
                        st.caption("Older lead — no status tracking available.")
                st.divider()
        else:
            st.info("Nothing due right now — all open leads are on track.")

        st.write("")
        st.markdown(heading('download', 'Export All Leads', size=20), unsafe_allow_html=True)
        st.caption("Every analyzed lead across all users, as a CSV — ready for Excel or your own CRM.")
        all_leads = load_all_leads()
        if all_leads:
            st.download_button(
                "Download Leads (CSV)",
                export_csv(all_leads),
                file_name="leoaxis_all_leads.csv",
                mime="text/csv",
                use_container_width=True,
            )
            st.caption(f"{len(all_leads)} leads total.")
        else:
            st.info("No leads to export yet.")

    with admin_tab_activity:

        st.markdown(heading('clipboard', 'Recent Signups', size=18), unsafe_allow_html=True)
        if summary["recent_signups"]:
            st.dataframe(
                [{"Name": s.get("full_name"), "Email": s.get("email"), "When": s.get("signed_in_at", s.get("created_at"))} for s in summary["recent_signups"]],
                use_container_width=True, hide_index=True,
            )
        else:
            st.caption("No signups yet.")

        st.write("")
        st.markdown(heading('mail', 'Recent Enquiries', size=18), unsafe_allow_html=True)
        if summary["recent_enquiries"]:
            st.dataframe(
                [{"Name": e.get("name"), "Type": e.get("type"), "Message": e.get("message"), "When": e.get("submitted_at")} for e in summary["recent_enquiries"]],
                use_container_width=True, hide_index=True,
            )
        else:
            st.caption("No enquiries yet.")

        st.write("")
        st.markdown(heading('share', 'Shared Report Engagement', size=18), unsafe_allow_html=True)
        st.caption("Whether prospects actually opened the report links sent to them — a real engagement signal, not just website quality.")
        eng1, eng2 = st.columns(2)
        eng1.metric("Report Links Opened", summary["reports_opened"])
        eng2.metric("Total Opens (incl. repeat views)", summary["total_report_opens"])
        if summary["recent_report_views"]:
            st.dataframe(
                [{"Company": rv.get("company_name") or "—", "Report ID": rv.get("report_id"), "Opened": rv.get("viewed_at")} for rv in summary["recent_report_views"]],
                use_container_width=True, hide_index=True,
            )
        else:
            st.caption("No shared report links opened yet.")

        st.write("")
        st.markdown(heading('chart', 'Recent Analyses (All Users)', size=18), unsafe_allow_html=True)
        if summary["recent_analyses"]:
            st.dataframe(
                [{"Company": a.get("company_name"), "Type": a.get("business_type"), "Lead Score": a.get("lead_score"), "Decision": a.get("decision"), "When": a.get("analyzed_at")} for a in summary["recent_analyses"]],
                use_container_width=True, hide_index=True,
            )
        else:
            st.caption("No analyses yet.")

    with admin_tab_manage:

        st.markdown(heading('shield', 'Add a New Admin', size=20), unsafe_allow_html=True)
        st.caption(
            "Grant Admin Dashboard access to another account. They don't need to have signed "
            "up yet — access applies the moment that email signs in."
        )

        with st.form("add_admin_form", clear_on_submit=True):
            new_admin_email = st.text_input("Email address", placeholder="teammate@example.com")
            submitted_admin = st.form_submit_button("Add Admin", use_container_width=True)

            if submitted_admin:
                if not new_admin_email.strip():
                    st.warning("Please enter an email address.")
                else:
                    success, message = add_admin(new_admin_email, user.get("email", "unknown"))
                    if success:
                        st.success(message)
                        st.rerun()
                    else:
                        st.warning(message)

        st.write("")
        st.markdown(heading('user', 'Configured Admins', size=18), unsafe_allow_html=True)
        st.caption("Set via server configuration (ADMIN_EMAILS) — can only be changed by editing the deployment config directly, not from here.")
        if ADMIN_EMAILS:
            for email in sorted(ADMIN_EMAILS):
                st.markdown(f'<span class="badge">{email}</span>', unsafe_allow_html=True)
        else:
            st.caption("No configured admins set.")

        st.write("")
        st.markdown(heading('user', 'Admins Added In-App', size=18), unsafe_allow_html=True)

        added = load_added_admins()

        if added:
            for record in added:
                a_col1, a_col2, a_col3 = st.columns([3, 2, 1])
                with a_col1:
                    st.markdown(f"**{record['email']}**")
                with a_col2:
                    st.caption(f"Added by {record.get('added_by', 'unknown')} · {record.get('added_at', '')}")
                with a_col3:
                    if st.button("Remove", key=f"remove_admin_{record['email']}", use_container_width=True):
                        remove_admin(record["email"])
                        st.rerun()
        else:
            st.caption("No admins have been added from within the app yet.")


st.markdown("""
<div style="border-top:1px solid rgba(255,255,255,0.05);margin-top:32px;padding:24px;
            display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;">
  <div style="display:flex;align-items:center;gap:10px;">
    <span style="color:var(--text-muted);font-size:13px;">© 2026 LeoAxis Technologies</span>
    <span style="color:var(--border-subtle);">·</span>
    <span style="color:var(--text-muted);font-size:13px;">AI Powered Business Intelligence</span>
  </div>
  <div style="display:flex;gap:16px;">
    <span style="color:var(--text-muted);font-size:12px;">leoaxis.com</span>
    <span style="color:var(--text-muted);font-size:12px;">info@leoaxis.com</span>
  </div>
</div>
""", unsafe_allow_html=True)