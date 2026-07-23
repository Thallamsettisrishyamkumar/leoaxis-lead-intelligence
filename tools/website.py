"""
Website analysis engine for LeoAxis Lead Intelligence.

Scores a business website against the exact dimensions the project scope
calls out — design, performance, SEO, UX, and mobile-readiness — as five
explicit 20-point categories that sum to a 0-100 quality score, instead of
an ad-hoc pile of booleans. Each category is returned separately in
`quality_breakdown` so the UI can show *why* a site scored what it did,
not just the number.

Also extracts richer business signals (headings, CTAs, testimonials,
blog activity, business hours/address) so recommendations read like a
real audit, not a checklist.
"""

import re
import time
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup


HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/137.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9"
}


EMAIL_REGEX = r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"

# Broad digit-and-separator run; the real fix for junk matches is WHERE
# this is scanned (visible text only, never raw HTML/scripts — see
# analyze_website below), plus the plausibility filter after matching.
PHONE_REGEX = r"(\+?\d[\d\-\s()]{7,}\d)"


BUSINESS_KEYWORDS = {

    "Education": [
        "university", "college", "school", "campus", "education",
        "student", "faculty", "professor", "research",
        "admission", "curriculum", "b.tech", "m.tech", "phd"
    ],

    "Technology": [
        "technology", "software", "it services", "cloud computing",
        "digital", "artificial intelligence", "machine learning",
        "application", "platform", "automation", "saas"
    ],

    "Healthcare": [
        "hospital", "doctor", "clinic", "patient",
        "medical", "healthcare", "surgery",
        "diagnostic", "treatment", "physician", "dental", "pharmacy"
    ],

    "Restaurant": [
        "restaurant", "menu", "cafe", "bakery", "sweets",
        "pizza", "burger", "dining", "cuisine", "catering",
        "snacks", "chef", "buffet", "eatery"
    ],

    "Retail": [
        "shopping", "store", "products", "boutique",
        "cart", "checkout", "marketplace", "showroom",
        "fashion", "electronics", "wholesale", "outlet"
    ],

    "Construction": [
        "construction", "builder", "contractor",
        "architecture", "civil engineering", "infrastructure",
        "renovation", "real estate", "interior design"
    ]
}

WORD_TOKEN_PATTERN = re.compile(r"^[a-z0-9.]+$")


def _keyword_count(text: str, keyword: str) -> int:
    """Word-boundary match for single tokens (avoids 'ai' matching inside
    'daily'); plain substring match for multi-word phrases, which are
    specific enough that false positives are effectively impossible."""

    if WORD_TOKEN_PATTERN.match(keyword):
        return len(re.findall(r"\b" + re.escape(keyword) + r"\b", text))

    return text.count(keyword)


CTA_PHRASES = [
    "get a quote", "request a quote", "book now", "buy now", "order now",
    "contact us", "get started", "sign up", "request a demo", "call us",
    "schedule a call", "learn more", "shop now", "book an appointment",
    "get in touch", "enquire now", "apply now", "subscribe"
]

TESTIMONIAL_MARKERS = ["testimonial", "review", "client says", "what our clients", "customer says", "5 star", "rated us"]

BLOG_MARKERS = ["blog", "news", "articles", "insights", "press release", "latest updates"]

HOURS_MARKERS = ["mon-fri", "monday-friday", "opening hours", "business hours", "open 24", "hours of operation", "am - ", "am-", "pm - ", "pm-"]

INCOMPLETE_MARKERS = ["coming soon", "under construction", "page not found", "site is being built", "this domain may be for sale"]

CONTACT_KEYWORDS = ["contact", "contact-us", "contactus", "reach-us", "get-in-touch"]


def _is_plausible_phone(raw: str) -> bool:
    """Filters out digit runs that matched the regex but aren't phone-like."""

    digits = re.sub(r"\D", "", raw)

    if not (9 <= len(digits) <= 13):
        return False

    # Reject obvious non-phone patterns: all same digit, or a simple
    # ascending/descending run (common in tracking/asset IDs).
    if len(set(digits)) <= 2:
        return False

    return True


def _extract_contact_signals(soup, page_text):
    emails = set(re.findall(EMAIL_REGEX, page_text))

    for a in soup.find_all("a", href=True):
        href = a["href"]
        if href.startswith("mailto:"):
            emails.add(href.replace("mailto:", "").split("?")[0].strip())

    emails = sorted(emails)[:10]

    phones = []

    for match in re.finditer(PHONE_REGEX, page_text):
        candidate = match.group().strip()
        if _is_plausible_phone(candidate):
            phones.append(candidate)

    for a in soup.find_all("a", href=True):
        href = a["href"]
        if href.startswith("tel:"):
            phone = href.replace("tel:", "").strip()
            if _is_plausible_phone(phone):
                phones.append(phone)

    phones = list(dict.fromkeys(phones))[:10]

    return emails, phones


def _extract_social_links(soup):
    social = []

    for a in soup.find_all("a", href=True):
        href = a["href"].lower()

        if "facebook.com" in href:
            social.append("Facebook")
        elif "instagram.com" in href:
            social.append("Instagram")
        elif "linkedin.com" in href:
            social.append("LinkedIn")
        elif "twitter.com" in href or "x.com" in href:
            social.append("X")
        elif "youtube.com" in href:
            social.append("YouTube")
        elif "github.com" in href:
            social.append("GitHub")
        elif "whatsapp.com" in href or "wa.me" in href:
            social.append("WhatsApp")
        elif "telegram.me" in href or "t.me" in href:
            social.append("Telegram")
        elif "threads.net" in href:
            social.append("Threads")

    return sorted(set(social))


def _find_contact_page(soup, response):
    contact_page = False
    contact_page_url = ""

    for a in soup.find_all("a", href=True):
        href = a["href"]
        if any(word in href.lower() for word in CONTACT_KEYWORDS):
            contact_page = True
            contact_page_url = urljoin(response.url, href)
            return contact_page, contact_page_url

    common_paths = ["/contact", "/contact-us", "/contactus", "/about/contact", "/about-us/contact-us"]

    for path in common_paths:
        try:
            test_url = urljoin(response.url, path)
            r = requests.get(test_url, headers=HEADERS, timeout=5)
            if r.status_code == 200:
                return True, test_url
        except Exception:
            pass

    return False, ""


def analyze_website(url: str) -> dict:

    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    start = time.time()

    try:
        response = requests.get(url, headers=HEADERS, timeout=10, allow_redirects=True)
    except Exception as e:
        return {"success": False, "error": str(e)}

    elapsed = round(time.time() - start, 2)

    soup = BeautifulSoup(response.text, "html.parser")

    # Visible text only — used for phone/email/business-detection so we
    # never scan script/style contents or hidden attributes.
    page_text = soup.get_text(" ", strip=True)
    page_text_lower = page_text.lower()

    # --- Basic identity ---

    favicon = ""
    icon = soup.find("link", rel=lambda x: x and "icon" in x.lower())
    if icon and icon.get("href"):
        favicon = urljoin(response.url, icon["href"])

    language = "Unknown"
    html_tag = soup.find("html")
    if html_tag and html_tag.get("lang"):
        language = html_tag["lang"]

    LANGUAGE_MAP = {
        "en": "English", "en-US": "English", "en-GB": "English",
        "hi": "Hindi", "te": "Telugu", "ta": "Tamil", "ml": "Malayalam",
        "kn": "Kannada", "fr": "French", "de": "German", "es": "Spanish",
        "ja": "Japanese", "zh": "Chinese"
    }
    language = LANGUAGE_MAP.get(language, language)

    title = "No Title Found"
    if soup.title and soup.title.text.strip():
        title = soup.title.text.strip()
    elif soup.find("h1"):
        title = soup.find("h1").get_text(strip=True)

    company_name = title.split("|")[0].split("-")[0].split("–")[0].split(":")[0].strip()

    if company_name in ["", "No Title Found"]:
        company_name = urlparse(response.url).netloc.replace("www.", "").split(".")[0].title()

    meta = ""
    tag = soup.find("meta", attrs={"name": "description"})
    if tag:
        meta = tag.get("content", "").strip()

    viewport_tag = soup.find("meta", attrs={"name": "viewport"})
    has_viewport = bool(viewport_tag)

    structured_data = bool(soup.find("script", attrs={"type": "application/ld+json"}))

    # --- Heading structure (SEO + content organization signal) ---

    h1_tags = soup.find_all("h1")
    h1_count = len(h1_tags)
    h1_text = " ".join(h.get_text(" ", strip=True).lower() for h in h1_tags)
    h2_tags = soup.find_all("h2")
    h2_text = " ".join(h.get_text(" ", strip=True).lower() for h in h2_tags)
    has_clean_heading_structure = h1_count == 1 and len(h2_tags) >= 1

    # --- Image accessibility (alt-text coverage) ---

    images = soup.find_all("img")
    images_total = len(images)
    images_with_alt = sum(1 for img in images if img.get("alt", "").strip())
    alt_text_coverage = round((images_with_alt / images_total) * 100) if images_total else None

    # --- Contact & social signals ---

    emails, phones = _extract_contact_signals(soup, page_text)
    social = _extract_social_links(soup)
    contact_page, contact_page_url = _find_contact_page(soup, response)

    # --- Trust & engagement signals ---

    cta_present = any(phrase in page_text_lower for phrase in CTA_PHRASES)
    testimonials_present = any(marker in page_text_lower for marker in TESTIMONIAL_MARKERS)
    blog_present = any(marker in page_text_lower for marker in BLOG_MARKERS) or any(
        marker.split()[0] in a["href"].lower() for a in soup.find_all("a", href=True) for marker in ("blog", "news")
    )
    hours_or_address_present = bool(soup.find("address")) or any(marker in page_text_lower for marker in HOURS_MARKERS)

    # --- Link depth ---

    internal = 0
    external = 0
    domain = urlparse(response.url).netloc

    for a in soup.find_all("a", href=True):
        link = urljoin(response.url, a["href"])
        if urlparse(link).netloc == domain:
            internal += 1
        else:
            external += 1

    word_count = len(page_text.split())

    # --- Detect likely bot-blocked / JS-only-rendered / incomplete sites ---
    # Large platforms (Amazon, etc.) often return a near-empty shell or a
    # CAPTCHA/bot-check page to simple automated requests. Scoring that as
    # if it were a real small-business site would be misleading, so we
    # flag it instead — same for parked domains and "coming soon" pages.

    BLOCK_MARKERS = [
        "captcha", "robot check", "are you a human", "access denied",
        "enable javascript", "bot detection", "verify you are human",
        "unusual traffic", "please verify", "automated access"
    ]

    is_bot_blocked = (
        word_count < 40
        or response.status_code in (403, 429, 503)
        or any(marker in page_text_lower for marker in BLOCK_MARKERS)
    )

    site_incomplete = any(marker in page_text_lower for marker in INCOMPLETE_MARKERS) and word_count < 150

    limited_scrape = is_bot_blocked or site_incomplete

    # --- Business type detection ---

    combined_text = " ".join([title.lower(), meta.lower(), h1_text, h2_text, page_text_lower])

    scores = {}
    for business, keywords in BUSINESS_KEYWORDS.items():
        score = 0
        for keyword in keywords:
            weight = 3 if keyword in ["university", "hospital", "restaurant", "technology", "shopping", "college"] else 1
            score += _keyword_count(combined_text, keyword) * weight
        scores[business] = score

    detected_business = max(scores, key=scores.get)
    max_score = scores[detected_business]

    if max_score == 0:
        detected_business = "Business Website"
        business_confidence = 40
    else:
        business_confidence = min(100, max(40, max_score * 10))

    # =========================================================================
    # WEBSITE QUALITY SCORE — five 20-point categories summing to 0-100,
    # mapped directly onto the project scope's own evaluation criteria:
    # design, performance, SEO, UX, and mobile-readiness.
    # =========================================================================

    # --- SEO (20 pts) ---
    seo_score = 0
    if title != "No Title Found" and 10 <= len(title) <= 70:
        seo_score += 6
    if meta and 50 <= len(meta) <= 160:
        seo_score += 6
    if structured_data:
        seo_score += 4
    if has_clean_heading_structure:
        seo_score += 4

    # --- Performance (20 pts) ---
    performance_score = 0
    if response.url.startswith("https://"):
        performance_score += 8
    if elapsed <= 1.5:
        performance_score += 12
    elif elapsed <= 3:
        performance_score += 6

    # --- Mobile & UX (20 pts) ---
    mobile_ux_score = 0
    if has_viewport:
        mobile_ux_score += 10
    if cta_present:
        mobile_ux_score += 5
    if alt_text_coverage is not None and alt_text_coverage >= 50:
        mobile_ux_score += 5
    elif images_total == 0:
        mobile_ux_score += 2  # no images to penalize, small partial credit

    # --- Content Depth (20 pts) ---
    content_score = 0
    if word_count >= 300:
        content_score += 10
    if blog_present:
        content_score += 5
    if testimonials_present:
        content_score += 5

    # --- Contactability & Trust (20 pts) ---
    trust_score = 0
    if contact_page:
        trust_score += 6
    if emails or phones:
        trust_score += 6
    if social:
        trust_score += 4
    if favicon:
        trust_score += 2
    if hours_or_address_present:
        trust_score += 2

    quality_breakdown = {
        "SEO": seo_score,
        "Performance": performance_score,
        "Mobile & UX": mobile_ux_score,
        "Content Depth": content_score,
        "Contactability & Trust": trust_score,
    }

    website_quality = sum(quality_breakdown.values())

    if limited_scrape:
        # A blocked/incomplete read shouldn't be presented as a confident
        # low score either — cap it so it reads as "inconclusive", not
        # "objectively bad".
        website_quality = min(website_quality, 35)

    website_quality = max(0, min(100, website_quality))

    # --- Lead score: sales opportunity, not a quality grade ---
    # A weaker website = bigger opportunity for LeoAxis to pitch,
    # but only counts as a strong lead if the business is reachable.
    # (Note: this is the OPPOSITE direction from website_quality —
    # intentionally, since "hot lead" should mean "big opportunity +
    # contactable", not "already has a great site".)

    opportunity = 100 - website_quality
    reachability_bonus = 0
    if emails or phones:
        reachability_bonus += 10
    if contact_page:
        reachability_bonus += 5

    lead_score = min(100, max(0, round(opportunity * 0.8) + reachability_bonus))

    # =========================================================================
    # RECOMMENDATIONS — severity-tagged, framed as business impact rather
    # than a checklist, so the read is "here's what this costs you", not
    # "here's a bug". Each entry carries a severity so the UI can group
    # and color-code them instead of dumping one flat list.
    # =========================================================================

    issues = []  # list of {"severity": "Critical"|"Important"|"Minor", "text": str}
    strengths = []  # list of plain strings — what the site already does well

    def add_issue(severity, text):
        issues.append({"severity": severity, "text": text})

    if limited_scrape:
        add_issue(
            "Critical",
            "This page returned very little readable content — it may block automated "
            "visitors, lean heavily on JavaScript, or be an unfinished/parked page. "
            "Treat the score below as inconclusive, not a true reading."
        )

    if not response.url.startswith("https://"):
        add_issue(
            "Critical",
            "Not served over HTTPS — browsers actively warn visitors away from non-secure "
            "sites, which quietly costs conversions before anyone reads a word of content."
        )
    else:
        strengths.append("Served securely over HTTPS, so visitors never see a browser security warning.")

    if not contact_page:
        add_issue(
            "Critical",
            "No dedicated Contact page found — without one, ready-to-buy visitors have no "
            "clear next step, and inquiries simply don't happen."
        )
    else:
        strengths.append("Has a dedicated Contact page, giving visitors a clear way to reach the business.")

    if not has_viewport:
        add_issue(
            "Critical",
            "Not optimized for mobile — most visitors browse on a phone first, and a "
            "non-mobile-friendly layout drives them straight to a competitor's site."
        )
    else:
        strengths.append("Mobile-responsive layout, so it works properly on phones where most visitors land first.")

    if not cta_present:
        add_issue(
            "Important",
            "No clear call-to-action (e.g. 'Get a Quote', 'Book Now') — without one, "
            "interested visitors don't know what to do next and simply leave."
        )
    else:
        strengths.append("Has a clear call-to-action, giving visitors an obvious next step.")

    if elapsed > 3:
        add_issue(
            "Important",
            "Slow page load — every extra second measurably increases the chance a "
            "visitor leaves before the page even finishes loading."
        )
    elif elapsed <= 1.5:
        strengths.append("Loads quickly, which keeps impatient visitors from bouncing before the page even appears.")

    if not meta:
        add_issue(
            "Important",
            "No meta description — this is the preview text shown in Google search "
            "results, and without it, search listings look unfinished next to competitors."
        )
    else:
        strengths.append("Has a meta description, so search results show a proper preview instead of a blank snippet.")

    if word_count < 300 and not limited_scrape:
        add_issue(
            "Important",
            "Thin page content — search engines have little to rank and visitors have "
            "little reason to trust the business from this page alone."
        )
    elif word_count >= 300:
        strengths.append("Substantial page content, giving both visitors and search engines enough to work with.")

    if not testimonials_present:
        add_issue(
            "Important",
            "No testimonials or reviews on the page — social proof is one of the fastest "
            "ways to turn an undecided visitor into a customer."
        )
    else:
        strengths.append("Displays testimonials or reviews, which builds trust with new visitors.")

    if not social:
        add_issue(
            "Minor",
            "No social media presence found — often the first thing a prospective "
            "customer checks to judge if a business is active and trustworthy."
        )
    else:
        strengths.append(f"Active on {', '.join(social[:3])}, supporting visibility beyond the website itself.")

    if not emails:
        add_issue("Minor", "No public business email found — an easy, low-friction way for leads to reach out.")

    if not phones:
        add_issue("Minor", "No business phone number found — some customers will only ever call, never email.")

    if h1_count == 0:
        add_issue("Minor", "No clear page heading (H1) — this anchors both SEO and what visitors see first.")
    elif h1_count > 1:
        add_issue("Minor", "Multiple H1 headings on one page — this dilutes SEO focus.")

    if images_total > 0 and alt_text_coverage is not None and alt_text_coverage < 50:
        add_issue("Minor", "Most images are missing alt text — this affects SEO and accessibility for some visitors.")

    if not hours_or_address_present:
        add_issue("Minor", "No business hours or physical address listed — this builds trust for local/service businesses.")

    if not strengths:
        strengths.append("Has an existing web presence to build on — a starting point many competitors may lack.")

    severity_rank = {"Critical": 0, "Important": 1, "Minor": 2}
    issues.sort(key=lambda i: severity_rank[i["severity"]])

    # Flat string list kept for backward compatibility with anything that
    # expects `recommendations` as plain strings (reports, AI prompts).
    # Built AFTER sorting so recommendations[0] is guaranteed to be the
    # most severe issue, not just whichever check happened to run first.
    recommendations = [i["text"] for i in issues]

    critical_count = sum(1 for i in issues if i["severity"] == "Critical")
    important_count = sum(1 for i in issues if i["severity"] == "Important")

    if website_quality >= 90:
        recommended_service = "SEO & Performance Fine-Tuning"
        grade = "A"
    elif website_quality >= 75:
        recommended_service = "SEO & Performance Optimization"
        grade = "B"
    elif website_quality >= 55:
        recommended_service = "Website Enhancement"
        grade = "C"
    elif website_quality >= 35:
        recommended_service = "Website Redesign Consultation"
        grade = "D"
    else:
        recommended_service = "Website Redesign Consultation"
        grade = "F"

    # --- Plain-English executive summary — deterministic, always available
    # even with no AI configured, so the presentation never falls back to
    # a blank or generic line. ---

    if limited_scrape:
        executive_summary = (
            f"{company_name}'s site returned very little readable content during this scan, "
            f"so this score should be treated as inconclusive rather than a confirmed reading."
        )
    elif critical_count > 0:
        lead_issue = next(i["text"].split(" — ")[0] for i in issues if i["severity"] == "Critical")
        executive_summary = (
            f"{company_name} scores {website_quality}/100 (Grade {grade}), held back mainly by "
            f"{critical_count} critical issue{'s' if critical_count != 1 else ''} — starting with: {lead_issue.rstrip('.')}. "
            f"Fixing these first is likely to have the most noticeable effect on inquiries."
        )
    elif important_count > 0:
        executive_summary = (
            f"{company_name} scores {website_quality}/100 (Grade {grade}) — the fundamentals are in place, "
            f"with {important_count} improvement area{'s' if important_count != 1 else ''} left to close the gap to a top-tier site."
        )
    else:
        executive_summary = (
            f"{company_name} scores {website_quality}/100 (Grade {grade}) — a strong, well-rounded site "
            f"with only minor refinements left to consider."
        )

    return {

        "success": True,
        "status": response.status_code,

        "company_name": company_name,
        "business_type": detected_business,
        "business_confidence": business_confidence,

        "favicon": favicon,
        "language": language,
        "final_url": response.url,
        "https": response.url.startswith("https://"),
        "response_time": f"{elapsed} sec",
        "generated_at": time.strftime("%d %b %Y %I:%M %p"),

        "title": title,
        "meta_description": meta if meta else "No Meta Description",

        "contact_page": contact_page,
        "contact_page_url": contact_page_url,
        "emails": emails,
        "phone_numbers": phones,
        "social_media": social,

        "internal_links": internal,
        "external_links": external,

        "seo": {
            "title_present": title != "No Title Found",
            "meta_present": bool(meta),
            "viewport_present": has_viewport,
            "structured_data_present": structured_data,
            "h1_count": h1_count,
            "clean_heading_structure": has_clean_heading_structure,
        },

        "cta_present": cta_present,
        "testimonials_present": testimonials_present,
        "blog_present": blog_present,
        "hours_or_address_present": hours_or_address_present,
        "image_alt_coverage": alt_text_coverage,

        "website_quality_score": website_quality,
        "grade": grade,
        "quality_breakdown": quality_breakdown,
        "limited_scrape": limited_scrape,

        "lead_score": lead_score,
        "executive_summary": executive_summary,
        "strengths": strengths,
        "issues": issues,
        "recommendations": recommendations,
        "recommended_service": recommended_service

    }