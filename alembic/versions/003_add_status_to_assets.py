"""add status to assets and lease fields to source_videos

Revision ID: 003
Revises: 002
Create Date: 2026-12-02 00:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# Revision identifiers, used by Alembic.
revision: str = "003"
down_revision: Union[str, None] = "002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add asset lifecycle columns and source_video multi-worker lease columns."""
    op.add_column(
        "assets",
        sa.Column("status", sa.String(length=32), nullable=False, server_default="active"),
    )
    op.create_index(op.f("ix_assets_status"), "assets", ["status"], unique=False)
    op.add_column(
        "assets",
        sa.Column("purged_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.add_column(
        "source_videos",
        sa.Column("reservation_token", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "source_videos",
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "source_videos",
        sa.Column("claimed_run_id", sa.String(length=36), nullable=True),
    )
    op.create_index(
        op.f("ix_source_videos_claimed_run_id"),
        "source_videos",
        ["claimed_run_id"],
        unique=False,
    )


def downgrade() -> None:
    """Remove source_video lease columns and asset lifecycle columns."""
    op.drop_index(op.f("ix_source_videos_claimed_run_id"), table_name="source_videos")
    with op.batch_alter_table("source_videos") as batch_op:
        batch_op.drop_column("claimed_run_id")
        batch_op.drop_column("lease_expires_at")
        batch_op.drop_column("reservation_token")

    op.drop_index(op.f("ix_assets_status"), table_name="assets")
    with op.batch_alter_table("assets") as batch_op:
        batch_op.drop_column("purged_at")
        batch_op.drop_column("status")
