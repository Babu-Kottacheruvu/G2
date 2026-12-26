"""Auth module: JWT verification and protected-route dependencies."""

from app.modules.auth.dependencies import require_auth
from app.modules.auth.service import AuthService

__all__ = ["AuthService", "require_auth"]
