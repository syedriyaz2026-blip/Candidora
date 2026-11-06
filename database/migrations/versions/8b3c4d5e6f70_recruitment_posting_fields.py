"""Add agency verification details and structured recruitment posting fields."""

import sqlalchemy as sa
from alembic import op

revision = "8b3c4d5e6f70"
down_revision = "7a2b3c4d5e6f"
branch_labels = None
depends_on = None


def upgrade():
    for name, column in [
        ("contact_email", sa.Column("contact_email", sa.String(length=254), nullable=False, server_default="")),
        ("contact_phone", sa.Column("contact_phone", sa.String(length=40), nullable=False, server_default="")),
        ("website", sa.Column("website", sa.String(length=500), nullable=False, server_default="")),
        (
            "verification_info",
            sa.Column("verification_info", sa.JSON(), nullable=False, server_default=sa.text("('{}')")),
        ),
    ]:
        op.add_column("agencies", column)
    for name, column in [
        (
            "lifecycle_status",
            sa.Column("lifecycle_status", sa.String(length=30), nullable=False, server_default="DISCOVERED"),
        ),
        # MySQL rejects defaults on TEXT columns. Add these nullable, backfill
        # existing rows, then enforce the model's non-null contract below.
        ("responsibilities", sa.Column("responsibilities", sa.Text(), nullable=True)),
        ("required_qualifications", sa.Column("required_qualifications", sa.Text(), nullable=True)),
        (
            "mandatory_skills",
            sa.Column("mandatory_skills", sa.JSON(), nullable=False, server_default=sa.text("('[]')")),
        ),
        (
            "preferred_skills",
            sa.Column("preferred_skills", sa.JSON(), nullable=False, server_default=sa.text("('[]')")),
        ),
        ("education", sa.Column("education", sa.Text(), nullable=True)),
        ("certifications", sa.Column("certifications", sa.JSON(), nullable=False, server_default=sa.text("('[]')"))),
        ("application_deadline", sa.Column("application_deadline", sa.DateTime(), nullable=True)),
        ("vacancies", sa.Column("vacancies", sa.Integer(), nullable=True)),
        ("recruiter_contact", sa.Column("recruiter_contact", sa.String(length=254), nullable=False, server_default="")),
    ]:
        op.add_column("jobs", column)
    op.execute(sa.text("UPDATE jobs SET responsibilities = '' WHERE responsibilities IS NULL"))
    op.execute(sa.text("UPDATE jobs SET required_qualifications = '' WHERE required_qualifications IS NULL"))
    op.execute(sa.text("UPDATE jobs SET education = '' WHERE education IS NULL"))
    with op.batch_alter_table("jobs") as batch:
        batch.alter_column("responsibilities", existing_type=sa.Text(), nullable=False)
        batch.alter_column("required_qualifications", existing_type=sa.Text(), nullable=False)
        batch.alter_column("education", existing_type=sa.Text(), nullable=False)
    op.create_index("ix_jobs_lifecycle_status", "jobs", ["lifecycle_status"], unique=False)


def downgrade():
    op.drop_index("ix_jobs_lifecycle_status", table_name="jobs")
    for name in (
        "recruiter_contact",
        "vacancies",
        "application_deadline",
        "certifications",
        "education",
        "preferred_skills",
        "mandatory_skills",
        "required_qualifications",
        "responsibilities",
        "lifecycle_status",
    ):
        op.drop_column("jobs", name)
    for name in ("verification_info", "website", "contact_phone", "contact_email"):
        op.drop_column("agencies", name)
