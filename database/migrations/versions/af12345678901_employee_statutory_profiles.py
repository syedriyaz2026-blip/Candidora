"""Add employee statutory PF/ESI profiles."""

import sqlalchemy as sa
from alembic import op

revision = "af12345678901"
down_revision = "ae12345678901"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "employee_statutory_profiles",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column(
            "organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("employee_id", sa.String(36), sa.ForeignKey("employees.id", ondelete="CASCADE"), nullable=False),
        sa.Column("uan", sa.String(30), nullable=False),
        sa.Column("pf_number", sa.String(40), nullable=False),
        sa.Column("esi_number", sa.String(40), nullable=False),
        sa.Column("pf_eligible", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.UniqueConstraint("organization_id", "employee_id"),
    )
    op.create_index(
        "ix_employee_statutory_profiles_organization_id", "employee_statutory_profiles", ["organization_id"]
    )
    op.create_index("ix_employee_statutory_profiles_employee_id", "employee_statutory_profiles", ["employee_id"])
    op.create_index("ix_employee_statutory_profiles_active", "employee_statutory_profiles", ["active"])


def downgrade():
    op.drop_table("employee_statutory_profiles")
