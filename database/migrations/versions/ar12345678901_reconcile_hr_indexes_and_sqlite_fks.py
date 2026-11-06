"""Reconcile later HR indexes and SQLite foreign keys with the ORM metadata."""

from alembic import op

revision = "ar12345678901"
down_revision = "aq12345678901"
branch_labels = None
depends_on = None


CREATED_AT_INDEXES = (
    ("ix_attendance_regularizations_created_at", "attendance_regularizations"),
    ("ix_employee_assets_created_at", "employee_assets"),
    ("ix_employee_projects_created_at", "employee_projects"),
    ("ix_employee_shift_assignments_created_at", "employee_shift_assignments"),
    ("ix_employee_statutory_profiles_created_at", "employee_statutory_profiles"),
    ("ix_form_definitions_created_at", "form_definitions"),
    ("ix_form_submissions_created_at", "form_submissions"),
    ("ix_it_declarations_created_at", "it_declarations"),
    ("ix_it_proof_documents_created_at", "it_proof_documents"),
    ("ix_leave_encashments_created_at", "leave_encashments"),
    ("ix_leave_grants_created_at", "leave_grants"),
    ("ix_payroll_adjustments_created_at", "payroll_adjustments"),
    ("ix_payroll_advances_created_at", "payroll_advances"),
    ("ix_payroll_loans_created_at", "payroll_loans"),
    ("ix_pf_monthly_batches_created_at", "pf_monthly_batches"),
    ("ix_pf_portal_credentials_created_at", "pf_portal_credentials"),
    ("ix_statutory_configurations_created_at", "statutory_configurations"),
    ("ix_statutory_holidays_created_at", "statutory_holidays"),
    ("ix_statutory_locations_created_at", "statutory_locations"),
    ("ix_work_shifts_created_at", "work_shifts"),
    ("ix_workforce_devices_created_at", "workforce_devices"),
    ("ix_workforce_monitoring_policies_created_at", "workforce_monitoring_policies"),
    ("ix_workforce_work_sessions_created_at", "workforce_work_sessions"),
)

ADDITIONAL_INDEXES = (
    ("ix_employee_shift_assignments_active", "employee_shift_assignments", ("active",)),
    ("ix_workforce_devices_last_seen_at", "workforce_devices", ("last_seen_at",)),
    ("ix_workforce_work_sessions_started_at", "workforce_work_sessions", ("started_at",)),
)


def _upgrade_sqlite_constraints():
    with op.batch_alter_table("agency_members", recreate="always") as batch:
        batch.create_foreign_key(
            "fk_agency_members_role_id_system_roles",
            "system_roles",
            ["role_id"],
            ["id"],
            ondelete="SET NULL",
        )
    with op.batch_alter_table("jobs", recreate="always") as batch:
        batch.create_foreign_key(
            "fk_jobs_organization_id_organizations",
            "organizations",
            ["organization_id"],
            ["id"],
            ondelete="SET NULL",
        )
    with op.batch_alter_table("users", recreate="always") as batch:
        batch.create_foreign_key(
            "fk_users_primary_role_id_system_roles",
            "system_roles",
            ["primary_role_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_foreign_key(
            "fk_users_organization_id_organizations",
            "organizations",
            ["organization_id"],
            ["id"],
            ondelete="SET NULL",
        )
    op.drop_index("uq_interview_sessions_completion_key", table_name="interview_sessions")
    with op.batch_alter_table("interview_sessions", recreate="always") as batch:
        batch.create_unique_constraint("uq_interview_sessions_completion_key", ["completion_key"])


def _downgrade_sqlite_constraints():
    with op.batch_alter_table("interview_sessions", recreate="always") as batch:
        batch.drop_constraint("uq_interview_sessions_completion_key", type_="unique")
    op.create_index(
        "uq_interview_sessions_completion_key",
        "interview_sessions",
        ["completion_key"],
        unique=True,
    )
    with op.batch_alter_table("users", recreate="always") as batch:
        batch.drop_constraint("fk_users_organization_id_organizations", type_="foreignkey")
        batch.drop_constraint("fk_users_primary_role_id_system_roles", type_="foreignkey")
    with op.batch_alter_table("jobs", recreate="always") as batch:
        batch.drop_constraint("fk_jobs_organization_id_organizations", type_="foreignkey")
    with op.batch_alter_table("agency_members", recreate="always") as batch:
        batch.drop_constraint("fk_agency_members_role_id_system_roles", type_="foreignkey")


def upgrade():
    for index_name, table_name in CREATED_AT_INDEXES:
        op.create_index(index_name, table_name, ["created_at"], unique=False)
    for index_name, table_name, columns in ADDITIONAL_INDEXES:
        op.create_index(index_name, table_name, list(columns), unique=False)
    if op.get_bind().dialect.name == "sqlite":
        _upgrade_sqlite_constraints()


def downgrade():
    if op.get_bind().dialect.name == "sqlite":
        _downgrade_sqlite_constraints()
    for index_name, table_name, _columns in reversed(ADDITIONAL_INDEXES):
        op.drop_index(index_name, table_name=table_name)
    for index_name, table_name in reversed(CREATED_AT_INDEXES):
        op.drop_index(index_name, table_name=table_name)
