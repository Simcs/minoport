"""drop fixed monthly budget and auto schedule columns from portfolios

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-04 21:56:00.000000
"""
from alembic import op
import sqlalchemy as sa


revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

DROP_COLS = (
    "monthly_budget_krw",
    "auto_schedule_enabled",
    "auto_schedule_day",
    "max_single_batch_krw",
)


def upgrade() -> None:
    bind = op.get_bind()
    is_sqlite = bind.dialect.name == "sqlite"
    if is_sqlite:
        op.execute("PRAGMA foreign_keys=OFF")
        op.execute("DROP TABLE IF EXISTS _alembic_tmp_portfolios")

    inspector = sa.inspect(bind)
    existing = {col["name"] for col in inspector.get_columns("portfolios")}
    to_drop = [c for c in DROP_COLS if c in existing]

    if to_drop:
        with op.batch_alter_table("portfolios", schema=None) as batch_op:
            for col in to_drop:
                batch_op.drop_column(col)

    if is_sqlite:
        op.execute("PRAGMA foreign_keys=ON")


def downgrade() -> None:
    bind = op.get_bind()
    is_sqlite = bind.dialect.name == "sqlite"
    if is_sqlite:
        op.execute("PRAGMA foreign_keys=OFF")
        op.execute("DROP TABLE IF EXISTS _alembic_tmp_portfolios")

    with op.batch_alter_table("portfolios", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "max_single_batch_krw",
                sa.Numeric(precision=20, scale=4),
                nullable=True,
            )
        )
        batch_op.add_column(
            sa.Column("auto_schedule_day", sa.Integer(), nullable=True)
        )
        batch_op.add_column(
            sa.Column(
                "auto_schedule_enabled",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )
        batch_op.add_column(
            sa.Column(
                "monthly_budget_krw",
                sa.Numeric(precision=20, scale=4),
                nullable=False,
                server_default="0",
            )
        )

    if is_sqlite:
        op.execute("PRAGMA foreign_keys=ON")
