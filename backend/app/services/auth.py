import hashlib
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import Depends, HTTPException, Request, Response
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.persistence import AuthSession, User


SESSION_COOKIE_NAME = "ssr_session"
SESSION_TTL_SECONDS = 12 * 60 * 60
_raw_samesite = os.getenv("AUTH_COOKIE_SAMESITE", "lax").strip().lower()
COOKIE_SAMESITE: Literal["lax", "strict", "none"] = (
    _raw_samesite if _raw_samesite in {"lax", "strict", "none"} else "lax"  # type: ignore[assignment]
)
COOKIE_SECURE = (
    os.getenv("AUTH_COOKIE_SECURE", "false").strip().lower() == "true"
    or COOKIE_SAMESITE == "none"
)
_password_hash = PasswordHash.recommended()
_dummy_password_hash = _password_hash.hash(secrets.token_urlsafe(32))


def hash_password(password: str) -> str:
    return _password_hash.hash(password)


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def hash_session_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _cookie_options() -> dict:
    return {
        "key": SESSION_COOKIE_NAME,
        "httponly": True,
        "secure": COOKIE_SECURE or COOKIE_SAMESITE == "none",
        "samesite": COOKIE_SAMESITE,
        "path": "/",
    }


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        value=token,
        max_age=SESSION_TTL_SECONDS,
        **_cookie_options(),
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(**_cookie_options())


def check_password(password: str, user: User | None) -> bool:
    stored_hash = user.password_hash if user else _dummy_password_hash
    return _password_hash.verify(password, stored_hash) and user is not None


def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
) -> User:
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        raise HTTPException(status_code=401, detail="Authentication required.")

    auth_session = db.scalar(
        select(AuthSession).where(AuthSession.token_hash == hash_session_token(token))
    )
    if auth_session is None:
        raise HTTPException(status_code=401, detail="Authentication required.")

    expires_at = auth_session.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= datetime.now(timezone.utc):
        db.delete(auth_session)
        db.commit()
        raise HTTPException(status_code=401, detail="Session expired. Please log in again.")

    user = db.get(User, auth_session.user_id)
    if user is None:
        db.delete(auth_session)
        db.commit()
        raise HTTPException(status_code=401, detail="Authentication required.")
    return user


def create_auth_session(db: Session, user: User) -> str:
    now = datetime.now(timezone.utc)
    # Delete expired sessions for this user using the modern select() style.
    expired = db.execute(
        select(AuthSession).where(
            AuthSession.user_id == user.user_id,
            AuthSession.expires_at < now,
        )
    ).scalars().all()
    for s in expired:
        db.delete(s)
    token = new_session_token()
    db.add(
        AuthSession(
            token_hash=hash_session_token(token),
            user_id=user.user_id,
            expires_at=now + timedelta(seconds=SESSION_TTL_SECONDS),
        )
    )
    db.commit()
    return token
