import logging
import os

from dotenv import load_dotenv
from openai import OpenAI

from tools.config import get_secret

load_dotenv()

OPENAI_API_KEY = get_secret("OPENAI_API_KEY")
GEMINI_API_KEY = get_secret("GEMINI_API_KEY")
GEMINI_MODEL = get_secret("GEMINI_MODEL", "gemini-2.5-flash")

logger = logging.getLogger("leoaxis.ai_client")
logging.basicConfig(level=logging.INFO)

SYSTEM_PROMPT = "You are a senior Business Consultant at LeoAxis Technologies."


def get_client():

    if not OPENAI_API_KEY:
        return None

    return OpenAI(api_key=OPENAI_API_KEY)


def _gemini_configured() -> bool:
    return bool(GEMINI_API_KEY)


def is_live() -> bool:
    """Returns True if a real OpenAI OR Gemini key is configured (used for a
    small UI indicator so it's obvious when responses are offline fallback
    text)."""

    return bool(OPENAI_API_KEY) or _gemini_configured()


def _call_openai(prompt: str) -> str:
    client = get_client()

    if client is None:
        raise RuntimeError("No OPENAI_API_KEY configured")

    response = client.chat.completions.create(
        model="gpt-4.1-mini",
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        temperature=0.7,
    )

    return response.choices[0].message.content


def _call_gemini(prompt: str) -> str:
    if not _gemini_configured():
        raise RuntimeError("No GEMINI_API_KEY configured")

    # Imported lazily so the app still runs even if google-generativeai
    # isn't installed and only OpenAI (or no key at all) is being used.
    import google.generativeai as genai

    genai.configure(api_key=GEMINI_API_KEY)
    model = genai.GenerativeModel(
        GEMINI_MODEL,
        system_instruction=SYSTEM_PROMPT,
    )

    response = model.generate_content(
        prompt,
        generation_config={"temperature": 0.7},
    )

    return response.text


def generate_ai_response(prompt: str, fallback: str = "") -> str:
    """
    Tries a live AI call and returns `fallback` if nothing is configured or
    every configured provider fails. Never raises.

    Provider order: OpenAI first (if OPENAI_API_KEY is set), then Gemini
    (if GEMINI_API_KEY is set) as an automatic backup -- e.g. if the OpenAI
    key runs out of quota/credits, Gemini picks up the request instead of
    silently falling back to canned text. If neither key is set, or both
    calls fail, `fallback` is returned.

    `fallback` should be pre-built, data-driven text (see recommendation.py,
    pitch_generator.py, followup.py) -- not a generic placeholder -- so the
    app is genuinely useful even with no API key configured, which is the
    common case for a student/internship demo environment.
    """

    if OPENAI_API_KEY:
        try:
            return _call_openai(prompt)
        except Exception as e:
            logger.warning("OpenAI call failed: %s", e)
            if _gemini_configured():
                logger.info("Falling back to Gemini for this request.")

    if _gemini_configured():
        try:
            return _call_gemini(prompt)
        except Exception as e:
            logger.warning("Gemini call failed, falling back to offline response: %s", e)
            return fallback

    if not OPENAI_API_KEY:
        logger.info("No OPENAI_API_KEY or GEMINI_API_KEY configured -- using offline fallback response.")

    return fallback
