"""
LeoAxis Assistant — an in-app chatbot that helps users understand and use
the platform: what the Lead Score means, how Buy Analysis decides a
priority, how to reach LeoAxis, and how to use each page. Grounded in the
app's own knowledge rather than open-ended chat, and — like every other
AI feature in this app — falls back to real, useful answers when no
OpenAI key is configured, rather than going silent.

Without a live OpenAI key, this cannot generate genuinely novel answers —
no local system can. What it does instead is match each question against
a broad, topic-scored knowledge base (see FAQ_FALLBACKS below) so that
almost any reasonable question about the platform gets its own specific
answer rather than everything funneling into one generic reply. Add an
OpenAI key (see .env) and the exact same code switches to real generative
answers automatically — no other change needed.
"""

from tools.ai_client import generate_ai_response

KNOWLEDGE_BASE = """
LeoAxis Lead Intelligence is an AI-powered sales tool built by LeoAxis Technologies.

PAGES:
- Smart Analysis: paste a business name or URL; the app auto-detects whether it has a website
  and routes to the right analysis path automatically.
- Business Has Website: analyzes an existing website's SEO, performance, mobile-friendliness,
  content depth, and contactability/trust, each scored out of 20 (100 total), then generates a
  business report, sales pitch, and follow-up email.
- Business Has No Website: builds an outreach package for a business with no website — treated
  as a high-opportunity, first-mover lead.
- Nearby Business Finder: searches real businesses of any type near a location (free, no API key,
  using open map data) and ranks them by priority.
- Dashboard: Profile, Buy Analysis, Analytics (charts + history), Help, Enquiries tabs.
- Admin Dashboard: site-wide traffic and lead analytics, visible only to admin accounts.
- AI Assistant: this chat, available as its own full page.

WEBSITE GRADE: A-F letter grade derived from the 0-100 Website Quality score
(A=90+, B=75-89, C=55-74, D=35-54, F=below 35).

WEBSITE QUALITY vs LEAD SCORE: Website Quality (0-100) measures how good the site itself is.
Lead Score (0-100) measures sales opportunity, which is roughly the inverse — a weaker site is
a bigger opportunity for LeoAxis — but only counts as a strong lead if the business is also
reachable via email, phone, or a contact page.

BUY ANALYSIS (rule-based, not AI): every lead gets one of three priority calls based on Lead Score:
- PURSUE NOW (score 75+): contact within 24-48 hours.
- NURTURE (score 45-74): add to a 2-3 week follow-up sequence.
- LONG-TERM WATCH (score below 45): revisit next quarter.
Each call also shows a Confidence level (High/Medium/Low, based on how much real data was found)
and specific pros/cons drawn from the actual analysis, never generic text.

REPORTS: every analysis can be downloaded as a Markdown or PDF report, including the business
report, sales pitch, follow-up email, and Buy Analysis.

CONTACT LEOAXIS: WhatsApp/Call +91 96180 76715, email info@leoaxis.com, website www.leoaxis.com.

ACCOUNTS: email/password, passwords hashed with a salt (never stored in plain text), session uses
a signed JWT token kept in the page URL so a refresh keeps you signed in.

COST: The platform itself has no cost to use. Some AI-generated content improves with an OpenAI
API key configured, but works with a data-driven fallback even without one. The Nearby Business
Finder is entirely free, using open map data.
"""

# Each entry: (keywords, answer). Matching is scored, not first-match —
# the entry whose keywords appear most in the question wins, so broader
# or overlapping phrasing still lands on the most relevant answer.
FAQ_FALLBACKS = [
    (("lead score",), "The Lead Score (0-100) estimates how strong a sales opportunity a business is. A weaker existing website usually means a *bigger* opportunity for LeoAxis — but it only counts as a strong lead if the business is also reachable (email, phone, or contact page)."),
    (("website quality", "quality score"), "Website Quality (0-100) is split into five 20-point categories — SEO, Performance, Mobile & UX, Content Depth, and Contactability & Trust. It measures how good the site itself is, which is a different question from Lead Score (how strong the sales opportunity is)."),
    (("grade", "letter grade", "a-f", "a to f"), "The letter grade (A-F) is a quick-read summary of the Website Quality score: A is 90+, B is 75-89, C is 55-74, D is 35-54, and F is below 35."),
    (("buy analysis", "priority", "pursue now", "nurture", "long-term watch", "long term watch"), "Buy Analysis gives every lead a priority call based on its Lead Score: 75+ is 'Pursue Now' (contact within 24-48 hours), 45-74 is 'Nurture' (a 2-3 week follow-up sequence), and below 45 is 'Long-Term Watch' (revisit next quarter). It's rule-based, not AI — the same score always gives the same call, so it's fully explainable."),
    (("confidence",), "The Confidence level (High/Medium/Low) on a Buy Analysis card reflects how much real data was actually found for that lead — not how strong the opportunity is. A low-confidence 'Pursue Now' is still worth chasing, just with less certainty behind the read."),
    (("contact", "phone", "whatsapp", "call leoaxis", "reach leoaxis", "reach out"), "You can reach LeoAxis directly on WhatsApp or by phone at +91 96180 76715, or by email at info@leoaxis.com. There are quick contact buttons at the top of every page and on every Buy Analysis card."),
    (("nearby", "find business", "schools near", "gyms near", "restaurants near", "search businesses"), "The Nearby Business Finder page lets you search any business type (schools, restaurants, gyms, anything) near a location, using free open map data — no API key needed. It ranks every result by priority so you can compare several real prospects at once."),
    (("no website", "without a website", "doesn't have a website", "does not have a website"), "The 'Business Has No Website' page is for prospects with no online presence — LeoAxis treats these as high-opportunity, first-mover leads, since there's no incumbent vendor to compete with. It still generates a sales pitch, follow-up email, and Buy Analysis for them."),
    (("has a website", "existing website", "analyze a website", "analyze website", "website analysis"), "The 'Business Has Website' page analyzes an existing site's SEO, performance, mobile-friendliness, content depth, and contactability, each scored out of 20 (100 total), then generates a business report, sales pitch, and follow-up email — all specific to that site's actual gaps."),
    (("smart analysis", "auto-detect", "auto detect", "which page", "which scenario"), "Smart Analysis is the fastest way in — paste just a business name or URL, and it automatically detects whether the business has a website and routes to the matching analysis path, so you don't have to pick manually."),
    (("admin", "admin dashboard"), "The Admin Dashboard shows site-wide traffic and lead analytics — page views, signups, a conversion funnel, and a leaderboard of the hottest leads found — but it's only visible to accounts listed as admins in the app's configuration. Regular users won't see it."),
    (("account", "sign in", "sign up", "password", "login", "log in", "register"), "Accounts use email/password sign-in. Passwords are hashed with a salt and never stored in plain text, and your session uses a signed token kept in the page URL — so refreshing the page keeps you signed in without retyping anything."),
    (("report", "download", "pdf", "markdown", "export"), "Every analysis — the business report, sales pitch, follow-up email, and Buy Analysis — can be downloaded as a Markdown or PDF report, ready to send or file."),
    (("cost", "price", "free", "pricing", "how much"), "The platform itself is free to use. Some AI-generated content is sharper with an OpenAI API key configured, but everything still works using a data-driven fallback without one. The Nearby Business Finder is entirely free either way, using open map data."),
    (("dashboard", "analytics", "history"), "The Dashboard has tabs for your Profile, Buy Analysis (your latest lead's priority call), Analytics (charts and your analysis history), Help, and Enquiries — everything you need without leaving the page."),
    (("strength", "issue", "what's working", "issues to fix"), "Every website analysis returns two parallel lists: confirmed Strengths (what the site already does well) and severity-tagged Issues to Fix (Critical, Important, or Minor), so you can see both sides at a glance rather than just a list of problems."),
    (("theme", "dark mode", "light mode", "colour", "color"), "You can switch between dark and light themes from the sidebar — your preference applies across every page."),
    (("who made", "who built", "what is this", "what is leoaxis", "leoaxis technologies"), "This is LeoAxis Lead Intelligence, built by LeoAxis Technologies — an AI-powered platform that finds, scores, and prioritizes sales leads, then writes the outreach for you."),
    (("accurate", "reliable", "trust the score"), "Every score is explainable — Buy Analysis and Website Quality are both rule-based, not AI guesses, so the same input always gives the same, traceable result. Where data is thin (e.g. a site that blocks automated visitors), the app flags that explicitly instead of presenting a misleading score."),
    (("hi", "hello", "hey there", "good morning", "good afternoon"), "Hey! I'm the LeoAxis Assistant — ask me about Lead Score, Buy Analysis, any of the pages, or how to reach the LeoAxis team directly."),
    (("thank", "thanks", "thank you"), "Happy to help — let me know if anything else comes up while you're using the platform."),
]


def _local_answer(question: str) -> str:
    q = question.lower()

    best_score = 0
    best_answer = None

    for keywords, answer in FAQ_FALLBACKS:
        score = sum(1 for k in keywords if k in q)
        if score > best_score:
            best_score = score
            best_answer = answer

    if best_answer:
        return best_answer

    return (
        "I can help with how Lead Score, Website Quality, and Buy Analysis work, how to use any "
        "page (Smart Analysis, Website Analysis, No-Website Opportunity, Nearby Business Finder, "
        "Dashboard), or how to reach LeoAxis directly (WhatsApp/Call +91 96180 76715, "
        "info@leoaxis.com). What would you like to know?"
    )


def ask_assistant(question: str, context: dict = None) -> str:
    """
    Answers a user's question about the platform. Uses a live AI call when
    available (grounded in KNOWLEDGE_BASE plus any current-page context),
    and falls back to a scored FAQ match otherwise.
    """

    fallback = _local_answer(question)

    context_note = ""
    if context:
        parts = [f"{k}: {v}" for k, v in context.items() if v]
        if parts:
            context_note = "\n\nCurrent context (use only if relevant to the question):\n" + "\n".join(parts)

    prompt = f"""
You are the LeoAxis Assistant, a helpful in-app guide for the LeoAxis Lead Intelligence platform.

Reference knowledge about the platform:
{KNOWLEDGE_BASE}
{context_note}

User's question:
{question}

Answer in 2-4 sentences, plainly and specifically. Only use the reference knowledge above —
never invent features, pricing, or contact details that aren't listed. If the question is
completely unrelated to this platform or to LeoAxis's business, politely say you can only
help with using this platform and reaching LeoAxis Technologies.
"""

    return generate_ai_response(prompt, fallback=fallback)