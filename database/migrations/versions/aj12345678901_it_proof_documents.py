"""Add local IT declaration proof documents."""

import sqlalchemy as sa
from alembic import op

revision = "aj12345678901"
down_revision = "ai12345678901"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "it_proof_documents",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column(
            "organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "declaration_id", sa.String(36), sa.ForeignKey("it_declarations.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("employee_id", sa.String(36), sa.ForeignKey("employees.id", ondelete="CASCADE"), nullable=False),
        sa.Column("component", sa.String(100), nullable=False),
        sa.Column("file_name", sa.String(255), nullable=False),
        sa.Column("content_base64", sa.Text(), nullable=False),
        sa.Column("vouched_amount", sa.Float(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(30), nullable=False, server_default="SUBMITTED"),
        sa.Column("review_note", sa.Text(), nullable=False, server_default=""),
    )
    op.create_index("ix_it_proof_documents_organization_id", "it_proof_documents", ["organization_id"])
    op.create_index("ix_it_proof_documents_declaration_id", "it_proof_documents", ["declaration_id"])
    op.create_index("ix_it_proof_documents_employee_id", "it_proof_documents", ["employee_id"])
    op.create_index("ix_it_proof_documents_status", "it_proof_documents", ["status"])


def downgrade():
    op.drop_table("it_proof_documents")
