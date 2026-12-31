"""Authentication for taskd.

Two modes, decided by the contents of the `users` table:

Legacy anonymous mode (no users): the app behaves exactly like the
pre-multi-user build. When TASKD_API_KEY is set, all API endpoints
(except health and version) require it in the X-API-Key header; when
unset, the app is open. Requests resolve to an anonymous admin.

Authenticated mode (users exist): requests must carry either the
taskd_session login cookie or a personal API token / the configured
TASKD_API_KEY in the X-API-Key header. The env key maps to the first
admin user, so existing integrations (Home Assistant, n8n, docker-
update-checker) keep working across the upgrade.

Passwords are hashed with PBKDF2-HMAC-SHA256 (stdlib only). Login is
throttled in memory: 5 failures per identity within 5 minutes locks
that identity out (a restart clears the counter).
"""

import hashlib
import hmac
import os
import secrets
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Depends, HTTPException, Request, Security
from fastapi.security import APIKeyHeader
from sqlalchemy import select, delete
from sqlalchemy.orm import Session as DbSession

from .database import get_db
from .models import AuthSession, AuthToken, User

_api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)

SESSION_COOKIE = "taskd_session"
SESSION_TTL = timedelta(days=30)
# Refresh a session's expiry once less than half its lifetime remains.
SESSION_REFRESH_THRESHOLD = timedelta(days=15)

PBKDF2_ITERATIONS = 300_000
PBKDF2_FMT = "pbkdf2_sha256"

THROTTLE_MAX_FAILURES = 5
THROTTLE_WINDOW_SECONDS = 300


def get_configured_api_key():
    """Return the expected API key, or None when the env gate is disabled."""
    return os.getenv("TASKD_API_KEY") or None


# ---------------------------------------------------------------------------
# Password hashing
# ---------------------------------------------------------------------------


def hash_password(password: str) -> str:
    """Hash a password with PBKDF2-HMAC-SHA256 (stdlib, no dependencies)."""
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS
    )
    return f"{PBKDF2_FMT}${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """Constant-time password verification; returns False on malformed input."""
    try:
        fmt, iterations, salt_hex, hash_hex = stored.split("$")
        if fmt != PBKDF2_FMT:
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
    except (ValueError, AttributeError):
        return False
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, int(iterations)
    )
    return hmac.compare_digest(digest, expected)


def hash_token(token: str) -> str:
    """Fast hash for high-entropy tokens (unlike passwords, not secret-dependent)."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Current user resolution
# ---------------------------------------------------------------------------


@dataclass
class CurrentUser:
    """Resolved identity for one request.

    Anonymous mode: id is None and is_admin is True (legacy single-user
    behavior, including the env-key gate when TASKD_API_KEY is set).
    """

    id: Optional[str]
    username: Optional[str]
    display_name: Optional[str]
    is_admin: bool

    @property
    def is_anonymous(self) -> bool:
        return self.id is None


ANONYMOUS_ADMIN = CurrentUser(id=None, username=None, display_name=None, is_admin=True)


def users_exist(db: DbSession) -> bool:
    return db.execute(select(User.id).limit(1)).first() is not None


def _user_from_row(user: User) -> CurrentUser:
    return CurrentUser(
        id=user.id,
        username=user.username,
        display_name=user.display_name,
        is_admin=user.is_admin,
    )


def _resolve_session(
    db: DbSession, cookie_token: str
) -> Optional[tuple[CurrentUser, AuthSession]]:
    """Resolve a session cookie value to its user; refresh sliding expiry."""
    session = db.get(AuthSession, hash_token(cookie_token))
    if session is None:
        return None
    now = datetime.now(timezone.utc)
    expires_at = _as_utc(session.expires_at)
    if expires_at <= now:
        db.delete(session)
        db.commit()
        return None
    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        return None
    if expires_at - now < SESSION_REFRESH_THRESHOLD:
        session.expires_at = now + SESSION_TTL
        db.commit()
    return _user_from_row(user), session


def _resolve_api_key(db: DbSession, api_key: str) -> Optional[CurrentUser]:
    """Resolve X-API-Key: personal token first, then the configured env key."""
    token = db.execute(
        select(AuthToken).where(AuthToken.token_hash == hash_token(api_key))
    ).scalar_one_or_none()
    if token is not None:
        user = db.get(User, token.user_id)
        if user is None or not user.is_active:
            return None
        token.last_used_at = datetime.now(timezone.utc)
        db.commit()
        return _user_from_row(user)

    expected = get_configured_api_key()
    if expected is not None and secrets.compare_digest(
        api_key.encode("utf-8"), expected.encode("utf-8")
    ):
        # The env key acts as a bootstrap admin token so pre-existing
        # integrations survive the multi-user upgrade.
        admin = db.execute(
            select(User)
            .where(User.is_admin.is_(True), User.is_active.is_(True))
            .order_by(User.created_at)
            .limit(1)
        ).scalar_one_or_none()
        if admin is not None:
            return _user_from_row(admin)
    return None


def resolve_current_user(
    request: Request, api_key: Optional[str], db: DbSession
) -> Optional[CurrentUser]:
    """Best-effort resolution; returns None when no identity can be established.

    In legacy anonymous mode the anonymous admin is returned whenever the
    request would have been accepted pre-multi-user (no env key configured,
    or a matching key).
    """
    if not users_exist(db):
        expected = get_configured_api_key()
        if expected is None:
            return ANONYMOUS_ADMIN
        if api_key is not None and secrets.compare_digest(
            api_key.encode("utf-8"), expected.encode("utf-8")
        ):
            return ANONYMOUS_ADMIN
        return None

    cookie_token = request.cookies.get(SESSION_COOKIE)
    if cookie_token:
        resolved = _resolve_session(db, cookie_token)
        if resolved is not None:
            return resolved[0]

    if api_key:
        return _resolve_api_key(db, api_key)

    return None


def get_current_user(
    request: Request,
    api_key: Optional[str] = Security(_api_key_header),
    db: DbSession = Depends(get_db),
) -> CurrentUser:
    """Dependency guarding API endpoints.

    Raises 401 unless the request resolves to a real user, or to the
    anonymous admin in legacy mode (with the env-key gate honored).
    """
    user = resolve_current_user(request, api_key, db)
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid or missing credentials")
    return user


def require_admin(current_user: CurrentUser = Depends(get_current_user)) -> CurrentUser:
    """Dependency for admin-only endpoints (webhooks, user management)."""
    if not current_user.is_admin:
        raise HTTPException(status_code=403, detail="Admin access required")
    return current_user


# ---------------------------------------------------------------------------
# Credential lifecycle (sessions, tokens, login throttling)
# ---------------------------------------------------------------------------


def create_session(db: DbSession, user: User) -> str:
    """Create a login session; returns the raw cookie token (stored hashed)."""
    token = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    db.add(
        AuthSession(
            id=hash_token(token),
            user_id=user.id,
            created_at=now,
            expires_at=now + SESSION_TTL,
        )
    )
    # Opportunistic sweep of expired sessions (global, cheap, low traffic)
    db.execute(delete(AuthSession).where(AuthSession.expires_at < now))
    db.commit()
    return token


def delete_session(db: DbSession, cookie_token: str) -> None:
    session = db.get(AuthSession, hash_token(cookie_token))
    if session is not None:
        db.delete(session)
        db.commit()


def create_token(db: DbSession, user_id: str, name: str) -> tuple[str, AuthToken]:
    """Create a personal API token; returns (raw token, row).

    The raw token is only ever shown once at creation; only its
    SHA-256 hash is stored.
    """
    token = secrets.token_urlsafe(32)
    row = AuthToken(
        user_id=user_id,
        name=name,
        token_hash=hash_token(token),
    )
    db.add(row)
    db.commit()
    return token, row


def set_session_cookie(response, token: str) -> None:
    """Attach the login session cookie (HttpOnly, SameSite=Strict, 30 days)."""
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(SESSION_TTL.total_seconds()),
        httponly=True,
        samesite="strict",
        path="/",
    )


def clear_session_cookie(response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/")


class _LoginThrottle:
    """In-memory failure counter per identity (username, case-insensitive).

    Single-process by design; a restart clears the counters.
    """

    def __init__(self):
        self._failures: dict[str, tuple[int, float]] = {}
        self._lock = threading.Lock()

    def _prune(self, now: float) -> None:
        stale = [
            k
            for k, (_, first_at) in self._failures.items()
            if now - first_at >= THROTTLE_WINDOW_SECONDS
        ]
        for k in stale:
            del self._failures[k]

    def check(self, identity: str) -> None:
        """Raise 429 when the identity is locked out."""
        key = identity.lower()
        now = time.monotonic()
        with self._lock:
            self._prune(now)
            entry = self._failures.get(key)
            if entry is not None:
                count, first_at = entry
                if (
                    count >= THROTTLE_MAX_FAILURES
                    and now - first_at < THROTTLE_WINDOW_SECONDS
                ):
                    raise HTTPException(
                        status_code=429,
                        detail="Too many failed logins; try again in a few minutes",
                    )

    def record_failure(self, identity: str) -> None:
        key = identity.lower()
        now = time.monotonic()
        with self._lock:
            self._prune(now)
            entry = self._failures.get(key)
            if entry is None or now - entry[1] >= THROTTLE_WINDOW_SECONDS:
                self._failures[key] = (1, now)
            else:
                self._failures[key] = (entry[0] + 1, entry[1])

    def clear(self, identity: str) -> None:
        with self._lock:
            self._failures.pop(identity.lower(), None)


login_throttle = _LoginThrottle()


def _as_utc(dt: datetime) -> datetime:
    """SQLite returns naive datetimes for timezone-aware columns."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt
