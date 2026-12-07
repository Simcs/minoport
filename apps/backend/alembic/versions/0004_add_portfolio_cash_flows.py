"""add portfolio_cash_flows table for net principal tracking

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-05 11:00:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "portfolio_cash_flows" in inspector.get_table_names():
        return
    op.create_table(
        "portfolio_cash_flows",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("portfolio_id", sa.Integer(), nullable=False),
        sa.Column("flow_date", sa.String(length=10), nullable=False),
        sa.Column("flow_type", sa.String(length=32), nullable=False),
        sa.Column("amount_krw", sa.Numeric(precision=20, scale=4), nullable=False),
        sa.Column("memo", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["portfolio_id"], ["portfolios.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_portfolio_cash_flows_portfolio_id", "portfolio_cash_flows", ["portfolio_id"])
    op.create_index("ix_portfolio_cash_flows_flow_date", "portfolio_cash_flows", ["flow_date"])


def downgrade() -> None:
    op.drop_index("ix_portfolio_cash_flows_flow_date", table_name="portfolio_cash_flows")
    op.drop_index("ix_portfolio_cash_flows_portfolio_id", table_name="portfolio_cash_flows")
    op.drop_table("portfolio_cash_flows")
