from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.database import get_db
from backend.models import Admin
from backend.schemas import AuthResponse, LoginRequest, SignupRequest, UserResponse
from backend.security import (
    clear_session_cookie,
    create_access_token,
    get_current_admin,
    hash_password,
    set_session_cookie,
    verify_password,
)

router = APIRouter(tags=["auth"])


def _normalize_username(username: str) -> str:
    return username.strip().lower()


@router.post("/api/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
@router.post("/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED, include_in_schema=False)
def signup(
    request: Request,
    response: Response,
    payload: SignupRequest | None = None,
    username: str | None = Query(default=None),
    password: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    """Create a new admin account, set HttpOnly session cookie, and return a Bearer token."""
    if payload is None:
        if not username or not password:
            raise HTTPException(status_code=400, detail="Username and password are required")
        if len(username.strip()) < 3:
            raise HTTPException(status_code=400, detail="Username must be at least 3 characters")
        if len(password) < 6:
            raise HTTPException(status_code=400, detail="Password must be at least 6 characters")
        clean_username = _normalize_username(username)
        clean_email = None
        clean_full_name = None
        raw_password = password
    else:
        clean_username = _normalize_username(payload.username)
        clean_email = payload.email.strip().lower() if payload.email and payload.email.strip() else None
        clean_full_name = payload.full_name.strip() if payload.full_name and payload.full_name.strip() else None
        raw_password = payload.password

    if db.query(Admin).filter(Admin.username == clean_username).first():
        raise HTTPException(status_code=409, detail="That username is already taken. Please choose another.")

    if clean_email and db.query(Admin).filter(Admin.email == clean_email).first():
        raise HTTPException(status_code=409, detail="That email address is already registered.")

    admin = Admin(
        username=clean_username,
        email=clean_email,
        full_name=clean_full_name,
        password=hash_password(raw_password),
        role="admin",
    )
    db.add(admin)
    try:
        db.commit()
        db.refresh(admin)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="An account with that username or email already exists.")

    token = create_access_token(admin)
    set_session_cookie(response, token, request)
    return AuthResponse(
        message="Account created successfully",
        token=token,
        user=UserResponse.model_validate(admin),
    )


@router.post("/api/login", response_model=AuthResponse)
@router.post("/login", response_model=AuthResponse, include_in_schema=False)
def login(
    request: Request,
    response: Response,
    payload: LoginRequest | None = None,
    username: str | None = Query(default=None),
    password: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    """Authenticate by username or email, set HttpOnly session cookie, and return a Bearer token."""
    identifier = (payload.username if payload else username or "").strip().lower()
    raw_password = payload.password if payload else (password or "")

    if not identifier or not raw_password:
        raise HTTPException(status_code=400, detail="Username/email and password are required.")

    admin = (
        db.query(Admin)
        .filter(or_(Admin.username == identifier, Admin.email == identifier))
        .first()
    )
    if not admin:
        raise HTTPException(status_code=401, detail="Invalid username/email or password.")

    is_valid, needs_rehash = verify_password(raw_password, admin.password)
    if not is_valid:
        raise HTTPException(status_code=401, detail="Invalid username/email or password.")

    # Auto-upgrade legacy sha256_crypt hashes to bcrypt
    if needs_rehash:
        admin.password = hash_password(raw_password)
        db.commit()
        db.refresh(admin)

    token = create_access_token(admin)
    set_session_cookie(response, token, request)
    return AuthResponse(
        message="Login successful",
        token=token,
        user=UserResponse.model_validate(admin),
    )


@router.get("/api/me", response_model=UserResponse)
@router.get("/me", response_model=UserResponse, include_in_schema=False)
def get_me(current_admin: Admin = Depends(get_current_admin)):
    return UserResponse.model_validate(current_admin)


@router.post("/api/logout")
@router.post("/logout", include_in_schema=False)
def logout(response: Response):
    clear_session_cookie(response)
    return {"message": "Logged out successfully"}
