import hashlib
import json
import os
import secrets
from datetime import datetime, timedelta, timezone

import jwt

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
USERS_PATH = os.path.join(DATA_DIR, "users.json")
SECRET_PATH = os.path.join(DATA_DIR, ".jwt_secret")

PBKDF2_ITERATIONS = 100_000
JWT_ALGORITHM = "HS256"
TOKEN_TTL_HOURS = 24 * 30  # stay signed in for 30 days


# ---------------------------------------------------------------------------
# User store
# ---------------------------------------------------------------------------

def _load_users() -> dict:
    if not os.path.exists(USERS_PATH):
        return {}
    try:
        with open(USERS_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save_users(users: dict) -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(USERS_PATH, "w", encoding="utf-8") as f:
        json.dump(users, f, indent=2)


def _hash_password(password: str, salt: str = None) -> tuple:
    if salt is None:
        salt = secrets.token_hex(16)
    pwd_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        PBKDF2_ITERATIONS,
    ).hex()
    return pwd_hash, salt


def _public_view(record: dict) -> dict:
    """Strips the password hash/salt before handing a record back to the UI."""
    return {k: v for k, v in record.items() if k not in ("password_hash", "salt")}


def user_exists(email: str) -> bool:
    return email.strip().lower() in _load_users()


def register_user(full_name: str, age: int, email: str, password: str) -> dict:
    """Creates a new account. Raises ValueError if the email is already registered."""

    users = _load_users()
    key = email.strip().lower()

    if key in users:
        raise ValueError("An account with this email already exists.")

    pwd_hash, salt = _hash_password(password)

    record = {
        "full_name": full_name.strip(),
        "age": int(age),
        "email": email.strip(),
        "password_hash": pwd_hash,
        "salt": salt,
        "created_at": datetime.now().strftime("%d %b %Y %I:%M %p"),
    }

    users[key] = record
    _save_users(users)

    return _public_view(record)


def authenticate(email: str, password: str):
    """Returns the public user record on success, or None on failure."""

    users = _load_users()
    key = email.strip().lower()
    record = users.get(key)

    if not record:
        return None

    candidate_hash, _ = _hash_password(password, record.get("salt"))

    if secrets.compare_digest(candidate_hash, record.get("password_hash", "")):
        return _public_view(record)

    return None


def get_user_by_email(email: str):
    users = _load_users()
    record = users.get(email.strip().lower())
    return _public_view(record) if record else None


# ---------------------------------------------------------------------------
# JWT session tokens
# ---------------------------------------------------------------------------

def _get_jwt_secret() -> str:
    os.makedirs(DATA_DIR, exist_ok=True)
    if os.path.exists(SECRET_PATH):
        with open(SECRET_PATH, "r", encoding="utf-8") as f:
            existing = f.read().strip()
            if existing:
                return existing
    secret = secrets.token_hex(32)
    with open(SECRET_PATH, "w", encoding="utf-8") as f:
        f.write(secret)
    return secret


JWT_SECRET = _get_jwt_secret()


def issue_token(user_record: dict) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user_record["email"],
        "name": user_record.get("full_name"),
        "iat": now,
        "exp": now + timedelta(hours=TOKEN_TTL_HOURS),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def verify_token(token: str):
    """Returns the public user record if the token is valid and unexpired, else None."""

    if not token:
        return None

    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except Exception:
        return None

    return get_user_by_email(payload.get("sub", ""))