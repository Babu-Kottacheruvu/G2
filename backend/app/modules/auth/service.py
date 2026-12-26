"""Authentication service (token verification via injectable verifier)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from app.common.security import decode_supabase_jwt
from app.config.settings import Settings

JwtVerifier = Callable[[str, Settings], dict[str, Any]]


class AuthService:
    def __init__(self, settings: Settings, verifier: JwtVerifier = decode_supabase_jwt) -> None:
        self._settings = settings
        self._verifier = verifier

    def verify_access_token(self, token: str) -> dict[str, Any]:
        return self._verifier(token, self._settings)
