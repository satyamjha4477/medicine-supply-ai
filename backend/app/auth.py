"""Signed HttpOnly cookie authentication and role-based access control."""

import base64
import hashlib
import hmac
import json
import logging
import os
import secrets
import time
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request, Response

from .security import is_https

logger = logging.getLogger(__name__)

COOKIE_NAME = "msi_session"
SESSION_TTL_SECONDS = 8 * 3600
PBKDF2_ITERATIONS = 120_000

_EPHEMERAL_SECRET = secrets.token_bytes(32)


@dataclass(frozen=True)
class User:
    """Authenticated user identity and RBAC role."""

    username: str
    name: str
    role: str  # "viewer", "approver", or "admin"


def _secret_key() -> bytes:
    configured = os.getenv("SESSION_SECRET")
    if configured:
        return configured.encode()
    return _EPHEMERAL_SECRET


def hash_password(password: str, salt: str | None = None) -> str:
    """Hash a plaintext password with PBKDF2-HMAC-SHA256 and a random or given hex salt."""
    salt_hex = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), bytes.fromhex(salt_hex), PBKDF2_ITERATIONS
    ).hex()
    return f"{salt_hex}${digest}"


def verify_password(password: str, stored: str) -> bool:
    """Verify a plaintext password against a stored 'salt$digest' PBKDF2 string."""
    try:
        salt_hex, expected_hex = stored.split("$", 1)
    except ValueError:
        return False
    actual = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), bytes.fromhex(salt_hex), PBKDF2_ITERATIONS
    ).hex()
    return hmac.compare_digest(actual, expected_hex)


# Built-in simulated hospital staff accounts (active when DEMO_MODE=true or no custom users set).
_DEMO_ACCOUNTS: dict[str, tuple[str, str, str]] = {
    "asha": ("Dr. Asha Mehta", "approver", hash_password("pharmacist123")),
    "admin": ("Chief Pharmacist Admin", "admin", hash_password("admin123")),
    "viewer": ("Ward Observer", "viewer", hash_password("viewer123")),
}


def _load_accounts() -> dict[str, tuple[str, str, str]]:
    """Load accounts from APP_USERS_JSON if provided; else use demo accounts in demo mode."""
    raw = os.getenv("APP_USERS_JSON")
    if raw:
        parsed = json.loads(raw)
        return {
            u: (info["name"], info["role"], info["password_hash"]) for u, info in parsed.items()
        }
    if os.getenv("DEMO_MODE") == "true":
        return _DEMO_ACCOUNTS
    return {}


def authenticate(username: str, password: str) -> User | None:
    """Validate username and password in constant time and return a User on success."""
    accounts = _load_accounts()
    record = accounts.get(username.strip().lower())
    if not record:
        # Constant-time dummy work to prevent username timing enumeration.
        verify_password(password, "00" * 16 + "$" + "00" * 32)
        return None
    name, role, password_hash = record
    if not verify_password(password, password_hash):
        return None
    return User(username=username.strip().lower(), name=name, role=role)


def _sign(payload_b64: str) -> str:
    sig = hmac.new(_secret_key(), payload_b64.encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(sig).decode().rstrip("=")


def create_session_token(user: User) -> str:
    """Serialize and HMAC-sign an expiring session token for the given user."""
    payload = {
        "u": user.username,
        "n": user.name,
        "r": user.role,
        "exp": int(time.time()) + SESSION_TTL_SECONDS,
    }
    raw = json.dumps(payload, separators=(",", ":")).encode()
    payload_b64 = base64.urlsafe_b64encode(raw).decode().rstrip("=")
    return f"{payload_b64}.{_sign(payload_b64)}"


def parse_session_token(token: str) -> User | None:
    """Verify signature and expiration of a session token and return its User if valid."""
    try:
        payload_b64, signature = token.split(".", 1)
    except ValueError:
        return None
    expected = _sign(payload_b64)
    if not hmac.compare_digest(signature, expected):
        return None
    padded = payload_b64 + "=" * (-len(payload_b64) % 4)
    try:
        data = json.loads(base64.urlsafe_b64decode(padded))
    except (ValueError, KeyError, TypeError, json.JSONDecodeError):
        return None
    if int(data.get("exp", 0)) < int(time.time()):
        return None
    return User(username=data["u"], name=data["n"], role=data["r"])


def set_session_cookie(response: Response, request: Request, user: User) -> None:
    """Attach an HttpOnly SameSite=Lax session cookie to the outgoing response."""
    secure = os.getenv("COOKIE_SECURE") == "true" or is_https(request)
    response.set_cookie(
        key=COOKIE_NAME,
        value=create_session_token(user),
        httponly=True,
        samesite="lax",
        secure=secure,
        max_age=SESSION_TTL_SECONDS,
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    """Expire the session cookie on logout."""
    response.delete_cookie(key=COOKIE_NAME, path="/")


def current_user_optional(request: Request) -> User | None:
    """Return the signed-in User from the request cookie, or None if unauthenticated."""
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        return None
    return parse_session_token(token)


def require_user(user: User | None = Depends(current_user_optional)) -> User:
    """FastAPI dependency requiring any authenticated session."""
    if user is None:
        raise HTTPException(401, "Sign in required.")
    return user


def require_approver(user: User = Depends(require_user)) -> User:
    """FastAPI dependency requiring 'approver' or 'admin' role."""
    if user.role not in ("approver", "admin"):
        raise HTTPException(403, "Pharmacist approver permission required.")
    return user


def require_admin(user: User = Depends(require_user)) -> User:
    """FastAPI dependency requiring 'admin' role."""
    if user.role != "admin":
        raise HTTPException(403, "Administrator permission required.")
    return user
