"""Add employee IT declarations."""

import sqlalchemy as sa
from alembic import op

revision = "ah12345678901"
down_revision = "ag12345678901"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "it_declarations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column(
            "organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("employee_id", sa.String(36), sa.ForeignKey("employees.id", ondelete="CASCADE"), nullable=False),
        sa.Column("financial_year", sa.String(12), nullable=False),
        sa.Column("tax_regime", sa.String(20), nullable=False, server_default="OLD"),
        sa.Column("components", sa.JSON(), nullable=False),
        sa.Column("total_declared", sa.Float(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(30), nullable=False, server_default="DRAFT"),
        sa.Column("review_note", sa.Text(), nullable=False),
        sa.UniqueConstraint("organization_id", "employee_id", "financial_year"),
    )
    op.create_index("ix_it_declarations_organization_id", "it_declarations", ["organization_id"])
    op.create_index("ix_it_declarations_employee_id", "it_declarations", ["employee_id"])
    op.create_index("ix_it_declarations_financial_year", "it_declarations", ["financial_year"])
    op.create_index("ix_it_declarations_status", "it_declarations", ["status"])


def downgrade():
    op.drop_table("it_declarations")
