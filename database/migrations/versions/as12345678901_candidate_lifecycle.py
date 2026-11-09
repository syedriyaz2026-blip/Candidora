"""Add candidate lifecycle, consent, and offer-to-onboarding bridge records."""

from alembic import op
import sqlalchemy as sa


revision = "as12345678901"
down_revision = "ar12345678901"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("candidate_status", sa.String(40), nullable=False, server_default="REGISTERED"))
        batch.add_column(sa.Column("employee_status", sa.String(30), nullable=False, server_default="NOT_EMPLOYEE"))
        batch.create_index("ix_users_candidate_status", ["candidate_status"], unique=False)
        batch.create_index("ix_users_employee_status", ["employee_status"], unique=False)

    with op.batch_alter_table("applications") as batch:
        batch.add_column(sa.Column("source_type", sa.String(20), nullable=False, server_default="DIRECT"))
        batch.add_column(sa.Column("submitted_by", sa.String(30), nullable=False, server_default="candidate"))
        batch.add_column(sa.Column("current_owner", sa.String(20), nullable=False, server_default="candidate"))
        batch.add_column(sa.Column("candidate_consent", sa.String(20), nullable=False, server_default="NOT_REQUIRED"))
        batch.create_index("ix_applications_current_owner", ["current_owner"], unique=False)
        batch.create_index("ix_applications_source_type", ["source_type"], unique=False)

    with op.batch_alter_table("employees") as batch:
        batch.add_column(sa.Column("source_application_id", sa.String(36), nullable=True))
        batch.add_column(sa.Column("source_offer_id", sa.String(36), nullable=True))
        batch.create_foreign_key(
            "fk_employees_source_application_id", "applications", ["source_application_id"], ["id"], ondelete="SET NULL"
        )
        batch.create_foreign_key(
            "fk_employees_source_offer_id", "application_offers", ["source_offer_id"], ["id"], ondelete="SET NULL"
        )
        batch.create_index("ix_employees_source_application_id", ["source_application_id"], unique=False)
        batch.create_index("ix_employees_source_offer_id", ["source_offer_id"], unique=False)

    op.create_table(
        "candidate_onboarding_cases",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("candidate_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("application_id", sa.String(36), sa.ForeignKey("applications.id", ondelete="CASCADE"), nullable=False),
        sa.Column("offer_id", sa.String(36), sa.ForeignKey("application_offers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("employee_id", sa.String(36), sa.ForeignKey("employees.id", ondelete="SET NULL"), nullable=True),
        sa.Column("status", sa.String(30), nullable=False, server_default="INVITED"),
        sa.Column("required_items", sa.JSON(), nullable=False),
        sa.Column("item_status", sa.JSON(), nullable=False),
        sa.Column("candidate_data", sa.JSON(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(), nullable=True),
        sa.Column("reviewed_by", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("offer_id"),
    )
    op.create_index("ix_onboarding_cases_org_status", "candidate_onboarding_cases", ["organization_id", "status"])
    op.create_index("ix_candidate_onboarding_cases_candidate_user_id", "candidate_onboarding_cases", ["candidate_user_id"])
    op.create_index("ix_candidate_onboarding_cases_application_id", "candidate_onboarding_cases", ["application_id"])
    op.create_index("ix_candidate_onboarding_cases_employee_id", "candidate_onboarding_cases", ["employee_id"])

    op.create_table(
        "candidate_lifecycle_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("actor_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("status", sa.String(40), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("application_id", sa.String(36), sa.ForeignKey("applications.id", ondelete="SET NULL"), nullable=True),
        sa.Column("offer_id", sa.String(36), sa.ForeignKey("application_offers.id", ondelete="SET NULL"), nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
    )
    op.create_index("ix_candidate_lifecycle_user_created", "candidate_lifecycle_events", ["user_id", "created_at"])
    op.create_index("ix_candidate_lifecycle_events_actor_user_id", "candidate_lifecycle_events", ["actor_user_id"])
    op.create_index("ix_candidate_lifecycle_events_application_id", "candidate_lifecycle_events", ["application_id"])
    op.create_index("ix_candidate_lifecycle_events_offer_id", "candidate_lifecycle_events", ["offer_id"])

    op.create_table(
        "candidate_share_consents",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("candidate_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("application_id", sa.String(36), sa.ForeignKey("applications.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_id", sa.String(36), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("target_type", sa.String(20), nullable=False),
        sa.Column("target_id", sa.String(36), nullable=False),
        sa.Column("organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True),
        sa.Column("agency_id", sa.String(36), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=True),
        sa.Column("recruiter_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("resume_id", sa.String(36), sa.ForeignKey("resumes.id", ondelete="SET NULL"), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="GRANTED"),
        sa.Column("scope", sa.JSON(), nullable=False),
        sa.Column("granted_at", sa.DateTime(), nullable=True),
        sa.Column("revoked_at", sa.DateTime(), nullable=True),
        sa.Column("revoked_by", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.UniqueConstraint("candidate_user_id", "application_id", "target_type", "target_id"),
    )
    op.create_index("ix_candidate_share_candidate_status", "candidate_share_consents", ["candidate_user_id", "status"])
    op.create_index("ix_candidate_share_consents_job_id", "candidate_share_consents", ["job_id"])
    op.create_index("ix_candidate_share_consents_organization_id", "candidate_share_consents", ["organization_id"])
    op.create_index("ix_candidate_share_consents_agency_id", "candidate_share_consents", ["agency_id"])
    op.create_index("ix_candidate_share_consents_recruiter_user_id", "candidate_share_consents", ["recruiter_user_id"])
    op.create_index("ix_candidate_share_consents_resume_id", "candidate_share_consents", ["resume_id"])


def downgrade():
    op.drop_table("candidate_share_consents")
    op.drop_table("candidate_lifecycle_events")
    op.drop_table("candidate_onboarding_cases")
    with op.batch_alter_table("employees") as batch:
        batch.drop_constraint("fk_employees_source_offer_id", type_="foreignkey")
        batch.drop_constraint("fk_employees_source_application_id", type_="foreignkey")
        batch.drop_index("ix_employees_source_offer_id")
        batch.drop_index("ix_employees_source_application_id")
        batch.drop_column("source_offer_id")
        batch.drop_column("source_application_id")
    with op.batch_alter_table("applications") as batch:
        batch.drop_index("ix_applications_source_type")
        batch.drop_index("ix_applications_current_owner")
        batch.drop_column("candidate_consent")
        batch.drop_column("current_owner")
        batch.drop_column("submitted_by")
        batch.drop_column("source_type")
    with op.batch_alter_table("users") as batch:
        batch.drop_index("ix_users_employee_status")
        batch.drop_index("ix_users_candidate_status")
        batch.drop_column("employee_status")
        batch.drop_column("candidate_status")
