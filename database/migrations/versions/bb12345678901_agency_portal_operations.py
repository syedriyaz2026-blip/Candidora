"""Complete commercial operations, collaboration scopes and agency reporting."""

import sqlalchemy as sa
from alembic import op

revision = "bb12345678901"
down_revision = "ba12345678901"
branch_labels = None
depends_on = None


def _columns(bind, table):
    return {item["name"] for item in sa.inspect(bind).get_columns(table)}


def _tables(bind):
    return set(sa.inspect(bind).get_table_names())


def _create_indexes(bind, table, indexes):
    existing = {item["name"] for item in sa.inspect(bind).get_indexes(table)}
    for name, columns in indexes:
        if name not in existing:
            op.create_index(name, table, columns, unique=False)


def upgrade():
    bind = op.get_bind()
    tables = _tables(bind)

    contract_columns = _columns(bind, "client_contracts")
    if "current_version" not in contract_columns:
        with op.batch_alter_table("client_contracts") as batch:
            batch.add_column(sa.Column("current_version", sa.Integer(), nullable=False, server_default="1"))

    message_columns = _columns(bind, "internal_messages")
    with op.batch_alter_table("internal_messages") as batch:
        if "context_type" not in message_columns:
            batch.add_column(sa.Column("context_type", sa.String(30), nullable=False, server_default="WORKSPACE"))
        if "context_id" not in message_columns:
            batch.add_column(sa.Column("context_id", sa.String(36), nullable=True))
        if "attachments" not in message_columns:
            batch.add_column(sa.Column("attachments", sa.JSON(), nullable=True))
        if "retention_until" not in message_columns:
            batch.add_column(sa.Column("retention_until", sa.DateTime(), nullable=True))

    if "client_contract_versions" not in tables:
        op.create_table(
            "client_contract_versions",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("contract_id", sa.String(36), sa.ForeignKey("client_contracts.id", ondelete="CASCADE"), nullable=False),
            sa.Column("version_number", sa.Integer(), nullable=False),
            sa.Column("status", sa.String(30), nullable=False, server_default="DRAFT"),
            sa.Column("snapshot", sa.JSON(), nullable=False),
            sa.Column("change_note", sa.Text(), nullable=False),
            sa.Column("created_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
            sa.Column("approved_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("approved_at", sa.DateTime(), nullable=True),
            sa.Column("effective_at", sa.DateTime(), nullable=True),
            sa.Column("superseded_at", sa.DateTime(), nullable=True),
            sa.UniqueConstraint("contract_id", "version_number"),
        )
        _create_indexes(
            bind,
            "client_contract_versions",
            [
                ("ix_client_contract_versions_created_at", ["created_at"]),
                ("ix_client_contract_versions_contract_id", ["contract_id"]),
                ("ix_client_contract_versions_status", ["status"]),
                ("ix_client_contract_versions_contract_status", ["contract_id", "status"]),
                ("ix_client_contract_versions_created_by_user_id", ["created_by_user_id"]),
                ("ix_client_contract_versions_approved_by_user_id", ["approved_by_user_id"]),
            ],
        )

    if "agency_invoices" not in tables:
        op.create_table(
            "agency_invoices",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("placement_id", sa.String(36), sa.ForeignKey("agency_placements.id", ondelete="CASCADE"), nullable=False),
            sa.Column("contract_id", sa.String(36), sa.ForeignKey("client_contracts.id", ondelete="RESTRICT"), nullable=False),
            sa.Column("agency_id", sa.String(36), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False),
            sa.Column("company_organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
            sa.Column("invoice_number", sa.String(80), nullable=False, unique=True),
            sa.Column("status", sa.String(30), nullable=False, server_default="DRAFT"),
            sa.Column("subtotal", sa.Float(), nullable=False, server_default="0"),
            sa.Column("tax_rate", sa.Float(), nullable=False, server_default="0"),
            sa.Column("tax_amount", sa.Float(), nullable=False, server_default="0"),
            sa.Column("total_amount", sa.Float(), nullable=False, server_default="0"),
            sa.Column("currency", sa.String(3), nullable=False, server_default="INR"),
            sa.Column("issue_date", sa.DateTime(), nullable=False),
            sa.Column("due_date", sa.DateTime(), nullable=False),
            sa.Column("line_items", sa.JSON(), nullable=False),
            sa.Column("provider", sa.String(40), nullable=False, server_default="local"),
            sa.Column("provider_invoice_id", sa.String(160), nullable=True),
            sa.Column("payment_events", sa.JSON(), nullable=False),
            sa.Column("credit_amount", sa.Float(), nullable=False, server_default="0"),
            sa.Column("refund_amount", sa.Float(), nullable=False, server_default="0"),
            sa.Column("notes", sa.Text(), nullable=False),
            sa.UniqueConstraint("placement_id"),
        )
        _create_indexes(
            bind,
            "agency_invoices",
            [
                ("ix_agency_invoices_created_at", ["created_at"]),
                ("ix_agency_invoices_placement_id", ["placement_id"]),
                ("ix_agency_invoices_contract_id", ["contract_id"]),
                ("ix_agency_invoices_agency_id", ["agency_id"]),
                ("ix_agency_invoices_company_organization_id", ["company_organization_id"]),
                ("ix_agency_invoices_status", ["status"]),
                ("ix_agency_invoices_agency_status", ["agency_id", "status"]),
                ("ix_agency_invoices_company_status", ["company_organization_id", "status"]),
            ],
        )

    if "agency_assignments" not in tables:
        op.create_table(
            "agency_assignments",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("agency_id", sa.String(36), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False),
            sa.Column("recruiter_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
            sa.Column("client_organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True),
            sa.Column("job_id", sa.String(36), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=True),
            sa.Column("candidate_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
            sa.Column("scope_type", sa.String(30), nullable=False, server_default="JOB"),
            sa.Column("scope_ids", sa.JSON(), nullable=False),
            sa.Column("status", sa.String(30), nullable=False, server_default="PENDING"),
            sa.Column("assigned_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
            sa.Column("approved_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
            sa.Column("note", sa.Text(), nullable=False),
            sa.Column("approved_at", sa.DateTime(), nullable=True),
            sa.Column("revoked_at", sa.DateTime(), nullable=True),
            sa.UniqueConstraint("agency_id", "recruiter_user_id", "job_id", "candidate_user_id"),
        )
        _create_indexes(
            bind,
            "agency_assignments",
            [
                ("ix_agency_assignments_created_at", ["created_at"]),
                ("ix_agency_assignments_agency_id", ["agency_id"]),
                ("ix_agency_assignments_recruiter_user_id", ["recruiter_user_id"]),
                ("ix_agency_assignments_job_id", ["job_id"]),
                ("ix_agency_assignments_candidate_user_id", ["candidate_user_id"]),
                ("ix_agency_assignments_client_organization_id", ["client_organization_id"]),
                ("ix_agency_assignments_assigned_by_user_id", ["assigned_by_user_id"]),
                ("ix_agency_assignments_approved_by_user_id", ["approved_by_user_id"]),
                ("ix_agency_assignments_status", ["status"]),
                ("ix_agency_assignments_recruiter_status", ["recruiter_user_id", "status"]),
                ("ix_agency_assignments_job_status", ["job_id", "status"]),
            ],
        )

    if "agency_scorecards" not in tables:
        op.create_table(
            "agency_scorecards",
            sa.Column("id", sa.String(36), primary_key=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.Column("submission_id", sa.String(36), sa.ForeignKey("agency_candidate_submissions.id", ondelete="CASCADE"), nullable=False),
            sa.Column("application_id", sa.String(36), sa.ForeignKey("applications.id", ondelete="CASCADE"), nullable=False),
            sa.Column("agency_id", sa.String(36), sa.ForeignKey("agencies.id", ondelete="CASCADE"), nullable=False),
            sa.Column("company_organization_id", sa.String(36), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
            sa.Column("job_id", sa.String(36), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
            sa.Column("candidate_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("reviewer_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
            sa.Column("reviewer_role", sa.String(30), nullable=False, server_default="COMPANY"),
            sa.Column("score", sa.Float(), nullable=False),
            sa.Column("dimensions", sa.JSON(), nullable=False),
            sa.Column("feedback", sa.Text(), nullable=False),
            sa.Column("response_due_at", sa.DateTime(), nullable=True),
            sa.Column("responded_at", sa.DateTime(), nullable=True),
            sa.UniqueConstraint("submission_id", "reviewer_user_id"),
        )
        _create_indexes(
            bind,
            "agency_scorecards",
            [
                ("ix_agency_scorecards_created_at", ["created_at"]),
                ("ix_agency_scorecards_submission_id", ["submission_id"]),
                ("ix_agency_scorecards_application_id", ["application_id"]),
                ("ix_agency_scorecards_agency_id", ["agency_id"]),
                ("ix_agency_scorecards_company_organization_id", ["company_organization_id"]),
                ("ix_agency_scorecards_job_id", ["job_id"]),
                ("ix_agency_scorecards_candidate_user_id", ["candidate_user_id"]),
                ("ix_agency_scorecards_reviewer_user_id", ["reviewer_user_id"]),
                ("ix_agency_scorecards_agency_created", ["agency_id", "created_at"]),
            ],
        )

    _create_indexes(
        bind,
        "internal_messages",
        [
            ("ix_internal_messages_context_type", ["context_type"]),
            ("ix_internal_messages_context_id", ["context_id"]),
            ("ix_internal_messages_retention_until", ["retention_until"]),
        ],
    )


def downgrade():
    bind = op.get_bind()
    tables = _tables(bind)
    for table in ("agency_scorecards", "agency_assignments", "agency_invoices", "client_contract_versions"):
        if table in tables:
            op.drop_table(table)
    columns = _columns(bind, "internal_messages")
    with op.batch_alter_table("internal_messages") as batch:
        for name in ("retention_until", "attachments", "context_id", "context_type"):
            if name in columns:
                batch.drop_column(name)
    if "current_version" in _columns(bind, "client_contracts"):
        with op.batch_alter_table("client_contracts") as batch:
            batch.drop_column("current_version")
