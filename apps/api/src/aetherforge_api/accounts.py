"""Who is making a request: the single local owner, or a signed-in account.

``single`` mode keeps one configured owner and no login. ``accounts`` mode gives
each person their own runs. Passwords are stored only as scrypt hashes, and a
session is a signed, expiring cookie.
"""

import base64
import hashlib
import hmac
import secrets
import time
from contextvars import ContextVar
from typing import Final

from fastapi import HTTPException, Request

from aetherforge_api.settings import settings

SESSION_COOKIE: Final = "aetherforge_session"
SESSION_SECONDS: Final = 7 * 24 * 3600
SUBJECT_PREFIX: Final = "local:"
_SCRYPT_N: Final = 2**14

_subject: ContextVar[str | None] = ContextVar("aetherforge_subject", default=None)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=_SCRYPT_N, r=8, p=1)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt, digest = stored.split("$")
        actual = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=_SCRYPT_N, r=8, p=1)
        return hmac.compare_digest(actual, bytes.fromhex(digest))
    except ValueError:
        return False


def _sign(payload: str) -> str:
    secret = settings.session_secret
    if secret is None:
        raise RuntimeError("Accounts need AETHERFORGE_SESSION_SECRET.")
    return hmac.new(secret.get_secret_value().encode(), payload.encode(), "sha256").hexdigest()


def issue_session(subject: str, *, now: float | None = None) -> str:
    expires = int(now if now is not None else time.time()) + SESSION_SECONDS
    payload = f"{base64.urlsafe_b64encode(subject.encode()).decode()}.{expires}"
    return f"{payload}.{_sign(payload)}"


def read_session(token: str, *, now: float | None = None) -> str | None:
    """Return the subject of a genuine, unexpired session."""
    payload, _, signature = token.rpartition(".")
    if not payload or not hmac.compare_digest(signature.encode(), _sign(payload).encode()):
        return None
    encoded, _, expires = payload.partition(".")
    if int(expires) < (now if now is not None else time.time()):
        return None
    return base64.urlsafe_b64decode(encoded).decode()


async def require_identity(request: Request) -> None:
    """Route guard. It is async so the identity it records reaches the handler."""
    if settings.auth_mode == "single":
        _subject.set(settings.demo_owner_subject)
        return
    subject = read_session(request.cookies.get(SESSION_COOKIE, ""))
    if subject is None:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    _subject.set(subject)


def current_subject() -> str:
    """The owner of this request; only valid behind ``require_identity``."""
    subject = _subject.get()
    if subject is None:
        raise RuntimeError("This route is missing its identity guard.")
    return subject
