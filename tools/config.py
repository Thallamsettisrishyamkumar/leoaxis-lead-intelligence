"""
Shared secret/config reader.

Locally, secrets come from a .env file (via python-dotenv) and are read
through os.getenv(). When deployed on Streamlit Community Cloud, secrets
are instead entered into the app's "Secrets" settings panel and exposed
through st.secrets — they are never committed to the repo either way.

This helper checks both, so the same code works unchanged in both
environments without the rest of the app needing to know which one it's
running in.
"""

import os

import streamlit as st


def get_secret(key: str, default=None):
    value = os.getenv(key)

    if value:
        return value

    try:
        if key in st.secrets:
            return st.secrets[key]
    except Exception:
        pass  # no secrets.toml present (normal for local runs) — fall through

    return default