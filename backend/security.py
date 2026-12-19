import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from typing import Optional

import bcrypt
from fastapi import Depends, Header, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from backend.database import get_db, init_db
from backend.models import Admin

SESSION_COOKIE_NAME = "sdv_session"
TOKEN_TTL_SECONDS = 60 * 60 * 24 * 7  # 7 days
_EPHEMERAL_DEV_SECRET = secrets.token_hex(32)


def _get_session_secret() -> str:
    secret = os.environ.get("SESSION_SECRET", "").strip()
    if len(secret) >= 16:
        return secret
    return _EPHEMERAL_DEV_SECRET


def hash_password(password: str) -> str:
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, stored_hash: str) -> tuple[bool, bool]:
    """Verify password. Returns (is_valid, needs_rehash)."""
    if not stored_hash:
        return False, False

    if stored_hash.startswith(("$2a$", "$2b$", "$2y$")):
        try:
            valid = bcrypt.checkpw(plain_password.encode("utf-8"), stored_hash.encode("utf-8"))
            return valid, False
        except Exception:
            return False, False

    # Support legacy passlib sha256_crypt hashes created by older auth.py
    if stored_hash.startswith("$5$"):
        try:
            from passlib.context import CryptContext

            ctx = CryptContext(schemes=["sha256_crypt"], deprecated="auto")
            valid = ctx.verify(plain_password, stored_hash)
            return valid, valid
        except Exception:
            return False, False

    return False, False


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def create_access_token(admin: Admin) -> str:
    payload = {
        "sub": str(admin.id),
        "username": admin.username,
        "role": admin.role or "admin",
        "exp": int(time.time()) + TOKEN_TTL_SECONDS,
    }
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signature = hmac.new(
        _get_session_secret().encode("utf-8"),
        payload_b64.encode("ascii"),
        hashlib.sha256,
    ).digest()
    return f"{payload_b64}.{_b64url_encode(signature)}"


def decode_access_token(token: str) -> Optional[dict]:
    try:
        payload_b64, sig_b64 = token.split(".", 1)
    except ValueError:
        return None

    expected_sig = hmac.new(
        _get_session_secret().encode("utf-8"),
        payload_b64.encode("ascii"),
        hashlib.sha256,
    ).digest()
    if not hmac.compare_digest(_b64url_encode(expected_sig), sig_b64):
        return None

    try:
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception:
        return None

    if payload.get("exp", 0) < int(time.time()):
        return None
    return payload


def extract_token_from_request(request: Request, authorization: Optional[str] = None) -> Optional[str]:
    if authorization and authorization.startswith("Bearer "):
        return authorization.removeprefix("Bearer ").strip()
    header_auth = request.headers.get("authorization")
    if header_auth and header_auth.startswith("Bearer "):
        return header_auth.removeprefix("Bearer ").strip()
    return request.cookies.get(SESSION_COOKIE_NAME)


def set_session_cookie(response: Response, token: str, request: Request) -> None:
    is_https = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=is_https,
        path="/",
        max_age=TOKEN_TTL_SECONDS,
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")


def get_optional_admin_for_page(request: Request) -> Optional[Admin]:
    """Safe helper for HTML page routes; returns None instead of throwing if DB is down or unauthenticated."""
    token = extract_token_from_request(request)
    if not token:
        return None
    payload = decode_access_token(token)
    if not payload or not payload.get("sub"):
        return None

    if not init_db():
        return None

    from backend import database

    if database.SessionLocal is None:
        return None

    db = database.SessionLocal()
    try:
        admin = db.query(Admin).filter(Admin.id == int(payload["sub"])).first()
        if admin:
            db.expunge(admin)
        return admin
    except Exception:
        return None
    finally:
        db.close()


def get_current_admin(
    request: Request,
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
) -> Admin:
    token = extract_token_from_request(request, authorization)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please log in.",
        )

    payload = decode_access_token(token)
    if not payload or not payload.get("sub"):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session. Please log in again.",
        )

    admin = db.query(Admin).filter(Admin.id == int(payload["sub"])).first()
    if not admin:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account no longer exists.",
        )
    return admin


def verify_ingest_access(
    request: Request,
    x_api_key: Optional[str] = Header(default=None),
    authorization: Optional[str] = Header(default=None),
) -> None:
    """Allow alert ingestion via INGEST_API_KEY, valid session cookie/token, or open dev mode."""
    configured_key = os.environ.get("INGEST_API_KEY", "").strip()
    if not configured_key:
        return
    if x_api_key and hmac.compare_digest(x_api_key, configured_key):
        return
    token = extract_token_from_request(request, authorization)
    if token and decode_access_token(token):
        return
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Valid x-api-key header or logged-in session required to ingest alerts.",
    )
