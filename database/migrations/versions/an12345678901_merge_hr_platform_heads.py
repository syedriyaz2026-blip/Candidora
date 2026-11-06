"""Merge HR migration heads and create employee asset records."""

import sqlalchemy as sa
from alembic import op

revision = "an12345678901"
down_revision = ("am12345678901", "b12345678901")
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "employee_assets",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column(
            "organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("employee_id", sa.String(36), sa.ForeignKey("employees.id", ondelete="CASCADE"), nullable=False),
        sa.Column("asset_code", sa.String(80), nullable=False),
        sa.Column("asset_type", sa.String(80), nullable=False),
        sa.Column("description", sa.String(500), nullable=False, server_default=""),
        sa.Column("issued_at", sa.DateTime(), nullable=False),
        sa.Column("returned_at", sa.DateTime(), nullable=True),
        sa.Column("status", sa.String(30), nullable=False, server_default="ISSUED"),
    )
    for name in ("organization_id", "employee_id", "asset_code", "status"):
        op.create_index(f"ix_employee_assets_{name}", "employee_assets", [name])


def downgrade():
    op.drop_table("employee_assets")
