"""Data access layer for users."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, scoped_session

from app.extensions.database import db
from app.modules.users.models import User


class UserRepository:
    """Repository operating on an injectable SQLAlchemy session."""

    def __init__(self, session: Session | scoped_session[Any] | None = None) -> None:
        self._session: Session | scoped_session[Any] = (
            session if session is not None else db.session
        )

    def get_by_identity_id(self, identity_id: str) -> User | None:
        stmt = select(User).where(User.identity_id == identity_id)
        return self._session.execute(stmt).scalar_one_or_none()

    def get_by_email(self, email: str) -> User | None:
        stmt = select(User).where(func.lower(User.email) == email.lower())
        return self._session.execute(stmt).scalar_one_or_none()

    def add(self, user: User) -> User:
        self._session.add(user)
        self._session.commit()
        self._session.refresh(user)
        return user

    def save(self, user: User) -> User:
        self._session.add(user)
        self._session.commit()
        self._session.refresh(user)
        return user
