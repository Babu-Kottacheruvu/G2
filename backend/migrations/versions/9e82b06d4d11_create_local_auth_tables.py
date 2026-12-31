"""Create provider-neutral authentication tables for local Flask development."""

import sqlalchemy as sa
from alembic import op

revision = "9e82b06d4d11"
down_revision = "8c41d71a9c02"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "auth_accounts",
        sa.Column("identity_id", sa.String(length=64), primary_key=True),
        sa.Column("email", sa.String(length=255), nullable=False, unique=True),
        sa.Column("password_hash", sa.Text(), nullable=True),
        sa.Column("email_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("google_subject", sa.String(length=255), nullable=True, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_auth_accounts_email", "auth_accounts", ["email"], unique=False)

    op.create_table(
        "auth_action_tokens",
        sa.Column("token_digest", sa.String(length=64), primary_key=True),
        sa.Column("identity_id", sa.String(length=64), nullable=False),
        sa.Column("purpose", sa.String(length=20), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("purpose IN ('verify', 'reset')"),
    )
    op.create_index(
        "ix_auth_action_tokens_identity",
        "auth_action_tokens",
        ["identity_id"],
        unique=False,
    )

    op.create_table(
        "auth_sessions",
        sa.Column("session_id", sa.String(length=36), primary_key=True),
        sa.Column("identity_id", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_auth_sessions_identity", "auth_sessions", ["identity_id"], unique=False)

    op.create_table(
        "auth_login_challenges",
        sa.Column("nonce_digest", sa.String(length=64), primary_key=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_auth_login_challenges_expires",
        "auth_login_challenges",
        ["expires_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_auth_login_challenges_expires", table_name="auth_login_challenges")
    op.drop_table("auth_login_challenges")
    op.drop_index("ix_auth_sessions_identity", table_name="auth_sessions")
    op.drop_table("auth_sessions")
    op.drop_index("ix_auth_action_tokens_identity", table_name="auth_action_tokens")
    op.drop_table("auth_action_tokens")
    op.drop_index("ix_auth_accounts_email", table_name="auth_accounts")
    op.drop_table("auth_accounts")
