"""Google and password authentication with database-backed application identities."""

from __future__ import annotations

import hashlib
import secrets
import smtplib
import ssl
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from typing import Any
from uuid import uuid4

from sqlalchemy import delete, select, update
from werkzeug.security import check_password_hash, generate_password_hash

from app.common.errors import (
    ConflictError,
    ExternalServiceError,
    UnauthorizedError,
    ValidationError,
)
from app.common.security import (
    create_access_token,
    decode_access_token,
    decode_google_id_token,
)
from app.config.settings import Settings
from app.extensions.database import db
from app.modules.auth.models import (
    AuthAccount,
    AuthActionToken,
    AuthLoginChallenge,
    AuthSession,
)
from app.modules.users.models import UserIdentity
from app.modules.users.service import UserService


class AuthService:
    def __init__(self, settings: Settings, users: UserService) -> None:
        self._settings = settings
        self._users = users

    def verify_access_token(self, token: str) -> dict[str, Any]:
        claims = decode_access_token(token, self._settings)
        session_id = claims.get("jti")
        session = db.session.get(AuthSession, session_id) if isinstance(session_id, str) else None
        if session is None or session.revoked_at is not None:
            raise UnauthorizedError("Session is no longer active", code="session_revoked")
        expires_at = session.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        if expires_at <= datetime.now(UTC):
            raise UnauthorizedError("Session has expired", code="token_expired")
        return claims

    @staticmethod
    def logout(session_id: str) -> None:
        session = db.session.get(AuthSession, session_id)
        if session is not None and session.revoked_at is None:
            session.revoked_at = datetime.now(UTC)
            db.session.commit()

    def register_password(self, full_name: str, email: str, password: str) -> None:
        email = self._normalize_email(email)
        if not full_name.strip():
            raise ValidationError("Full name is required")
        self._validate_password(password)
        if self._account_by_email(email) is not None:
            raise ConflictError("An account already exists for this email", code="account_exists")
        if self._existing_identity_id(email) is not None:
            raise ConflictError(
                "An account already exists for this email; use Google sign-in or password recovery",
                code="account_exists",
            )

        identity = self._resolve_identity(
            {
                "sub": str(uuid4()),
                "email": email,
                "user_metadata": {"full_name": full_name.strip()[:255]},
            }
        )
        account = AuthAccount(
            identity_id=identity.identity_id,
            email=email,
            password_hash=generate_password_hash(password),
            email_verified=False,
            created_at=datetime.now(UTC),
        )
        db.session.add(account)
        db.session.commit()
        self._send_action_email(account, "verify")

    def password_login(self, email: str, password: str) -> dict[str, object]:
        account = self._account_by_email(self._normalize_email(email))
        if (
            account is None
            or account.password_hash is None
            or not check_password_hash(account.password_hash, password)
        ):
            raise UnauthorizedError("Email or password is incorrect", code="invalid_credentials")
        if not account.email_verified:
            raise UnauthorizedError(
                "Verify your email address before signing in", code="email_unverified"
            )
        return self._create_session(account.identity_id, account.email)

    def create_google_challenge(self) -> str:
        nonce = secrets.token_urlsafe(32)
        now = datetime.now(UTC)
        db.session.execute(
            delete(AuthLoginChallenge).where(AuthLoginChallenge.expires_at <= now)
        )
        db.session.add(
            AuthLoginChallenge(
                nonce_digest=hashlib.sha256(nonce.encode("utf-8")).hexdigest(),
                expires_at=now + timedelta(minutes=5),
                created_at=now,
            )
        )
        db.session.commit()
        return nonce

    def google_login(self, credential: str, nonce: str) -> dict[str, object]:
        claims = decode_google_id_token(credential, self._settings)
        if not secrets.compare_digest(str(claims.get("nonce", "")), nonce):
            raise UnauthorizedError(
                "Google sign-in challenge is invalid", code="invalid_google_nonce"
            )
        nonce_digest = hashlib.sha256(nonce.encode("utf-8")).hexdigest()
        now = datetime.now(UTC)
        result = db.session.execute(
            update(AuthLoginChallenge)
            .where(
                AuthLoginChallenge.nonce_digest == nonce_digest,
                AuthLoginChallenge.expires_at > now,
                AuthLoginChallenge.consumed_at.is_(None),
            )
            .values(consumed_at=now)
        )
        if result.rowcount != 1:
            db.session.rollback()
            raise UnauthorizedError(
                "Google sign-in challenge is invalid or expired",
                code="invalid_google_nonce",
            )
        email = self._normalize_email(str(claims["email"]))
        google_subject = str(claims["sub"])
        account = db.session.execute(
            select(AuthAccount).where(AuthAccount.google_subject == google_subject)
        ).scalar_one_or_none()

        if account is None:
            existing = self._account_by_email(email)
            identity_id = existing.identity_id if existing else self._existing_identity_id(email)
            identity_claims = {
                "sub": identity_id or str(uuid4()),
                "email": email,
                "user_metadata": {"full_name": claims.get("name", "")},
            }
            identity = self._resolve_identity(identity_claims)
            if existing is None:
                account = AuthAccount(
                    identity_id=identity.identity_id,
                    email=email,
                    email_verified=True,
                    google_subject=google_subject,
                    created_at=datetime.now(UTC),
                )
                db.session.add(account)
            elif existing.google_subject not in (None, google_subject):
                raise ConflictError(
                    "This email is already connected to another Google account",
                    code="identity_conflict",
                )
            else:
                existing.google_subject = google_subject
                existing.email_verified = True
                account = existing
            db.session.commit()
        else:
            if account.email != email:
                account.email = email
                db.session.commit()

        return self._create_session(account.identity_id, account.email)

    def verify_email(self, token: str) -> None:
        identity_id = self._consume_action(token, "verify")
        account = self._account_by_identity(identity_id)
        if account is None:
            raise UnauthorizedError(
                "Verification link is invalid or expired", code="invalid_action_token"
            )
        account.email_verified = True
        db.session.commit()

    def request_password_reset(self, email: str) -> None:
        email = self._normalize_email(email)
        account = self._account_by_email(email)
        if account is None:
            identity_id = self._existing_identity_id(email)
            if identity_id is None:
                return
            account = AuthAccount(
                identity_id=identity_id,
                email=email,
                email_verified=False,
                created_at=datetime.now(UTC),
            )
            db.session.add(account)
            db.session.commit()
        self._send_action_email(account, "reset")

    def resend_verification(self, email: str) -> None:
        account = self._account_by_email(self._normalize_email(email))
        if account is not None and not account.email_verified:
            self._send_action_email(account, "verify")

    def reset_password(self, token: str, password: str) -> None:
        self._validate_password(password)
        identity_id = self._consume_action(token, "reset")
        account = self._account_by_identity(identity_id)
        if account is None:
            raise UnauthorizedError("Reset link is invalid or expired", code="invalid_action_token")
        account.password_hash = generate_password_hash(password)
        account.email_verified = True
        db.session.execute(
            update(AuthSession)
            .where(
                AuthSession.identity_id == identity_id,
                AuthSession.revoked_at.is_(None),
            )
            .values(revoked_at=datetime.now(UTC))
        )
        db.session.commit()

    def _create_session(self, identity_id: str, email: str) -> dict[str, object]:
        claims = {"sub": identity_id, "email": email}
        identity = self._resolve_identity(claims)
        now = datetime.now(UTC)
        session_id = str(uuid4())
        db.session.add(
            AuthSession(
                session_id=session_id,
                identity_id=identity.identity_id,
                expires_at=now + timedelta(hours=12),
                created_at=now,
            )
        )
        db.session.commit()
        return {
            "access_token": create_access_token(
                identity.identity_id,
                identity.email,
                identity.full_name,
                session_id,
                self._settings,
            ),
            "token_type": "Bearer",
            "expires_in": 43200,
            "user": identity.to_dict(),
        }

    def _resolve_identity(self, claims: dict[str, Any]) -> UserIdentity:
        return self._users.get_or_create_from_claims(claims)

    def _existing_identity_id(self, email: str) -> str | None:
        return self._users.find_identity_id_by_email(email)

    @staticmethod
    def _normalize_email(email: str) -> str:
        normalized = email.strip().lower()
        if len(normalized) > 255 or "@" not in normalized:
            raise ValidationError("Enter a valid email address")
        return normalized

    @staticmethod
    def _validate_password(password: str) -> None:
        if (
            len(password) < 8
            or len(password) > 256
            or not any(c.isalpha() for c in password)
            or not any(c.isdigit() for c in password)
        ):
            raise ValidationError(
                "Password must contain 8-256 characters, a letter, and a number"
            )

    def _send_action_email(self, account: AuthAccount, purpose: str) -> None:
        settings = self._settings
        if not (
            settings.email_smtp_host
            and settings.email_from_address
            and settings.email_smtp_username
            and settings.email_smtp_password
        ):
            raise ExternalServiceError(
                "Email delivery is not configured; set the SMTP settings to use password accounts",
                code="email_not_configured",
            )

        raw_token = secrets.token_urlsafe(32)
        token_digest = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        now = datetime.now(UTC)
        db.session.execute(
            update(AuthActionToken)
            .where(
                AuthActionToken.identity_id == account.identity_id,
                AuthActionToken.purpose == purpose,
                AuthActionToken.consumed_at.is_(None),
            )
            .values(consumed_at=now)
        )
        db.session.add(
            AuthActionToken(
                token_digest=token_digest,
                identity_id=account.identity_id,
                purpose=purpose,
                expires_at=now + timedelta(minutes=30 if purpose == "verify" else 60),
                created_at=now,
            )
        )
        db.session.commit()

        action = "verify-email" if purpose == "verify" else "reset-password"
        link = f"{settings.frontend_base_url.rstrip('/')}/{action}?token={raw_token}"
        message = EmailMessage()
        message["Subject"] = (
            "Verify your Group2 Academy AI email"
            if purpose == "verify"
            else "Reset your Group2 Academy AI password"
        )
        message["From"] = settings.email_from_address
        message["To"] = account.email
        message.set_content(
            "Use this one-time link within "
            f"{'30 minutes' if purpose == 'verify' else '60 minutes'}:\n\n{link}\n"
        )
        try:
            with smtplib.SMTP(
                settings.email_smtp_host, settings.email_smtp_port, timeout=10
            ) as smtp:
                if settings.email_use_tls:
                    smtp.starttls(context=ssl.create_default_context())
                smtp.login(settings.email_smtp_username, settings.email_smtp_password)
                smtp.send_message(message)
        except (OSError, smtplib.SMTPException) as exc:
            raise ExternalServiceError("Unable to deliver the authentication email") from exc

    def _consume_action(self, raw_token: str, purpose: str) -> str:
        digest = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
        now = datetime.now(UTC)
        result = db.session.execute(
            update(AuthActionToken)
            .where(
                AuthActionToken.token_digest == digest,
                AuthActionToken.purpose == purpose,
                AuthActionToken.consumed_at.is_(None),
                AuthActionToken.expires_at > now,
            )
            .values(consumed_at=now)
        )
        if result.rowcount != 1:
            db.session.rollback()
            raise UnauthorizedError(
                "Link is invalid, expired, or already used", code="invalid_action_token"
            )
        token = db.session.get(AuthActionToken, digest)
        if token is None:
            db.session.rollback()
            raise UnauthorizedError(
                "Link is invalid, expired, or already used", code="invalid_action_token"
            )
        return token.identity_id

    @staticmethod
    def _account_by_email(email: str) -> AuthAccount | None:
        return db.session.execute(
            select(AuthAccount).where(AuthAccount.email == email)
        ).scalar_one_or_none()

    @staticmethod
    def _account_by_identity(identity_id: str) -> AuthAccount | None:
        return db.session.get(AuthAccount, identity_id)
