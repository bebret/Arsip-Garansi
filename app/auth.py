import uuid

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import Depends, HTTPException, Request, status
from pydantic import BaseModel

from config import get_settings

settings = get_settings()
hasher = PasswordHasher()

COOKIE_NAME = "access_token"


class CurrentUser(BaseModel):
    id: uuid.UUID
    email: str
    display_name: str


def hash_password(password: str) -> str:
    return hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def create_access_token(user_id: uuid.UUID) -> str:
    import datetime as dt

    now = dt.datetime.now(dt.timezone.utc)
    payload = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + dt.timedelta(minutes=settings.jwt_expire_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def _decode(token: str) -> uuid.UUID | None:
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
        return uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None


def _token_from_request(request: Request) -> str | None:
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        return auth_header.removeprefix("Bearer ").strip()
    return request.cookies.get(COOKIE_NAME)


def _load_user(request: Request) -> CurrentUser | None:
    token = _token_from_request(request)
    if not token:
        return None
    user_id = _decode(token)
    if user_id is None:
        return None
    # Baca baris sendiri lewat RLS: aman, sekaligus memastikan user masih ada.
    from sqlalchemy import select
    from sqlalchemy.orm import Session

    from db import SessionLocal
    from models import users

    with SessionLocal() as session:
        session.info["user_id"] = str(user_id)
        with session.begin():
            row = session.execute(
                select(users.c.id, users.c.email, users.c.display_name).where(users.c.id == user_id)
            ).first()
    if row is None:
        return None
    return CurrentUser(id=row.id, email=row.email, display_name=row.display_name)


def current_user(request: Request) -> CurrentUser:
    user = _load_user(request)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Login diperlukan",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def optional_user(request: Request) -> CurrentUser | None:
    return _load_user(request)


CurrentUserDep = Depends(current_user)
