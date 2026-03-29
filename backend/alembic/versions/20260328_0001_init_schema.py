"""init schema

Revision ID: 20260328_0001
Revises:
Create Date: 2026-03-28 00:00:00

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "20260328_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "comm_calendar",
        sa.Column("calendarday", sa.Date(), nullable=False),
        sa.Column("ifweekend", sa.Integer(), nullable=True),
        sa.Column("ifyearend", sa.Integer(), nullable=True),
        sa.Column("ifmonthend", sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint("calendarday"),
    )

    op.create_table(
        "product_element",
        sa.Column("product_account_name", sa.String(length=255), nullable=False),
        sa.Column("fund_name", sa.String(length=255), nullable=True),
        sa.Column("fund_manager", sa.String(length=255), nullable=True),
        sa.Column("policy_name", sa.String(length=255), nullable=True),
        sa.Column("fund_custodian", sa.String(length=255), nullable=True),
        sa.Column("Investment_manager", sa.String(length=255), nullable=True),
        sa.Column("sales_organization", sa.String(length=255), nullable=True),
        sa.Column("fund_duration", sa.String(length=255), nullable=True),
        sa.Column("open_rules", sa.String(length=2000), nullable=True),
        sa.Column("comment1", sa.String(length=4000), nullable=True),
        sa.Column("comment2", sa.String(length=4000), nullable=True),
        sa.PrimaryKeyConstraint("product_account_name"),
    )

    op.create_table(
        "stock_map",
        sa.Column("stock_id", sa.String(length=64), nullable=False),
        sa.Column("stock_name", sa.String(length=255), nullable=True),
        sa.PrimaryKeyConstraint("stock_id"),
    )

    op.create_table(
        "product_netvalue_custodian",
        sa.Column("product_account_name", sa.String(length=255), nullable=False),
        sa.Column("tradingday", sa.DateTime(), nullable=False),
        sa.Column("product_account_name_cn", sa.String(length=255), nullable=True),
        sa.Column("net_asset", sa.Float(), nullable=True),
        sa.Column("net_value", sa.Float(), nullable=True),
        sa.Column("cum_net_value", sa.Float(), nullable=True),
        sa.PrimaryKeyConstraint("product_account_name", "tradingday"),
    )

    op.create_table(
        "qt_indexquote",
        sa.Column("stock_id", sa.String(length=64), nullable=False),
        sa.Column("tradingday", sa.DateTime(), nullable=False),
        sa.Column("closeprice", sa.Float(), nullable=True),
        sa.Column("ret", sa.Float(), nullable=True),
        sa.PrimaryKeyConstraint("stock_id", "tradingday"),
    )


def downgrade() -> None:
    op.drop_table("qt_indexquote")
    op.drop_table("product_netvalue_custodian")
    op.drop_table("stock_map")
    op.drop_table("product_element")
    op.drop_table("comm_calendar")
