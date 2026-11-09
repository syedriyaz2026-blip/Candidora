"""Align late agency, candidate, governance, and usage indexes with the ORM."""

import sqlalchemy as sa
from alembic import op

revision = "ay12345678901"
down_revision = "ax12345678901"
branch_labels = None
depends_on = None


JSON_LIST_COLUMNS = {
    "agency_candidates": ("jobs_discussed", "skills", "communication_history"),
    "agency_members": ("scope_ids",),
    "client_contracts": ("covered_industries", "covered_locations", "covered_job_types", "contact_persons", "approval_history"),
}
JSON_OBJECT_COLUMNS = {
    "agency_candidate_submissions": ("company_visibility", "fee_terms"),
    "agency_consent_requests": ("scope", "consent_types"),
    "agency_placements": ("handover_checklist",),
    "candidate_share_consents": ("consent_types",),
}


INDEXES = (
    ("ix_agency_candidate_submissions_candidate_user_id", "agency_candidate_submissions", ("candidate_user_id",)),
    ("ix_agency_candidate_submissions_company_organization_id", "agency_candidate_submissions", ("company_organization_id",)),
    ("ix_agency_candidate_submissions_created_at", "agency_candidate_submissions", ("created_at",)),
    ("ix_agency_candidate_submissions_handover_state", "agency_candidate_submissions", ("handover_state",)),
    ("ix_agency_candidate_submissions_job_id", "agency_candidate_submissions", ("job_id",)),
    ("ix_agency_candidate_submissions_recruiter_user_id", "agency_candidate_submissions", ("recruiter_user_id",)),
    ("ix_agency_candidate_submissions_resume_id", "agency_candidate_submissions", ("resume_id",)),
    ("ix_agency_candidate_submissions_submitted_at", "agency_candidate_submissions", ("submitted_at",)),
    ("ix_agency_submissions_agency_status", "agency_candidate_submissions", ("agency_id", "status")),
    ("ix_agency_candidates_agency_stage", "agency_candidates", ("agency_id", "stage")),
    ("ix_agency_candidates_created_at", "agency_candidates", ("created_at",)),
    ("ix_agency_candidates_resume_id", "agency_candidates", ("resume_id",)),
    ("ix_agency_consent_requests_candidate_status", "agency_consent_requests", ("candidate_user_id", "status")),
    ("ix_agency_consent_requests_company_organization_id", "agency_consent_requests", ("company_organization_id",)),
    ("ix_agency_consent_requests_created_at", "agency_consent_requests", ("created_at",)),
    ("ix_agency_consent_requests_job_id", "agency_consent_requests", ("job_id",)),
    ("ix_agency_consent_requests_recruiter_user_id", "agency_consent_requests", ("recruiter_user_id",)),
    ("ix_agency_consent_requests_resume_id", "agency_consent_requests", ("resume_id",)),
    ("ix_agency_consent_requests_role_id", "agency_consent_requests", ("role_id",)),
    ("ix_agency_placements_agency_status", "agency_placements", ("agency_id", "status")),
    ("ix_agency_placements_candidate_user_id", "agency_placements", ("candidate_user_id",)),
    ("ix_agency_placements_company_organization_id", "agency_placements", ("company_organization_id",)),
    ("ix_agency_placements_created_at", "agency_placements", ("created_at",)),
    ("ix_agency_placements_fee_status", "agency_placements", ("fee_status",)),
    ("ix_agency_placements_job_id", "agency_placements", ("job_id",)),
    ("ix_agency_placements_replacement_period_end", "agency_placements", ("replacement_period_end",)),
    ("ix_candidate_lifecycle_events_created_at", "candidate_lifecycle_events", ("created_at",)),
    ("ix_candidate_lifecycle_events_status", "candidate_lifecycle_events", ("status",)),
    ("ix_candidate_lifecycle_events_user_id", "candidate_lifecycle_events", ("user_id",)),
    ("ix_candidate_onboarding_cases_created_at", "candidate_onboarding_cases", ("created_at",)),
    ("ix_candidate_onboarding_cases_offer_id", "candidate_onboarding_cases", ("offer_id",)),
    ("ix_candidate_onboarding_cases_organization_id", "candidate_onboarding_cases", ("organization_id",)),
    ("ix_candidate_onboarding_cases_status", "candidate_onboarding_cases", ("status",)),
    ("ix_candidate_onboarding_item_reviews_created_at", "candidate_onboarding_item_reviews", ("created_at",)),
    ("ix_candidate_share_consents_application_id", "candidate_share_consents", ("application_id",)),
    ("ix_candidate_share_consents_candidate_user_id", "candidate_share_consents", ("candidate_user_id",)),
    ("ix_candidate_share_consents_created_at", "candidate_share_consents", ("created_at",)),
    ("ix_candidate_share_consents_status", "candidate_share_consents", ("status",)),
    ("ix_message_relationship_controls_created_at", "message_relationship_controls", ("created_at",)),
    ("ix_security_event_resolutions_created_at", "security_event_resolutions", ("created_at",)),
    ("ix_security_events_created_at", "security_events", ("created_at",)),
    ("ix_security_events_organization_id", "security_events", ("organization_id",)),
    ("ix_security_events_resolution_status", "security_events", ("resolution_status",)),
    ("ix_security_events_severity", "security_events", ("severity",)),
    ("ix_usage_events_created_at", "usage_events", ("created_at",)),
)


def _set_json_defaults():
    for table, columns in JSON_LIST_COLUMNS.items():
        for column in columns:
            op.execute(sa.text(f"UPDATE {table} SET {column} = '[]' WHERE {column} IS NULL"))
    for table, columns in JSON_OBJECT_COLUMNS.items():
        for column in columns:
            op.execute(sa.text(f"UPDATE {table} SET {column} = '{{}}' WHERE {column} IS NULL"))


def _drop_index_if_exists(name, table):
    """Keep downgrade safe when a prior repair already removed an index."""
    bind = op.get_bind()
    existing = {index["name"] for index in sa.inspect(bind).get_indexes(table)}
    if name in existing:
        try:
            op.drop_index(name, table_name=table)
        except sa.exc.OperationalError as error:
            # MySQL refuses to drop an index that is currently backing a
            # foreign key.  Such an index is part of the earlier schema and
            # must remain in place during this alignment downgrade.
            if not getattr(error.orig, "args", ()) or error.orig.args[0] != 1553:
                raise


def _create_index_if_missing(name, table, columns):
    bind = op.get_bind()
    existing = {index["name"] for index in sa.inspect(bind).get_indexes(table)}
    if name not in existing:
        op.create_index(name, table, list(columns), unique=False)


def _drop_columns_if_present(table, columns):
    bind = op.get_bind()
    existing = {column["name"] for column in sa.inspect(bind).get_columns(table)}
    present = [column for column in columns if column in existing]
    if present:
        with op.batch_alter_table(table) as batch:
            for column in present:
                batch.drop_column(column)


def upgrade():
    with op.batch_alter_table("interview_reviews") as batch:
        batch.add_column(sa.Column("scorecard", sa.JSON(), nullable=True))
        batch.add_column(sa.Column("conflict_declared", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.execute(sa.text("UPDATE interview_reviews SET scorecard = '{}' WHERE scorecard IS NULL"))
    with op.batch_alter_table("interview_reviews") as batch:
        batch.alter_column("scorecard", existing_type=sa.JSON(), nullable=False)
    with op.batch_alter_table("application_offers") as batch:
        batch.add_column(sa.Column("approval_status", sa.String(length=30), nullable=False, server_default="APPROVED"))
        batch.add_column(sa.Column("approval_history", sa.JSON(), nullable=True))
        batch.add_column(sa.Column("sent_at", sa.DateTime(), nullable=True))
        batch.create_index("ix_application_offers_approval_status", ["approval_status"], unique=False)
    op.execute(sa.text("UPDATE application_offers SET approval_history = '[]' WHERE approval_history IS NULL"))
    with op.batch_alter_table("application_offers") as batch:
        batch.alter_column("approval_history", existing_type=sa.JSON(), nullable=False)
    op.create_table(
        "offer_approvals",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("offer_id", sa.String(length=36), nullable=False),
        sa.Column("organization_id", sa.String(length=36), nullable=False),
        sa.Column("stage", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="PENDING"),
        sa.Column("requested_by", sa.String(length=36), nullable=False),
        sa.Column("approver_user_id", sa.String(length=36), nullable=True),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("decided_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["offer_id"], ["application_offers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["requested_by"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["approver_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("offer_id", "stage"),
    )
    op.create_index("ix_offer_approvals_offer_id", "offer_approvals", ["offer_id"], unique=False)
    op.create_index("ix_offer_approvals_organization_id", "offer_approvals", ["organization_id"], unique=False)
    op.create_index("ix_offer_approvals_stage", "offer_approvals", ["stage"], unique=False)
    op.create_index("ix_offer_approvals_status", "offer_approvals", ["status"], unique=False)
    op.create_index("ix_offer_approvals_requested_by", "offer_approvals", ["requested_by"], unique=False)
    op.create_index("ix_offer_approvals_approver_user_id", "offer_approvals", ["approver_user_id"], unique=False)
    op.create_index("ix_offer_approvals_org_status", "offer_approvals", ["organization_id", "status"], unique=False)
    _create_index_if_missing("ix_offer_approvals_created_at", "offer_approvals", ("created_at",))
    _set_json_defaults()
    for table, columns in JSON_LIST_COLUMNS.items():
        with op.batch_alter_table(table) as batch:
            for column in columns:
                batch.alter_column(column, existing_type=sa.JSON(), nullable=False)
    for table, columns in JSON_OBJECT_COLUMNS.items():
        with op.batch_alter_table(table) as batch:
            for column in columns:
                batch.alter_column(column, existing_type=sa.JSON(), nullable=False)
    for name, table, columns in INDEXES:
        _create_index_if_missing(name, table, columns)


def downgrade():
    _drop_index_if_exists("ix_offer_approvals_created_at", "offer_approvals")
    for name, table, _ in reversed(INDEXES):
        _drop_index_if_exists(name, table)
    for table, columns in JSON_OBJECT_COLUMNS.items():
        with op.batch_alter_table(table) as batch:
            for column in columns:
                batch.alter_column(column, existing_type=sa.JSON(), nullable=True)
    for table, columns in JSON_LIST_COLUMNS.items():
        with op.batch_alter_table(table) as batch:
            for column in columns:
                batch.alter_column(column, existing_type=sa.JSON(), nullable=True)
    op.drop_table("offer_approvals")
    _drop_index_if_exists("ix_application_offers_approval_status", "application_offers")
    _drop_columns_if_present("application_offers", ("sent_at", "approval_history", "approval_status"))
    _drop_columns_if_present("interview_reviews", ("conflict_declared", "scorecard"))
