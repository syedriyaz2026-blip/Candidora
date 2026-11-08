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
    "agency_consent_requests": ("scope",),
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


def upgrade():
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
        op.create_index(name, table, list(columns), unique=False)


def downgrade():
    for name, table, _ in reversed(INDEXES):
        op.drop_index(name, table_name=table)
    for table, columns in JSON_OBJECT_COLUMNS.items():
        with op.batch_alter_table(table) as batch:
            for column in columns:
                batch.alter_column(column, existing_type=sa.JSON(), nullable=True)
    for table, columns in JSON_LIST_COLUMNS.items():
        with op.batch_alter_table(table) as batch:
            for column in columns:
                batch.alter_column(column, existing_type=sa.JSON(), nullable=True)
