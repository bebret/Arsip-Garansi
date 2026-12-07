import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from auth import (
    COOKIE_NAME,
    CurrentUser,
    create_access_token,
    current_user,
    hash_password,
    verify_password,
)
from config import get_settings
from db import get_raw_session
from ratelimit import client_key, login_limiter
from schemas import LoginIn, MeOut, RegisterIn, RegisterOut, TokenOut

router = APIRouter(prefix="/api/auth", tags=["auth"])
settings = get_settings()


def set_auth_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=settings.jwt_expire_minutes * 60,
        httponly=True,
        secure=settings.secure_cookies,
        samesite="lax",
        path="/",
    )


@router.post("/register", response_model=RegisterOut, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterIn, session: Session = Depends(get_raw_session)):
    try:
        user_id = session.execute(
            text("SELECT fn_register(:email, :hash, :name)"),
            {
                "email": payload.email,
                "hash": hash_password(payload.password),
                "name": payload.display_name,
            },
        ).scalar_one()
    except IntegrityError as exc:
        if getattr(exc.orig, "sqlstate", None) == "23505":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail="Email sudah terdaftar"
            ) from exc
        raise
    return RegisterOut(id=user_id, email=payload.email.lower(), display_name=payload.display_name)


@router.post("/login", response_model=TokenOut)
def login(
    payload: LoginIn,
    request: Request,
    response: Response,
    session: Session = Depends(get_raw_session),
):
    if not login_limiter.allow(client_key(request)):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Terlalu banyak percobaan"
        )
    row = session.execute(
        text("SELECT id, password_hash, display_name FROM fn_login_lookup(:email)"),
        {"email": payload.email},
    ).first()
    if row is None or not verify_password(row.password_hash, payload.password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Email atau password salah"
        )
    token = create_access_token(uuid.UUID(str(row.id)))
    set_auth_cookie(response, token)
    return TokenOut(access_token=token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout():
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(COOKIE_NAME, path="/")
    return response


me_router = APIRouter(tags=["auth"])


@me_router.get("/api/me", response_model=MeOut)
def me(user: CurrentUser = Depends(current_user)):
    return MeOut(id=user.id, email=user.email, display_name=user.display_name)
