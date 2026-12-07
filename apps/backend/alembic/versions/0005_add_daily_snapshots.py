"""add daily_snapshots table for From-To portfolio performance reports

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-07 11:20:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "daily_snapshots" in inspector.get_table_names():
        return
    op.create_table(
        "daily_snapshots",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("snapshot_date", sa.String(length=10), nullable=False),
        sa.Column("portfolio_id", sa.Integer(), nullable=True),
        sa.Column("scope_type", sa.String(length=32), nullable=False),
        sa.Column("portfolio_key_snapshot", sa.String(length=100), nullable=False),
        sa.Column("total_eval_krw", sa.Numeric(precision=20, scale=4), nullable=False),
        sa.Column("cumulative_principal_krw", sa.Numeric(precision=20, scale=4), nullable=False),
        sa.Column("usd_krw_rate", sa.Numeric(precision=20, scale=4), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["portfolio_id"], ["portfolios.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "snapshot_date",
            "scope_type",
            "portfolio_key_snapshot",
            name="uq_daily_snapshot_date_scope_key",
        ),
    )
    op.create_index("ix_daily_snapshots_snapshot_date", "daily_snapshots", ["snapshot_date"])


def downgrade() -> None:
    op.drop_index("ix_daily_snapshots_snapshot_date", table_name="daily_snapshots")
    op.drop_table("daily_snapshots")
