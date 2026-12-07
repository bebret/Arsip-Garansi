from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from fastapi import Depends
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from auth import CurrentUser, current_user
from config import get_settings

settings = get_settings()

engine = create_engine(settings.database_url, pool_pre_ping=True, future=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, future=True)


@event.listens_for(Session, "after_begin")
def _set_rls_user(session: Session, transaction, connection) -> None:
    """Apply app.user_id in the SAME transaction as the queries.

    Fires for every transaction, so a commit() mid-request cannot leave a pooled
    connection without context (which would silently return 0 rows) and cannot
    leak one user's id into another user's request.
    """
    user_id = session.info.get("user_id")
    if user_id:
        connection.execute(
            text("SELECT set_config('app.user_id', :uid, true)"), {"uid": str(user_id)}
        )


@contextmanager
def _scope(user_id: Any = None) -> Iterator[Session]:
    session = SessionLocal()
    if user_id is not None:
        session.info["user_id"] = str(user_id)
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_raw_session() -> Iterator[Session]:
    """Session tanpa konteks RLS: hanya /healthz, register, dan login."""
    with _scope() as session:
        yield session


def get_db(user: CurrentUser = Depends(current_user)) -> Iterator[Session]:
    """Session milik user login; RLS ditegakkan oleh PostgreSQL."""
    with _scope(user.id) as session:
        yield session


def rls_session(user_id: Any):
    """Jaminan yang sama dengan get_db, dipakai halaman dan scripts."""
    return _scope(user_id)
