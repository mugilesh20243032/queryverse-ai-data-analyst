"""Admin login: scrypt password hashes, server-side sessions in an httpOnly cookie, CSRF token for writes, lockout.

Two ways in:
- Browser: POST /auth/login sets the `analyst_session` cookie (httpOnly, SameSite=Strict). Requests that change data must
  also send `X-CSRF-Token` (returned by login and /auth/me), so a cross-site form can't act with the admin's cookie.
- Service-to-service (the evaluation platform, P4): `X-API-Key` against API_KEY. It never reaches the browser: nginx no
  longer injects it, so the web UI only works with a login.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import Request
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db.models import AuthSession, User
from ..db.session import session_scope
from ..shared.errors import AppError
from ..shared.logging import get_logger

log = get_logger("auth")
COOKIE = "analyst_session"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
_N, _R, _P = 2**14, 8, 1           # scrypt cost (~16 MB, tens of ms): standard interactive-login parameters


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)
    return f"scrypt${_N}${_R}${_P}${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, n, r, p, salt, dk = stored.split("$")
        if algo != "scrypt":
            return False
        got = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p), dklen=len(bytes.fromhex(dk)))
        return hmac.compare_digest(got, bytes.fromhex(dk))
    except (ValueError, TypeError):
        return False


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@dataclass
class Principal:
    kind: str                 # "user" | "service"
    user_id: int | None
    username: str
    role: str
    csrf_token: str | None = None


class Unauthorized(AppError):
    def __init__(self, message: str = "Please sign in."):
        super().__init__("unauthorized", message, 401)


async def seed_admin(username: str, password: str) -> bool:
    """Create the admin on first start. Never overwrites an existing user (change the password in the DB, not by env)."""
    async with session_scope() as s:
        if (await s.execute(select(User.id).limit(1))).first():
            return False
        s.add(User(username=username, password_hash=hash_password(password), role="admin", failed_logins=0))
    if password in {"password", "admin", "changeme"}:
        log.warning("weak_admin_password", hint="set ADMIN_PASSWORD before exposing this app beyond localhost")
    return True


async def login(s: AsyncSession, username: str, password: str, *, ttl_hours: int, max_failures: int,
                lockout_minutes: int) -> tuple[str, AuthSession, User]:
    now = datetime.now(UTC)
    user = (await s.execute(select(User).where(User.username == username).with_for_update())).scalar_one_or_none()
    if user is None:
        verify_password(password, hash_password("timing-equaliser"))   # same work for unknown users: no username probing by timing
        raise Unauthorized("Wrong username or password.")
    if user.locked_until and user.locked_until > now:
        raise AppError("locked", "Too many failed attempts. Try again in a few minutes.", 429)
    if not verify_password(password, user.password_hash):
        user.failed_logins += 1
        if user.failed_logins >= max_failures:
            user.locked_until, user.failed_logins = now + timedelta(minutes=lockout_minutes), 0
            log.warning("login_locked", username=username)
        await s.commit()            # persist the counter even though we raise
        raise Unauthorized("Wrong username or password.")
    user.failed_logins, user.locked_until, user.last_login_at = 0, None, now
    await s.execute(delete(AuthSession).where(AuthSession.expires_at < now))        # housekeeping
    token = secrets.token_urlsafe(32)
    sess = AuthSession(token_hash=_token_hash(token), user_id=user.id, csrf_token=secrets.token_urlsafe(24),
                       expires_at=now + timedelta(hours=ttl_hours))
    s.add(sess)
    return token, sess, user


async def logout(s: AsyncSession, token: str | None) -> None:
    if token:
        await s.execute(delete(AuthSession).where(AuthSession.token_hash == _token_hash(token)))


async def principal_from_request(request: Request) -> Principal:
    settings = request.app.state.settings
    key = request.headers.get("x-api-key")
    if key and settings.api_key and hmac.compare_digest(key, settings.api_key.get_secret_value()):
        return Principal("service", None, "api-key", "service")
    token = request.cookies.get(COOKIE)
    if not token:
        raise Unauthorized()
    async with session_scope() as s:
        row = (await s.execute(select(AuthSession, User).join(User, User.id == AuthSession.user_id)
                               .where(AuthSession.token_hash == _token_hash(token)))).first()
        if row is None:
            raise Unauthorized("Your session has ended. Please sign in again.")
        sess, user = row
        expired = sess.expires_at <= datetime.now(UTC)
        if expired:
            await s.delete(sess)
    if expired:
        raise Unauthorized("Your session has expired. Please sign in again.")
    p = Principal("user", user.id, user.username, user.role, sess.csrf_token)
    if request.method not in SAFE_METHODS:
        sent = request.headers.get("x-csrf-token") or ""
        if not hmac.compare_digest(sent, sess.csrf_token):
            raise AppError("csrf_failed", "Missing or invalid X-CSRF-Token header.", 403)
    return p


async def require_admin(request: Request) -> Principal:
    """FastAPI dependency for every data route: an admin session (browser) or the service API key."""
    p = await principal_from_request(request)
    if p.kind == "user" and p.role != "admin":
        raise AppError("forbidden", "Admin access required.", 403)
    request.state.principal = p
    return p
