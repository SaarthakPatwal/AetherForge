"""Sign up, sign in, and sign out, used only when accounts are enabled."""

import hmac
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from aetherforge_api.accounts import (
    SESSION_COOKIE,
    SESSION_SECONDS,
    SUBJECT_PREFIX,
    hash_password,
    issue_session,
    read_session,
    verify_password,
)
from aetherforge_api.dependencies import get_db_session
from aetherforge_api.models import UserRecord
from aetherforge_api.repository_seeding import seed_demo_repositories
from aetherforge_api.settings import settings

router = APIRouter(prefix="/auth", tags=["accounts"])
MAX_FAILED_LOGINS = 5
LOCK_MINUTES = 15
# Compared against when the name is unknown, so both cases take similar time.
_UNUSED_HASH = hash_password("no account has this password")


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=3, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    password: str = Field(min_length=10, max_length=200)


class SignUp(Credentials):
    invite_code: str = Field(default="", max_length=200)


class Identity(BaseModel):
    mode: str
    username: str | None


def _require_accounts() -> None:
    if settings.auth_mode != "accounts":
        raise HTTPException(status_code=404, detail="Accounts are not enabled.")


def _start_session(request: Request, response: Response, subject: str) -> Identity:
    response.set_cookie(
        SESSION_COOKIE,
        issue_session(subject),
        max_age=SESSION_SECONDS,
        httponly=True,
        samesite="strict",
        secure=request.url.scheme == "https",
    )
    return Identity(mode="accounts", username=subject.removeprefix(SUBJECT_PREFIX))


@router.get("/me", response_model=Identity)
def who_am_i(request: Request) -> Identity:
    """Tell the dashboard whether to show the sign-in form."""
    if settings.auth_mode != "accounts":
        return Identity(mode="single", username=None)
    subject = read_session(request.cookies.get(SESSION_COOKIE, ""))
    return Identity(
        mode="accounts",
        username=subject.removeprefix(SUBJECT_PREFIX) if subject else None,
    )


@router.post("/signup", response_model=Identity, status_code=201)
def sign_up(
    body: SignUp,
    request: Request,
    response: Response,
    session: Annotated[Session, Depends(get_db_session)],
) -> Identity:
    """Create an account. The invite code keeps strangers off your model quota."""
    _require_accounts()
    code = settings.signup_code
    if code is None or not hmac.compare_digest(
        body.invite_code.encode(), code.get_secret_value().encode()
    ):
        raise HTTPException(status_code=403, detail="That invite code is not valid.")
    subject = SUBJECT_PREFIX + body.username.lower()
    if session.scalar(select(UserRecord.id).where(UserRecord.provider_subject == subject)):
        raise HTTPException(status_code=409, detail="That username is taken.")
    session.add(UserRecord(provider_subject=subject, password_hash=hash_password(body.password)))
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="That username is taken.") from None
    # Every account starts with the bundled cases and no access to other repositories.
    seed_demo_repositories(session, owner_subject=subject, repositories=[])
    session.commit()
    return _start_session(request, response, subject)


@router.post("/login", response_model=Identity)
def log_in(
    body: Credentials,
    request: Request,
    response: Response,
    session: Annotated[Session, Depends(get_db_session)],
) -> Identity:
    """Sign in, locking the account for a while after repeated wrong passwords."""
    _require_accounts()
    subject = SUBJECT_PREFIX + body.username.lower()
    user = session.scalar(
        select(UserRecord).where(UserRecord.provider_subject == subject).with_for_update()
    )
    now = datetime.now(UTC)
    if user is not None and user.locked_until is not None and user.locked_until > now:
        raise HTTPException(status_code=429, detail="Too many attempts. Try again later.")
    stored = user.password_hash if user is not None and user.password_hash else _UNUSED_HASH
    if not verify_password(body.password, stored) or user is None or user.status != "active":
        if user is not None:
            user.failed_logins += 1
            if user.failed_logins >= MAX_FAILED_LOGINS:
                user.failed_logins = 0
                user.locked_until = now + timedelta(minutes=LOCK_MINUTES)
            session.commit()
        raise HTTPException(status_code=401, detail="Wrong username or password.")
    user.failed_logins = 0
    user.locked_until = None
    session.commit()
    return _start_session(request, response, subject)


@router.post("/logout", response_model=Identity)
def log_out(response: Response) -> Identity:
    _require_accounts()
    response.delete_cookie(SESSION_COOKIE)
    return Identity(mode="accounts", username=None)
