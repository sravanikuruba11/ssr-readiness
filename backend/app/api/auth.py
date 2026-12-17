import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.limiter import limiter
from app.database import get_db
from app.models.persistence import AuthSession, User
from app.models.schemas import (
    AuthenticatedUser,
    LoginRequest,
    RegisterRequest,
    UpdateProfileRequest,
)
from app.services.auth import (
    SESSION_COOKIE_NAME,
    check_password,
    clear_session_cookie,
    create_auth_session,
    get_current_user,
    hash_password,
    hash_session_token,
    set_session_cookie,
)

router = APIRouter(prefix="/api/v1/auth", tags=["authentication"])


@router.post("/register", response_model=AuthenticatedUser, status_code=201)
@limiter.limit("5/minute")
def register(
    request: Request,
    body: RegisterRequest,
    response: Response,
    db: Session = Depends(get_db),
) -> User:
    user = User(
        user_id=str(uuid.uuid4()),
        full_name=body.full_name,
        institution_name=body.institution_name,
        email=str(body.email),
        password_hash=hash_password(body.password),
    )
    db.add(user)
    try:
        db.flush()
        token = create_auth_session(db, user)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    set_session_cookie(response, token)
    return user


@router.post("/login", response_model=AuthenticatedUser)
@limiter.limit("10/minute")
def login(
    request: Request,
    body: LoginRequest,
    response: Response,
    db: Session = Depends(get_db),
) -> User:
    user = db.scalar(select(User).where(User.email == str(body.email)))
    if not check_password(body.password, user):
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    token = create_auth_session(db, user)
    set_session_cookie(response, token)
    return user


@router.get("/me", response_model=AuthenticatedUser)
def current_account(user: User = Depends(get_current_user)) -> User:
    return user


@router.patch("/profile", response_model=AuthenticatedUser)
def update_profile(
    body: UpdateProfileRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> User:
    user.full_name = body.full_name
    user.institution_name = body.institution_name
    db.commit()
    db.refresh(user)
    return user


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> dict[str, str]:
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if token:
        auth_session = db.get(AuthSession, hash_session_token(token))
        if auth_session is not None:
            db.delete(auth_session)
            db.commit()
    clear_session_cookie(response)
    return {"status": "logged out"}
