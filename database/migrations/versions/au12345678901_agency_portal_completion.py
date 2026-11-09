"""Complete the agency sourcing, consent, submission and placement lifecycle."""

import sqlalchemy as sa
from alembic import op

revision = "au12345678901"
down_revision = "at12345678901"
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    def columns(table):
        return {item["name"] for item in inspector.get_columns(table)}

    if "scope_type" not in columns("agency_members"):
        with op.batch_alter_table("agency_members") as batch:
            batch.add_column(sa.Column("scope_type", sa.String(length=30), nullable=False, server_default="AGENCY"))
            batch.add_column(sa.Column("scope_ids", sa.JSON(), nullable=True))

    if "visibility" not in columns("recruitment_stages"):
        with op.batch_alter_table("recruitment_stages") as batch:
            batch.add_column(sa.Column("visibility", sa.String(length=30), nullable=False, server_default="COMPANY"))

    if "consent_types" not in columns("candidate_share_consents"):
        with op.batch_alter_table("candidate_share_consents") as batch:
            batch.add_column(sa.Column("consent_types", sa.JSON(), nullable=True))
            batch.add_column(sa.Column("consent_method", sa.String(length=40), nullable=False, server_default="candidate_portal"))
            batch.add_column(sa.Column("consent_version", sa.String(length=30), nullable=False, server_default="v1"))
            batch.add_column(sa.Column("expires_at", sa.DateTime(), nullable=True))
            batch.create_index("ix_candidate_share_consents_expires_at", ["expires_at"], unique=False)

    contract_columns = columns("client_contracts")
    with op.batch_alter_table("client_contracts") as batch:
        if "contract_number" not in contract_columns:
            batch.add_column(sa.Column("contract_number", sa.String(length=80), nullable=False, server_default=""))
        if "fee_type" not in contract_columns:
            batch.add_column(sa.Column("fee_type", sa.String(length=30), nullable=False, server_default="PERCENTAGE"))
        if "fee_percentage" not in contract_columns:
            batch.add_column(sa.Column("fee_percentage", sa.Float(), nullable=True))
        if "fixed_placement_fee" not in contract_columns:
            batch.add_column(sa.Column("fixed_placement_fee", sa.Float(), nullable=True))
        if "replacement_period_days" not in contract_columns:
            batch.add_column(sa.Column("replacement_period_days", sa.Integer(), nullable=False, server_default="90"))
        if "payment_terms" not in contract_columns:
            batch.add_column(sa.Column("payment_terms", sa.String(length=120), nullable=False, server_default="30 days"))
        if "candidate_ownership_days" not in contract_columns:
            batch.add_column(sa.Column("candidate_ownership_days", sa.Integer(), nullable=False, server_default="180"))
        if "submission_limit" not in contract_columns:
            batch.add_column(sa.Column("submission_limit", sa.Integer(), nullable=True))
        if "covered_industries" not in contract_columns:
            batch.add_column(sa.Column("covered_industries", sa.JSON(), nullable=True))
        if "covered_locations" not in contract_columns:
            batch.add_column(sa.Column("covered_locations", sa.JSON(), nullable=True))
        if "covered_job_types" not in contract_columns:
            batch.add_column(sa.Column("covered_job_types", sa.JSON(), nullable=True))
        if "confidentiality_terms" not in contract_columns:
            batch.add_column(sa.Column("confidentiality_terms", sa.Text(), nullable=False))
        if "data_processing_terms" not in contract_columns:
            batch.add_column(sa.Column("data_processing_terms", sa.Text(), nullable=False))
        if "contact_persons" not in contract_columns:
            batch.add_column(sa.Column("contact_persons", sa.JSON(), nullable=True))
        if "approval_history" not in contract_columns:
            batch.add_column(sa.Column("approval_history", sa.JSON(), nullable=True))

    op.create_table(
        "agency_candidates",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("agency_id", sa.String(36), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("candidate_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("recruiter_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("source_type", sa.String(40), nullable=False, server_default="REFERRAL"),
        sa.Column("source_detail", sa.String(500), nullable=False, server_default=""),
        sa.Column("stage", sa.String(40), nullable=False, server_default="PROSPECT"),
        sa.Column("interest_status", sa.String(30), nullable=False, server_default="UNKNOWN"),
        sa.Column("consent_status", sa.String(30), nullable=False, server_default="NOT_REQUESTED"),
        sa.Column("discovered_at", sa.DateTime(), nullable=False),
        sa.Column("contacted_at", sa.DateTime(), nullable=True),
        sa.Column("contact_method", sa.String(40), nullable=False, server_default="PLATFORM"),
        sa.Column("jobs_discussed", sa.JSON(), nullable=True),
        sa.Column("resume_id", sa.String(36), sa.ForeignKey("resumes.id", ondelete="SET NULL"), nullable=True),
        sa.Column("skills", sa.JSON(), nullable=True),
        sa.Column("availability", sa.String(120), nullable=False, server_default=""),
        sa.Column("salary_expectation", sa.Float(), nullable=True),
        sa.Column("notice_period", sa.String(80), nullable=False, server_default=""),
        sa.Column("location", sa.String(160), nullable=False, server_default=""),
        sa.Column("work_authorization", sa.String(120), nullable=False, server_default=""),
        sa.Column("communication_history", sa.JSON(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.UniqueConstraint("agency_id", "candidate_user_id"),
    )
    op.create_index("ix_agency_candidates_agency_id", "agency_candidates", ["agency_id"], unique=False)
    op.create_index("ix_agency_candidates_candidate_user_id", "agency_candidates", ["candidate_user_id"], unique=False)
    op.create_index("ix_agency_candidates_recruiter_user_id", "agency_candidates", ["recruiter_user_id"], unique=False)
    op.create_index("ix_agency_candidates_stage", "agency_candidates", ["stage"], unique=False)

    op.create_table(
        "agency_consent_requests",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("agency_id", sa.String(36), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("recruiter_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("candidate_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("company_organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_id", sa.String(36), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role_id", sa.String(36), sa.ForeignKey("job_roles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("resume_id", sa.String(36), sa.ForeignKey("resumes.id", ondelete="SET NULL"), nullable=True),
        sa.Column("status", sa.String(30), nullable=False, server_default="REQUESTED"),
        sa.Column("requested_message", sa.Text(), nullable=False),
        sa.Column("response_note", sa.Text(), nullable=False),
        sa.Column("consent_types", sa.JSON(), nullable=True),
        sa.Column("scope", sa.JSON(), nullable=True),
        sa.Column("consent_id", sa.String(36), sa.ForeignKey("candidate_share_consents.id", ondelete="SET NULL"), nullable=True),
        sa.Column("responded_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_agency_consent_requests_agency_id", "agency_consent_requests", ["agency_id"], unique=False)
    op.create_index("ix_agency_consent_requests_candidate_user_id", "agency_consent_requests", ["candidate_user_id"], unique=False)
    op.create_index("ix_agency_consent_requests_status", "agency_consent_requests", ["status"], unique=False)

    op.create_table(
        "agency_candidate_submissions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("application_id", sa.String(36), sa.ForeignKey("applications.id", ondelete="CASCADE"), nullable=False),
        sa.Column("candidate_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("agency_id", sa.String(36), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("recruiter_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("company_organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_id", sa.String(36), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("resume_id", sa.String(36), sa.ForeignKey("resumes.id", ondelete="SET NULL"), nullable=True),
        sa.Column("consent_id", sa.String(36), sa.ForeignKey("candidate_share_consents.id", ondelete="SET NULL"), nullable=True),
        sa.Column("candidate_summary", sa.Text(), nullable=False),
        sa.Column("salary_expectation", sa.Float(), nullable=True),
        sa.Column("notice_period", sa.String(80), nullable=False, server_default=""),
        sa.Column("availability", sa.String(120), nullable=False, server_default=""),
        sa.Column("recruiter_notes", sa.Text(), nullable=False),
        sa.Column("company_visibility", sa.JSON(), nullable=True),
        sa.Column("fee_terms", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(40), nullable=False, server_default="SUBMITTED"),
        sa.Column("duplicate_status", sa.String(40), nullable=False, server_default="NEW_CANDIDATE"),
        sa.Column("duplicate_note", sa.Text(), nullable=False),
        sa.Column("submitted_at", sa.DateTime(), nullable=True),
        sa.Column("company_received_at", sa.DateTime(), nullable=True),
        sa.Column("company_decision_at", sa.DateTime(), nullable=True),
        sa.Column("handover_state", sa.String(40), nullable=False, server_default="CANDIDATE_SUBMITTED"),
        sa.UniqueConstraint("application_id"),
    )
    op.create_index("ix_agency_candidate_submissions_application_id", "agency_candidate_submissions", ["application_id"], unique=False)
    op.create_index("ix_agency_candidate_submissions_agency_id", "agency_candidate_submissions", ["agency_id"], unique=False)
    op.create_index("ix_agency_candidate_submissions_status", "agency_candidate_submissions", ["status"], unique=False)

    op.create_table(
        "agency_placements",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("submission_id", sa.String(36), sa.ForeignKey("agency_candidate_submissions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("agency_id", sa.String(36), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("company_organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("candidate_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_id", sa.String(36), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(40), nullable=False, server_default="HANDOVER_PENDING"),
        sa.Column("joining_date", sa.DateTime(), nullable=True),
        sa.Column("placement_confirmed_at", sa.DateTime(), nullable=True),
        sa.Column("replacement_period_days", sa.Integer(), nullable=False, server_default="90"),
        sa.Column("replacement_period_end", sa.DateTime(), nullable=True),
        sa.Column("fee_status", sa.String(30), nullable=False, server_default="NOT_ELIGIBLE"),
        sa.Column("fee_amount", sa.Float(), nullable=True),
        sa.Column("fee_currency", sa.String(3), nullable=False, server_default="INR"),
        sa.Column("invoice_status", sa.String(30), nullable=False, server_default="NOT_INVOICED"),
        sa.Column("dispute_status", sa.String(30), nullable=False, server_default="NONE"),
        sa.Column("dispute_note", sa.Text(), nullable=False),
        sa.Column("credit_amount", sa.Float(), nullable=True),
        sa.Column("handover_checklist", sa.JSON(), nullable=True),
        sa.UniqueConstraint("submission_id"),
    )
    op.create_index("ix_agency_placements_submission_id", "agency_placements", ["submission_id"], unique=False)
    op.create_index("ix_agency_placements_agency_id", "agency_placements", ["agency_id"], unique=False)
    op.create_index("ix_agency_placements_status", "agency_placements", ["status"], unique=False)


def downgrade():
    op.drop_table("agency_placements")
    op.drop_table("agency_candidate_submissions")
    op.drop_table("agency_consent_requests")
    op.drop_table("agency_candidates")
    with op.batch_alter_table("client_contracts") as batch:
        for name in (
            "approval_history",
            "contact_persons",
            "data_processing_terms",
            "confidentiality_terms",
            "covered_job_types",
            "covered_locations",
            "covered_industries",
            "submission_limit",
            "candidate_ownership_days",
            "payment_terms",
            "replacement_period_days",
            "fixed_placement_fee",
            "fee_percentage",
            "fee_type",
            "contract_number",
        ):
            batch.drop_column(name)
    with op.batch_alter_table("candidate_share_consents") as batch:
        batch.drop_index("ix_candidate_share_consents_expires_at")
        for name in ("expires_at", "consent_version", "consent_method", "consent_types"):
            batch.drop_column(name)
    with op.batch_alter_table("recruitment_stages") as batch:
        batch.drop_column("visibility")
    with op.batch_alter_table("agency_members") as batch:
        batch.drop_column("scope_ids")
        batch.drop_column("scope_type")
