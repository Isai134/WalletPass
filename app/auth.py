from __future__ import annotations

"""Password + session auth for the SaaS business flow.

Passwords use PBKDF2-HMAC-SHA256 (stdlib, per-user salt) so no new
dependencies enter the Lambda image. Sessions are server-side items in the
existing DynamoDB table: the browser holds only a random bearer token in an
HttpOnly cookie, and the stored item id is an HMAC of that token, so neither
a table dump nor a cookie alone is enough to forge a session.

Auth env vars (APP_ENV, SESSION_SECRET, SIGNUP_INVITE_CODE) are read fresh on
each call instead of the lru-cached Settings so tests and the local harness
can flip them without cache invalidation tricks.
"""

import hashlib
import hmac
import logging
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import HTTPException, Request

logger = logging.getLogger("datepass.auth")

SESSION_COOKIE = "datepass_session"
SESSION_TTL_DAYS = 30
_PBKDF2_ITERATIONS = 300_000

# Timing-equalizer for logins against unknown emails.
_DUMMY_PASSWORD_HASH: str | None = None

_dev_session_secret: str | None = None


def app_env() -> str:
    return (os.getenv("APP_ENV") or "production").strip().lower() or "production"


def is_development() -> bool:
    return app_env() == "development"


def session_secret() -> str:
    secret = (os.getenv("SESSION_SECRET") or "").strip()
    if secret:
        return secret
    if is_development():
        global _dev_session_secret
        if _dev_session_secret is None:
            _dev_session_secret = secrets.token_urlsafe(32)
            logger.warning(
                "SESSION_SECRET is not set; using an ephemeral development secret "
                "(all sessions reset when the process restarts)"
            )
        return _dev_session_secret
    raise RuntimeError("SESSION_SECRET must be configured when APP_ENV is not 'development'")


def signup_invite_code() -> str:
    return (os.getenv("SIGNUP_INVITE_CODE") or "").strip()


def signup_requires_invite() -> bool:
    return not is_development()


def check_signup_allowed(invite_code: str) -> None:
    """Raise unless open signup (development) or a valid invite code was given."""
    if not signup_requires_invite():
        return
    expected = signup_invite_code()
    if not expected:
        raise HTTPException(status_code=503, detail="El registro está temporalmente cerrado. Contacta a DatePASS para una invitación.")
    if not hmac.compare_digest(invite_code.strip().encode("utf-8"), expected.encode("utf-8")):
        raise HTTPException(status_code=403, detail="Código de invitación inválido.")


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), _PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, iterations, salt, expected = stored.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), int(iterations))
        return hmac.compare_digest(digest.hex(), expected)
    except (AttributeError, TypeError, ValueError):
        return False


def dummy_password_check(password: str) -> None:
    """Burn the same PBKDF2 cost for unknown emails to keep login timing flat."""
    global _DUMMY_PASSWORD_HASH
    if _DUMMY_PASSWORD_HASH is None:
        _DUMMY_PASSWORD_HASH = hash_password("datepass-dummy-login")
    verify_password(password, _DUMMY_PASSWORD_HASH)


def email_pointer_id(email: str) -> str:
    return f"user-email#{email.strip().lower()}"


def _session_item_id(token: str) -> str:
    digest = hmac.new(session_secret().encode("utf-8"), token.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"sess-{digest}"


def create_session(repo, user: dict[str, Any]) -> str:
    """Persist a session item and return the cookie token."""
    token = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    repo.create(
        {
            "id": _session_item_id(token),
            "kind": "session",
            "user_id": user["id"],
            "tenant_id": user["tenant_id"],
            "created_at": now.isoformat(),
            "expires_at": (now + timedelta(days=SESSION_TTL_DAYS)).isoformat(),
        }
    )
    return token


def delete_session(repo, token: str) -> None:
    if token:
        repo.delete(_session_item_id(token))


def set_session_cookie(response, token: str) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=SESSION_TTL_DAYS * 24 * 3600,
        httponly=True,
        samesite="lax",
        secure=not is_development(),
        path="/",
    )


def clear_session_cookie(response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/")


def session_context(request: Request | None) -> dict[str, Any] | None:
    """Return {'user', 'tenant', 'session'} for a valid session cookie, else None."""
    if request is None:
        return None
    token = request.cookies.get(SESSION_COOKIE, "")
    if not token:
        return None
    from . import main  # lazy: tests monkeypatch main.repo

    session = main.repo.get(_session_item_id(token))
    if not session or session.get("kind") != "session":
        return None
    try:
        expires = datetime.fromisoformat(session["expires_at"])
    except (KeyError, ValueError):
        return None
    if expires <= datetime.now(timezone.utc):
        main.repo.delete(session["id"])
        return None
    user = main.repo.get(session.get("user_id", ""))
    tenant = main.repo.get(session.get("tenant_id", ""))
    if not user or user.get("kind") != "user" or user.get("status") != "active":
        return None
    if not tenant or tenant.get("kind") != "tenant" or tenant.get("status") != "active":
        return None
    return {"user": user, "tenant": tenant, "session": session}


def require_account(request: Request) -> dict[str, Any]:
    """API guard: 401 JSON when there is no valid session."""
    context = session_context(request)
    if context is None:
        raise HTTPException(status_code=401, detail="Inicia sesión para continuar")
    return context
