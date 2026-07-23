"""
Multi-language toggle — a small dict-based string table for fixed UI
labels (fast, free, no API dependency), plus an AI-powered fallback for
translating free-form report text (executive summaries, pitches) on the
fly when a language other than English is selected.

Add a language by adding a key to LANGUAGES and a matching column to
STRINGS. Falls back to English for any key/language not covered.
"""

from tools.ai_client import generate_ai_response

LANGUAGES = {
    "en": "English",
    "hi": "Hindi",
    "te": "Telugu",
}

STRINGS = {
    "nav_dashboard":      {"en": "Dashboard",             "hi": "डैशबोर्ड",              "te": "డాష్‌బోర్డ్"},
    "lead_score":         {"en": "Lead Score",             "hi": "लीड स्कोर",             "te": "లీడ్ స్కోర్"},
    "website_quality":    {"en": "Website Quality",        "hi": "वेबसाइट गुणवत्ता",       "te": "వెబ్‌సైట్ నాణ్యత"},
    "buy_analysis":       {"en": "Buy Analysis",           "hi": "खरीद विश्लेषण",         "te": "కొనుగోలు విశ్లేషణ"},
    "sales_pitch":        {"en": "Sales Pitch",            "hi": "बिक्री पिच",            "te": "సేల్స్ పిచ్"},
    "roi_estimate":       {"en": "Revenue / ROI Estimate", "hi": "राजस्व / आरओआई अनुमान", "te": "రెవెన్యూ / ROI అంచనా"},
    "competitor_comparison": {"en": "Competitor Comparison", "hi": "प्रतिस्पर्धी तुलना",  "te": "పోటీదారుల పోలిక"},
    "website_mockup":     {"en": "AI Website Mockup",      "hi": "एआई वेबसाइट मॉकअप",     "te": "AI వెబ్‌సైట్ మాక్అప్"},
    "send_report":        {"en": "Send Report",            "hi": "रिपोर्ट भेजें",          "te": "నివేదిక పంపండి"},
    "shareable_link":      {"en": "Shareable Link",        "hi": "साझा करने योग्य लिंक",   "te": "షేర్ చేయదగిన లింక్"},
}


def t(key: str, lang: str = "en") -> str:
    entry = STRINGS.get(key)
    if not entry:
        return key
    return entry.get(lang) or entry.get("en") or key


def translate_text(text: str, lang: str) -> str:
    """AI-powered translation for free-form report text. Returns the
    original text unchanged for English or if no AI key is configured —
    never blocks the report from rendering."""

    if not text or lang == "en" or lang not in LANGUAGES:
        return text

    language_name = LANGUAGES[lang]
    prompt = (
        f"Translate the following business report text into {language_name}. "
        "Keep numbers, percentages, and proper nouns (company/brand names) unchanged. "
        "Return ONLY the translated text, no notes or preamble:\n\n" + text
    )

    return generate_ai_response(prompt, fallback=text)
