"""Add RBAC system with roles, permissions, user_roles, organizations, and admin_scopes."""

import uuid
from datetime import datetime

import sqlalchemy as sa
from alembic import op

revision = "p12345678901"
down_revision = "o12345678901"
branch_labels = None
depends = None


def _insert_system_roles(op):
    """Insert default system roles using bulk_insert."""
    now = datetime.utcnow()
    roles = [
        {
            "id": str(uuid.uuid4()),
            "created_at": now,
            "updated_at": now,
            "name": "super_admin",
            "display_name": "Super Admin",
            "description": "Platform-wide administrator with full access",
            "is_system": True,
        },
        {
            "id": str(uuid.uuid4()),
            "created_at": now,
            "updated_at": now,
            "name": "admin",
            "display_name": "Admin",
            "description": "Scoped administrator managing assigned organizations/agencies",
            "is_system": True,
        },
        {
            "id": str(uuid.uuid4()),
            "created_at": now,
            "updated_at": now,
            "name": "company_user",
            "display_name": "Company User",
            "description": "End user belonging to an organization",
            "is_system": True,
        },
        {
            "id": str(uuid.uuid4()),
            "created_at": now,
            "updated_at": now,
            "name": "agency_user",
            "display_name": "Agency User",
            "description": "User belonging to an agency with permissions on assigned companies",
            "is_system": True,
        },
    ]
    op.bulk_insert(
        sa.table(
            "system_roles",
            sa.Column("id", sa.String(36)),
            sa.Column("created_at", sa.DateTime()),
            sa.Column("updated_at", sa.DateTime()),
            sa.Column("name", sa.String(30)),
            sa.Column("display_name", sa.String(80)),
            sa.Column("description", sa.Text()),
            sa.Column("is_system", sa.Boolean()),
        ),
        roles,
    )


def _insert_permissions(op):
    """Insert default permissions."""
    permissions = [
        ("users.create", "Create Users", "Create new user accounts", "users", "create"),
        ("users.read", "View Users", "View user accounts", "users", "read"),
        ("users.update", "Update Users", "Update user accounts", "users", "update"),
        ("users.delete", "Delete Users", "Delete user accounts", "users", "delete"),
        ("users.reset_password", "Reset User Passwords", "Reset passwords for users", "users", "reset_password"),
        ("users.manage_roles", "Manage User Roles", "Assign and remove roles from users", "users", "manage_roles"),
        ("organizations.create", "Create Organizations", "Create new organizations", "organizations", "create"),
        ("organizations.read", "View Organizations", "View organizations", "organizations", "read"),
        ("organizations.update", "Update Organizations", "Update organizations", "organizations", "update"),
        ("organizations.delete", "Delete Organizations", "Delete organizations", "organizations", "delete"),
        ("agencies.create", "Create Agencies", "Create new agencies", "agencies", "create"),
        ("agencies.read", "View Agencies", "View agencies", "agencies", "read"),
        ("agencies.update", "Update Agencies", "Update agencies", "agencies", "update"),
        ("agencies.delete", "Delete Agencies", "Delete agencies", "agencies", "delete"),
        ("agencies.verify", "Verify Agencies", "Verify and approve agencies", "agencies", "verify"),
        ("jobs.create", "Create Jobs", "Create job postings", "jobs", "create"),
        ("jobs.read", "View Jobs", "View job postings", "jobs", "read"),
        ("jobs.update", "Update Jobs", "Update job postings", "jobs", "update"),
        ("jobs.delete", "Delete Jobs", "Delete job postings", "jobs", "delete"),
        ("jobs.publish", "Publish Jobs", "Publish job postings", "jobs", "publish"),
        ("applications.read", "View Applications", "View applications", "applications", "read"),
        ("applications.update", "Update Applications", "Update applications", "applications", "update"),
        ("applications.manage", "Manage Applications", "Manage application pipeline", "applications", "manage"),
        ("uploads.create", "Upload Files", "Upload files", "uploads", "create"),
        ("uploads.read", "View Uploads", "View uploaded files", "uploads", "read"),
        ("uploads.delete", "Delete Uploads", "Delete uploaded files", "uploads", "delete"),
        ("reports.read", "View Reports", "View reports", "reports", "read"),
        ("reports.generate", "Generate Reports", "Generate reports", "reports", "generate"),
        ("audit.read", "View Audit Logs", "View audit logs", "audit", "read"),
        ("audit.export", "Export Audit Logs", "Export audit logs", "audit", "export"),
        ("settings.read", "View Settings", "View settings", "settings", "read"),
        ("settings.update", "Update Settings", "Update settings", "settings", "update"),
        ("settings.system", "System Settings", "Manage system-wide settings", "settings", "system"),
        ("notifications.read", "View Notifications", "View notifications", "notifications", "read"),
        ("notifications.manage", "Manage Notifications", "Manage notifications", "notifications", "manage"),
        ("profile.read", "View Own Profile", "View own profile", "profile", "read"),
        ("profile.update", "Update Own Profile", "Update own profile", "profile", "update"),
        ("rbac.manage", "Manage RBAC", "Manage roles and permissions", "rbac", "manage"),
    ]
    now = datetime.utcnow()
    perms = []
    for name, display, desc, module, action in permissions:
        perms.append(
            {
                "id": str(uuid.uuid4()),
                "created_at": now,
                "updated_at": now,
                "name": name,
                "display_name": display,
                "description": desc,
                "module": module,
                "action": action,
            }
        )
    op.bulk_insert(
        sa.table(
            "permissions",
            sa.Column("id", sa.String(36)),
            sa.Column("created_at", sa.DateTime()),
            sa.Column("updated_at", sa.DateTime()),
            sa.Column("name", sa.String(80)),
            sa.Column("display_name", sa.String(120)),
            sa.Column("description", sa.Text()),
            sa.Column("module", sa.String(50)),
            sa.Column("action", sa.String(50)),
        ),
        perms,
    )


def _assign_permissions_to_roles(op):
    """Assign permissions to roles using bulk_insert for SQLite compatibility."""
    bind = op.get_bind()
    now = datetime.utcnow()

    # Helper to get role_id by name
    def get_role_id(role_name):
        result = bind.execute(sa.text("SELECT id FROM system_roles WHERE name = :name"), {"name": role_name})
        row = result.fetchone()
        return row[0] if row else None

    # Helper to get permission_ids by names
    def get_permission_ids(perm_names):
        if not perm_names:
            return []
        placeholders = ",".join([f":p{i}" for i in range(len(perm_names))])
        params = {f"p{i}": name for i, name in enumerate(perm_names)}
        result = bind.execute(sa.text(f"SELECT id, name FROM permissions WHERE name IN ({placeholders})"), params)
        return {row[1]: row[0] for row in result.fetchall()}

    # Get all role IDs
    super_admin_id = get_role_id("super_admin")
    admin_id = get_role_id("admin")
    company_user_id = get_role_id("company_user")
    agency_user_id = get_role_id("agency_user")

    # super_admin gets all permissions
    all_perm_result = bind.execute(sa.text("SELECT id FROM permissions"))
    all_perm_ids = [row[0] for row in all_perm_result.fetchall()]
    if super_admin_id and all_perm_ids:
        role_perms = []
        for perm_id in all_perm_ids:
            role_perms.append(
                {
                    "id": str(uuid.uuid4()),
                    "created_at": now,
                    "updated_at": now,
                    "role_id": super_admin_id,
                    "permission_id": perm_id,
                }
            )
        op.bulk_insert(
            sa.table(
                "role_permissions",
                sa.Column("id", sa.String(36)),
                sa.Column("created_at", sa.DateTime()),
                sa.Column("updated_at", sa.DateTime()),
                sa.Column("role_id", sa.String(36)),
                sa.Column("permission_id", sa.String(36)),
            ),
            role_perms,
        )

    # admin permissions
    admin_perms = [
        "users.create",
        "users.read",
        "users.update",
        "users.delete",
        "users.reset_password",
        "users.manage_roles",
        "organizations.read",
        "organizations.update",
        "agencies.read",
        "agencies.update",
        "agencies.verify",
        "jobs.read",
        "jobs.update",
        "jobs.publish",
        "applications.read",
        "applications.update",
        "applications.manage",
        "uploads.read",
        "reports.read",
        "reports.generate",
        "audit.read",
        "notifications.read",
        "notifications.manage",
        "profile.read",
        "profile.update",
        "settings.read",
    ]
    if admin_id:
        perm_map = get_permission_ids(admin_perms)
        role_perms = []
        for perm_name, perm_id in perm_map.items():
            role_perms.append(
                {
                    "id": str(uuid.uuid4()),
                    "created_at": now,
                    "updated_at": now,
                    "role_id": admin_id,
                    "permission_id": perm_id,
                }
            )
        if role_perms:
            op.bulk_insert(
                sa.table(
                    "role_permissions",
                    sa.Column("id", sa.String(36)),
                    sa.Column("created_at", sa.DateTime()),
                    sa.Column("updated_at", sa.DateTime()),
                    sa.Column("role_id", sa.String(36)),
                    sa.Column("permission_id", sa.String(36)),
                ),
                role_perms,
            )

    # company_user permissions
    company_perms = [
        "uploads.create",
        "uploads.read",
        "uploads.delete",
        "reports.read",
        "jobs.read",
        "applications.read",
        "notifications.read",
        "profile.read",
        "profile.update",
        "settings.read",
    ]
    if company_user_id:
        perm_map = get_permission_ids(company_perms)
        role_perms = []
        for perm_name, perm_id in perm_map.items():
            role_perms.append(
                {
                    "id": str(uuid.uuid4()),
                    "created_at": now,
                    "updated_at": now,
                    "role_id": company_user_id,
                    "permission_id": perm_id,
                }
            )
        if role_perms:
            op.bulk_insert(
                sa.table(
                    "role_permissions",
                    sa.Column("id", sa.String(36)),
                    sa.Column("created_at", sa.DateTime()),
                    sa.Column("updated_at", sa.DateTime()),
                    sa.Column("role_id", sa.String(36)),
                    sa.Column("permission_id", sa.String(36)),
                ),
                role_perms,
            )

    # agency_user permissions
    agency_perms = [
        "jobs.read",
        "jobs.create",
        "jobs.update",
        "applications.read",
        "applications.update",
        "uploads.create",
        "uploads.read",
        "reports.read",
        "notifications.read",
        "profile.read",
        "profile.update",
        "settings.read",
    ]
    if agency_user_id:
        perm_map = get_permission_ids(agency_perms)
        role_perms = []
        for perm_name, perm_id in perm_map.items():
            role_perms.append(
                {
                    "id": str(uuid.uuid4()),
                    "created_at": now,
                    "updated_at": now,
                    "role_id": agency_user_id,
                    "permission_id": perm_id,
                }
            )
        if role_perms:
            op.bulk_insert(
                sa.table(
                    "role_permissions",
                    sa.Column("id", sa.String(36)),
                    sa.Column("created_at", sa.DateTime()),
                    sa.Column("updated_at", sa.DateTime()),
                    sa.Column("role_id", sa.String(36)),
                    sa.Column("permission_id", sa.String(36)),
                ),
                role_perms,
            )


def upgrade():
    # Check if we're using SQLite (which doesn't support adding FKs via ALTER TABLE)
    is_sqlite = op.get_bind().dialect.name == "sqlite"

    # System roles table
    op.create_table(
        "system_roles",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("name", sa.String(30), unique=True, nullable=False),
        sa.Column("display_name", sa.String(80), nullable=False),
        sa.Column("description", sa.Text(), default=""),
        sa.Column("is_system", sa.Boolean(), default=False),
    )

    # Permissions table
    op.create_table(
        "permissions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("name", sa.String(80), unique=True, nullable=False),
        sa.Column("display_name", sa.String(120), nullable=False),
        sa.Column("description", sa.Text(), default=""),
        sa.Column("module", sa.String(50), nullable=False),
        sa.Column("action", sa.String(50), nullable=False),
    )

    # Role-Permission association table
    op.create_table(
        "role_permissions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column(
            "role_id", sa.String(36), sa.ForeignKey("system_roles.id", ondelete="CASCADE"), nullable=False, index=True
        ),
        sa.Column(
            "permission_id",
            sa.String(36),
            sa.ForeignKey("permissions.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.UniqueConstraint("role_id", "permission_id", name="uq_role_permissions_role_perm"),
    )

    # User-Role association table
    op.create_table(
        "user_roles",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column(
            "role_id", sa.String(36), sa.ForeignKey("system_roles.id", ondelete="CASCADE"), nullable=False, index=True
        ),
        sa.Column("scope_type", sa.String(30), nullable=True, index=True),
        sa.Column("scope_id", sa.String(36), nullable=True, index=True),
        sa.Column("is_primary", sa.Boolean(), default=False),
        sa.UniqueConstraint("user_id", "role_id", "scope_type", "scope_id", name="uq_user_roles_user_role_scope"),
    )

    # Organizations table (for company users)
    op.create_table(
        "organizations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("normalized_name", sa.String(160), nullable=False, index=True),
        sa.Column("industry", sa.String(100), default=""),
        sa.Column("location", sa.String(160), default=""),
        sa.Column("status", sa.String(30), default="ACTIVE", nullable=False, index=True),
        sa.Column("contact_email", sa.String(254), default=""),
        sa.Column("contact_phone", sa.String(40), default=""),
        sa.Column("website", sa.String(500), default=""),
        sa.Column("org_metadata", sa.JSON(), default={}),
    )

    # Admin scopes table
    op.create_table(
        "admin_scopes",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column(
            "admin_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
        ),
        sa.Column("scope_type", sa.String(30), nullable=False, index=True),
        sa.Column("scope_id", sa.String(36), nullable=False, index=True),
        sa.UniqueConstraint("admin_user_id", "scope_type", "scope_id", name="uq_admin_scopes_user_scope"),
    )

    # Check if we're using SQLite (which doesn't support adding FKs via ALTER TABLE)
    is_sqlite = op.get_bind().dialect.name == "sqlite"

    # Add primary_role_id and organization_id to users table
    if is_sqlite:
        with op.batch_alter_table("users") as batch_op:
            batch_op.add_column(sa.Column("primary_role_id", sa.String(36), nullable=True, index=True))
            batch_op.add_column(sa.Column("organization_id", sa.String(36), nullable=True, index=True))
    else:
        op.add_column(
            "users",
            sa.Column(
                "primary_role_id",
                sa.String(36),
                sa.ForeignKey("system_roles.id", ondelete="SET NULL"),
                nullable=True,
                index=True,
            ),
        )
        op.add_column(
            "users",
            sa.Column(
                "organization_id",
                sa.String(36),
                sa.ForeignKey("organizations.id", ondelete="SET NULL"),
                nullable=True,
                index=True,
            ),
        )

    # Update AgencyMember to reference system_roles
    if is_sqlite:
        with op.batch_alter_table("agency_members") as batch_op:
            batch_op.add_column(sa.Column("role_id", sa.String(36), nullable=True, index=True))
    else:
        op.add_column(
            "agency_members",
            sa.Column(
                "role_id",
                sa.String(36),
                sa.ForeignKey("system_roles.id", ondelete="SET NULL"),
                nullable=True,
                index=True,
            ),
        )

    # Insert default system roles
    _insert_system_roles(op)

    # Insert default permissions
    _insert_permissions(op)

    # Assign permissions to roles
    _assign_permissions_to_roles(op)


def downgrade():
    if op.get_bind().dialect.name == "sqlite":
        with op.batch_alter_table("users", recreate="always") as batch_op:
            batch_op.drop_index("ix_users_primary_role_id")
            batch_op.drop_index("ix_users_organization_id")
            batch_op.drop_column("primary_role_id")
            batch_op.drop_column("organization_id")
        with op.batch_alter_table("agency_members", recreate="always") as batch_op:
            batch_op.drop_index("ix_agency_members_role_id")
            batch_op.drop_column("role_id")
    else:
        inspector = sa.inspect(op.get_bind())
        for table_name, columns in {
            "users": {"primary_role_id", "organization_id"},
            "agency_members": {"role_id"},
        }.items():
            for foreign_key in inspector.get_foreign_keys(table_name):
                if foreign_key.get("name") and columns.intersection(foreign_key.get("constrained_columns", [])):
                    op.drop_constraint(foreign_key["name"], table_name, type_="foreignkey")
        op.drop_column("users", "primary_role_id")
        op.drop_column("users", "organization_id")
        op.drop_column("agency_members", "role_id")
    op.drop_table("admin_scopes")
    op.drop_table("user_roles")
    op.drop_table("role_permissions")
    op.drop_table("permissions")
    op.drop_table("system_roles")
    op.drop_table("organizations")
