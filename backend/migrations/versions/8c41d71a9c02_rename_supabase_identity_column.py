"""Rename the local development user identifier to provider-neutral identity_id."""

from alembic import op
import sqlalchemy as sa

revision = "8c41d71a9c02"
down_revision = "2fda34db980b"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch_op:
        batch_op.alter_column(
            "supabase_uid",
            new_column_name="identity_id",
            existing_type=sa.String(length=64),
            existing_nullable=False,
        )


def downgrade() -> None:
    with op.batch_alter_table("users") as batch_op:
        batch_op.alter_column(
            "identity_id",
            new_column_name="supabase_uid",
            existing_type=sa.String(length=64),
            existing_nullable=False,
        )
