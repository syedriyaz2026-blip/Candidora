from functools import lru_cache
from typing import Optional, Set

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend import models as m

SYSTEM_ROLES = {
    "super_admin": {
        "display_name": "Super Admin",
        "description": "Platform-wide administrator with full access",
        "is_system": True,
    },
    "admin": {
        "display_name": "Admin",
        "description": "Scoped administrator managing assigned organizations/agencies",
        "is_system": True,
    },
    "platform_operations_admin": {
        "display_name": "Platform Operations Administrator",
        "description": "Support, moderation, workflow, and operational monitoring without security or billing control",
        "is_system": True,
    },
    "security_admin": {
        "display_name": "Security Administrator",
        "description": "Security events, sessions, audit evidence, privacy holds, and retention controls",
        "is_system": True,
    },
    "billing_admin": {
        "display_name": "Billing Administrator",
        "description": "Plans, subscriptions, invoices, entitlements, and usage without user-security control",
        "is_system": True,
    },
    "support_admin": {
        "display_name": "Support Administrator",
        "description": "Limited account lookup and recovery without payroll or sensitive-document access",
        "is_system": True,
    },
    "company_user": {
        "display_name": "Company User",
        "description": "End user belonging to an organization",
        "is_system": True,
    },
    "company_admin": {
        "display_name": "Company Administrator",
        "description": "Organization administrator who manages company HR users and employee processes",
        "is_system": True,
    },
    "hr_admin": {
        "display_name": "HR Administrator",
        "description": "Organization-scoped HR administrator for employee lifecycle and people operations",
        "is_system": True,
    },
    "employee": {
        "display_name": "Employee",
        "description": "Employee self-service access limited to the linked employee profile",
        "is_system": True,
    },
    "manager": {
        "display_name": "Manager",
        "description": "Organization-scoped manager with authorized team visibility",
        "is_system": True,
    },
    "agency_user": {
        "display_name": "Agency User",
        "description": "User belonging to an agency with permissions on assigned companies",
        "is_system": True,
    },
    "agency_admin": {
        "display_name": "Agency Administrator",
        "description": "Agency administrator who manages agency users and recruitment operations",
        "is_system": True,
    },
    "agency_recruiter": {
        "display_name": "Agency Recruiter",
        "description": "Agency recruiter who works on assigned recruitment pipelines",
        "is_system": True,
    },
    "candidate": {
        "display_name": "Candidate",
        "description": "Job seeker managing a profile, applications, and interviews",
        "is_system": True,
    },
    "assessment_admin": {
        "display_name": "Assessment Administrator",
        "description": "Manages universal assessment content, validation, coverage and replenishment queues",
        "is_system": True,
    },
}

PERMISSIONS = {
    "support.manage": {"display_name": "Manage Support Tickets", "module": "support", "action": "manage"},
    "users.create": {"display_name": "Create Users", "module": "users", "action": "create"},
    "users.read": {"display_name": "View Users", "module": "users", "action": "read"},
    "users.update": {"display_name": "Update Users", "module": "users", "action": "update"},
    "users.delete": {"display_name": "Delete Users", "module": "users", "action": "delete"},
    "users.reset_password": {"display_name": "Reset User Passwords", "module": "users", "action": "reset_password"},
    "users.manage_roles": {"display_name": "Manage User Roles", "module": "users", "action": "manage_roles"},
    "organizations.create": {"display_name": "Create Organizations", "module": "organizations", "action": "create"},
    "organizations.read": {"display_name": "View Organizations", "module": "organizations", "action": "read"},
    "organizations.update": {"display_name": "Update Organizations", "module": "organizations", "action": "update"},
    "organizations.delete": {"display_name": "Delete Organizations", "module": "organizations", "action": "delete"},
    "organization.manage": {
        "display_name": "Manage Organization Structure",
        "module": "organization",
        "action": "manage",
    },
    "agencies.create": {"display_name": "Create Agencies", "module": "agencies", "action": "create"},
    "agencies.read": {"display_name": "View Agencies", "module": "agencies", "action": "read"},
    "agencies.update": {"display_name": "Update Agencies", "module": "agencies", "action": "update"},
    "agencies.delete": {"display_name": "Delete Agencies", "module": "agencies", "action": "delete"},
    "agencies.verify": {"display_name": "Verify Agencies", "module": "agencies", "action": "verify"},
    "jobs.create": {"display_name": "Create Jobs", "module": "jobs", "action": "create"},
    "jobs.read": {"display_name": "View Jobs", "module": "jobs", "action": "read"},
    "jobs.update": {"display_name": "Update Jobs", "module": "jobs", "action": "update"},
    "jobs.delete": {"display_name": "Delete Jobs", "module": "jobs", "action": "delete"},
    "jobs.publish": {"display_name": "Publish Jobs", "module": "jobs", "action": "publish"},
    "applications.read": {"display_name": "View Applications", "module": "applications", "action": "read"},
    "applications.update": {"display_name": "Update Applications", "module": "applications", "action": "update"},
    "applications.manage": {"display_name": "Manage Applications", "module": "applications", "action": "manage"},
    "uploads.create": {"display_name": "Upload Files", "module": "uploads", "action": "create"},
    "uploads.read": {"display_name": "View Uploads", "module": "uploads", "action": "read"},
    "uploads.delete": {"display_name": "Delete Uploads", "module": "uploads", "action": "delete"},
    "reports.read": {"display_name": "View Reports", "module": "reports", "action": "read"},
    "reports.generate": {"display_name": "Generate Reports", "module": "reports", "action": "generate"},
    "audit.read": {"display_name": "View Audit Logs", "module": "audit", "action": "read"},
    "audit.export": {"display_name": "Export Audit Logs", "module": "audit", "action": "export"},
    "settings.read": {"display_name": "View Settings", "module": "settings", "action": "read"},
    "settings.update": {"display_name": "Update Settings", "module": "settings", "action": "update"},
    "settings.system": {"display_name": "System Settings", "module": "settings", "action": "system"},
    "notifications.read": {"display_name": "View Notifications", "module": "notifications", "action": "read"},
    "notifications.manage": {"display_name": "Manage Notifications", "module": "notifications", "action": "manage"},
    "profile.read": {"display_name": "View Own Profile", "module": "profile", "action": "read"},
    "profile.update": {"display_name": "Update Own Profile", "module": "profile", "action": "update"},
    "rbac.manage": {"display_name": "Manage RBAC", "module": "rbac", "action": "manage"},
    "employees.read": {"display_name": "View Employees", "module": "employees", "action": "read"},
    "employees.manage": {"display_name": "Manage Employees", "module": "employees", "action": "manage"},
    "documents.read": {"display_name": "View Employee Documents", "module": "documents", "action": "read"},
    "documents.manage": {"display_name": "Manage Employee Documents", "module": "documents", "action": "manage"},
    "leave.read": {"display_name": "View Leave", "module": "leave", "action": "read"},
    "leave.manage": {"display_name": "Manage Leave", "module": "leave", "action": "manage"},
    "payroll.read": {"display_name": "View Payroll", "module": "payroll", "action": "read"},
    "payroll.manage": {"display_name": "Manage Payroll", "module": "payroll", "action": "manage"},
    "performance.manage": {"display_name": "Manage Performance", "module": "performance", "action": "manage"},
    "exit.manage": {"display_name": "Manage Exits", "module": "exit", "action": "manage"},
    "approvals.manage": {"display_name": "Manage Approvals", "module": "approvals", "action": "manage"},
    "security.read": {"display_name": "View Security Events", "module": "security", "action": "read"},
    "security.manage": {"display_name": "Manage Security Events", "module": "security", "action": "manage"},
    "sessions.manage": {"display_name": "Revoke Sessions", "module": "sessions", "action": "manage"},
    "privacy.read": {"display_name": "View Privacy Governance", "module": "privacy", "action": "read"},
    "privacy.manage": {"display_name": "Manage Privacy Governance", "module": "privacy", "action": "manage"},
    "retention.read": {"display_name": "View Retention", "module": "retention", "action": "read"},
    "retention.manage": {"display_name": "Manage Retention", "module": "retention", "action": "manage"},
    "billing.read": {"display_name": "View Billing", "module": "billing", "action": "read"},
    "billing.manage": {"display_name": "Manage Billing", "module": "billing", "action": "manage"},
    "usage.read": {"display_name": "View Usage", "module": "usage", "action": "read"},
    "usage.manage": {"display_name": "Manage Usage", "module": "usage", "action": "manage"},
    "workflows.read": {"display_name": "View Workflows", "module": "workflows", "action": "read"},
    "workflows.manage": {"display_name": "Manage Workflows", "module": "workflows", "action": "manage"},
    "operations.read": {"display_name": "View Operations", "module": "operations", "action": "read"},
    "operations.manage": {"display_name": "Manage Operations", "module": "operations", "action": "manage"},
    "storage.read": {"display_name": "View Storage Operations", "module": "storage", "action": "read"},
    "storage.manage": {"display_name": "Reconcile Storage Manifests", "module": "storage", "action": "manage"},
    "webhooks.manage": {"display_name": "Manage Webhooks", "module": "webhooks", "action": "manage"},
    "leads.read": {"display_name": "View CRM Leads", "module": "leads", "action": "read"},
    "leads.manage": {"display_name": "Manage CRM Leads", "module": "leads", "action": "manage"},
    "assessment.read": {"display_name": "View Assessment Operations", "module": "assessment", "action": "read"},
    "assessment.manage": {"display_name": "Manage Assessment Content", "module": "assessment", "action": "manage"},
    "taxonomy.manage": {"display_name": "Manage Universal Taxonomy", "module": "taxonomy", "action": "manage"},
    "catalog.read": {"display_name": "View Service Catalogue", "module": "catalog", "action": "read"},
    "catalog.activate": {"display_name": "Activate Services", "module": "catalog", "action": "activate"},
}

ROLE_PERMISSIONS = {
    "super_admin": list(PERMISSIONS.keys()),
    "admin": [
        "support.manage",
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
        "audit.export",
        "notifications.read",
        "notifications.manage",
        "profile.read",
        "profile.update",
        "settings.read",
        "employees.read",
        "employees.manage",
        "organization.manage",
        "documents.read",
        "documents.manage",
        "leave.read",
        "leave.manage",
        "payroll.read",
        "payroll.manage",
        "performance.manage",
        "exit.manage",
        "approvals.manage",
        "security.read",
        "privacy.read",
        "retention.read",
        "usage.read",
        "operations.read",
        "storage.read",
        "workflows.read",
        "webhooks.manage",
        "leads.read",
        "leads.manage",
        "assessment.read",
        "assessment.manage",
        "taxonomy.manage",
        "catalog.read",
        "catalog.activate",
    ],
    "platform_operations_admin": [
        "support.manage",
        "users.read",
        "users.update",
        "organizations.read",
        "organizations.update",
        "agencies.read",
        "agencies.update",
        "agencies.verify",
        "jobs.read",
        "jobs.update",
        "applications.read",
        "applications.update",
        "notifications.read",
        "notifications.manage",
        "workflows.read",
        "workflows.manage",
        "operations.read",
        "operations.manage",
        "audit.read",
        "profile.read",
        "profile.update",
        "webhooks.manage",
        "storage.read",
        "storage.manage",
        "leads.read",
        "leads.manage",
        "assessment.read",
        "catalog.read",
        "catalog.activate",
    ],
    "security_admin": [
        "users.read",
        "users.update",
        "audit.read",
        "audit.export",
        "security.read",
        "security.manage",
        "sessions.manage",
        "privacy.read",
        "privacy.manage",
        "retention.read",
        "retention.manage",
        "storage.read",
        "storage.manage",
        "operations.read",
        "profile.read",
        "profile.update",
        "leads.read",
    ],
    "billing_admin": [
        "billing.read",
        "billing.manage",
        "usage.read",
        "usage.manage",
        "audit.read",
        "operations.read",
        "profile.read",
        "profile.update",
        "leads.read",
        "leads.manage",
    ],
    "support_admin": [
        "support.manage",
        "users.read",
        "users.update",
        "users.reset_password",
        "audit.read",
        "notifications.read",
        "profile.read",
        "profile.update",
        "leads.read",
        "leads.manage",
    ],
    "company_user": [
        "uploads.create",
        "uploads.read",
        "uploads.delete",
        "organizations.read",
        "reports.read",
        "audit.read",
        "audit.export",
        "jobs.read",
        "applications.read",
        "notifications.read",
        "profile.read",
        "profile.update",
        "settings.read",
        "employees.read",
        "employees.manage",
        "organization.manage",
        "documents.read",
        "documents.manage",
        "leave.read",
        "leave.manage",
        "payroll.read",
        "payroll.manage",
        "performance.manage",
        "exit.manage",
        "approvals.manage",
    ],
    "company_admin": [
        "support.manage",
        "users.create",
        "users.read",
        "users.update",
        "users.reset_password",
        "users.manage_roles",
        "organizations.read",
        "organizations.update",
        "reports.read",
        "reports.generate",
        "audit.read",
        "audit.export",
        "notifications.read",
        "profile.read",
        "profile.update",
        "settings.read",
        "settings.update",
        "employees.read",
        "employees.manage",
        "organization.manage",
        "documents.read",
        "documents.manage",
        "leave.read",
        "leave.manage",
        "payroll.read",
        "payroll.manage",
        "performance.manage",
        "exit.manage",
        "approvals.manage",
        "jobs.read",
        "applications.read",
        "applications.manage",
        "webhooks.manage",
        "assessment.read",
        "catalog.read",
        "catalog.activate",
    ],
    "hr_admin": [
        "support.manage",
        "users.read",
        "users.update",
        "organizations.read",
        "reports.read",
        "audit.read",
        "notifications.read",
        "profile.read",
        "profile.update",
        "settings.read",
        "catalog.read",
        "settings.update",
        "employees.read",
        "employees.manage",
        "organization.manage",
        "documents.read",
        "documents.manage",
        "leave.read",
        "leave.manage",
        "payroll.read",
        "payroll.manage",
        "performance.manage",
        "exit.manage",
        "approvals.manage",
        "assessment.read",
    ],
    "employee": [
        "profile.read",
        "profile.update",
        "notifications.read",
        "employees.read",
        "documents.read",
        "leave.read",
        "payroll.read",
    ],
    "manager": [
        "organizations.read",
        "employees.read",
        "documents.read",
        "leave.read",
        "reports.read",
        "applications.read",
        "notifications.read",
        "profile.read",
        "profile.update",
    ],
    "agency_user": [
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
        "catalog.read",
        "catalog.activate",
    ],
    "agency_admin": [
        "support.manage",
        "users.create",
        "users.read",
        "users.update",
        "users.reset_password",
        "users.manage_roles",
        "agencies.read",
        "agencies.update",
        "jobs.read",
        "jobs.create",
        "jobs.update",
        "jobs.publish",
        "applications.read",
        "applications.update",
        "applications.manage",
        "uploads.create",
        "uploads.read",
        "reports.read",
        "reports.generate",
        "notifications.read",
        "notifications.manage",
        "profile.read",
        "profile.update",
        "settings.read",
        "catalog.read",
        "catalog.activate",
        "webhooks.manage",
        "assessment.read",
    ],
    "agency_recruiter": [
        "jobs.read",
        "jobs.create",
        "jobs.update",
        "applications.read",
        "applications.update",
        "uploads.create",
        "uploads.read",
        "reports.read",
        "notifications.read",
        "catalog.read",
        "catalog.activate",
        "profile.read",
        "profile.update",
        "settings.read",
        "assessment.read",
    ],
    "candidate": [
        "jobs.read",
        "applications.read",
        "applications.update",
        "uploads.create",
        "uploads.read",
        "uploads.delete",
        "profile.read",
        "profile.update",
        "notifications.read",
    ],
    "assessment_admin": [
        "assessment.read",
        "assessment.manage",
        "taxonomy.manage",
        "reports.read",
        "reports.generate",
        "audit.read",
        "profile.read",
        "profile.update",
    ],
}


def init_rbac(db: Session) -> None:
    for role_name, role_data in SYSTEM_ROLES.items():
        existing = db.scalar(select(m.SystemRole).where(m.SystemRole.name == role_name))
        if not existing:
            role = m.SystemRole(name=role_name, **role_data)
            db.add(role)
        else:
            existing.display_name = role_data["display_name"]
            existing.description = role_data["description"]
            existing.is_system = role_data["is_system"]
    db.flush()

    for perm_name, perm_data in PERMISSIONS.items():
        existing = db.scalar(select(m.Permission).where(m.Permission.name == perm_name))
        if not existing:
            perm = m.Permission(name=perm_name, **perm_data)
            db.add(perm)
    db.flush()

    for role_name, perm_names in ROLE_PERMISSIONS.items():
        role = db.scalar(select(m.SystemRole).where(m.SystemRole.name == role_name))
        if not role:
            continue
        for perm_name in perm_names:
            perm = db.scalar(select(m.Permission).where(m.Permission.name == perm_name))
            if not perm:
                continue
            existing = db.scalar(
                select(m.RolePermission).where(
                    m.RolePermission.role_id == role.id,
                    m.RolePermission.permission_id == perm.id,
                )
            )
            if not existing:
                db.add(m.RolePermission(role_id=role.id, permission_id=perm.id))
    db.commit()


def get_user_permissions(db: Session, user_id: str) -> Set[str]:
    user = db.get(m.User, user_id)
    if not user or not user.active:
        return set()

    if user.primary_role_id:
        user_role = db.get(m.SystemRole, user.primary_role_id)
        if user_role and user_role.name == "super_admin":
            return set(PERMISSIONS.keys())

    permissions = set()
    user_roles = db.scalars(select(m.UserRole).where(m.UserRole.user_id == user_id)).all()

    for ur in user_roles:
        role_perms = db.scalars(
            select(m.Permission.name)
            .join(m.RolePermission, m.RolePermission.permission_id == m.Permission.id)
            .where(m.RolePermission.role_id == ur.role_id)
        ).all()
        permissions.update(role_perms)

    return permissions


def user_has_permission(db: Session, user_id: str, permission: str) -> bool:
    perms = get_user_permissions(db, user_id)
    return permission in perms


def user_has_any_permission(db: Session, user_id: str, permissions: list[str]) -> bool:
    perms = get_user_permissions(db, user_id)
    return any(p in perms for p in permissions)


def user_has_scoped_permission(
    db: Session,
    user_id: str,
    permission: str,
    scope_type: Optional[str] = None,
    scope_id: Optional[str] = None,
) -> bool:
    """Check a permission and, when supplied, the exact assignment scope.

    Legacy callers can continue using ``user_has_permission``. New platform
    administration endpoints use this function so a role assignment cannot be
    mistaken for global access merely because the role has the permission.
    """
    user = db.get(m.User, user_id)
    if not user or not user.active:
        return False
    if user_has_role(db, user_id, "super_admin"):
        return True
    role_rows = db.scalars(select(m.UserRole).where(m.UserRole.user_id == user_id)).all()
    for assignment in role_rows:
        if assignment.scope_type and (assignment.scope_type != scope_type or assignment.scope_id != scope_id):
            continue
        role_permission = db.scalar(
            select(m.RolePermission)
            .join(m.Permission, m.Permission.id == m.RolePermission.permission_id)
            .where(m.RolePermission.role_id == assignment.role_id, m.Permission.name == permission)
        )
        if role_permission:
            return True
    return False


def user_has_role(db: Session, user_id: str, role_name: str) -> bool:
    user = db.get(m.User, user_id)
    if not user or not user.active:
        return False
    if user.primary_role_id:
        role = db.get(m.SystemRole, user.primary_role_id)
        if role and role.name == role_name:
            return True
    user_roles = db.scalars(select(m.UserRole).where(m.UserRole.user_id == user_id)).all()
    for ur in user_roles:
        role = db.get(m.SystemRole, ur.role_id)
        if role and role.name == role_name:
            return True
    return False


def get_user_primary_role(db: Session, user_id: str) -> Optional[str]:
    user = db.get(m.User, user_id)
    if not user or not user.primary_role_id:
        return None
    role = db.get(m.SystemRole, user.primary_role_id)
    return role.name if role else None


def assign_role_to_user(
    db: Session,
    user_id: str,
    role_name: str,
    scope_type: Optional[str] = None,
    scope_id: Optional[str] = None,
    is_primary: bool = False,
    assigned_by: Optional[str] = None,
) -> m.UserRole:
    role = db.scalar(select(m.SystemRole).where(m.SystemRole.name == role_name))
    if not role:
        raise ValueError(f"Role {role_name} not found")

    if is_primary:
        db.execute(
            select(m.UserRole).where(
                m.UserRole.user_id == user_id,
                m.UserRole.is_primary.is_(True),
            )
        ).all()
        for ur in db.scalars(
            select(m.UserRole).where(
                m.UserRole.user_id == user_id,
                m.UserRole.is_primary.is_(True),
            )
        ):
            ur.is_primary = False
        user = db.get(m.User, user_id)
        if user:
            user.primary_role_id = role.id

    existing = db.scalar(
        select(m.UserRole).where(
            m.UserRole.user_id == user_id,
            m.UserRole.role_id == role.id,
            m.UserRole.scope_type == scope_type,
            m.UserRole.scope_id == scope_id,
        )
    )
    if existing:
        existing.is_primary = is_primary
        db.flush()
        return existing

    user_role = m.UserRole(
        user_id=user_id,
        role_id=role.id,
        scope_type=scope_type,
        scope_id=scope_id,
        is_primary=is_primary,
    )
    db.add(user_role)
    db.flush()
    return user_role


def remove_role_from_user(
    db: Session,
    user_id: str,
    role_name: str,
    scope_type: Optional[str] = None,
    scope_id: Optional[str] = None,
) -> bool:
    role = db.scalar(select(m.SystemRole).where(m.SystemRole.name == role_name))
    if not role:
        return False

    query = select(m.UserRole).where(
        m.UserRole.user_id == user_id,
        m.UserRole.role_id == role.id,
    )
    if scope_type:
        query = query.where(m.UserRole.scope_type == scope_type)
    if scope_id:
        query = query.where(m.UserRole.scope_id == scope_id)

    user_role = db.scalar(query)
    if not user_role:
        return False

    if user_role.is_primary:
        user = db.get(m.User, user_id)
        if user and user.primary_role_id == role.id:
            user.primary_role_id = None

    db.delete(user_role)
    db.flush()
    return True


def set_admin_scope(
    db: Session,
    admin_user_id: str,
    scope_type: str,
    scope_id: str,
) -> m.AdminScope:
    existing = db.scalar(
        select(m.AdminScope).where(
            m.AdminScope.admin_user_id == admin_user_id,
            m.AdminScope.scope_type == scope_type,
            m.AdminScope.scope_id == scope_id,
        )
    )
    if existing:
        return existing

    scope = m.AdminScope(
        admin_user_id=admin_user_id,
        scope_type=scope_type,
        scope_id=scope_id,
    )
    db.add(scope)
    db.flush()
    return scope


def remove_admin_scope(
    db: Session,
    admin_user_id: str,
    scope_type: str,
    scope_id: str,
) -> bool:
    scope = db.scalar(
        select(m.AdminScope).where(
            m.AdminScope.admin_user_id == admin_user_id,
            m.AdminScope.scope_type == scope_type,
            m.AdminScope.scope_id == scope_id,
        )
    )
    if not scope:
        return False
    db.delete(scope)
    db.flush()
    return True


def get_admin_scopes(db: Session, admin_user_id: str) -> list[m.AdminScope]:
    return db.scalars(select(m.AdminScope).where(m.AdminScope.admin_user_id == admin_user_id)).all()


def can_access_organization(db: Session, user_id: str, organization_id: str) -> bool:
    user = db.get(m.User, user_id)
    if not user:
        return False

    if user.primary_role_id:
        role = db.get(m.SystemRole, user.primary_role_id)
        if role and role.name == "super_admin":
            return True

    if user.organization_id == organization_id:
        return True

    if any(
        user_has_role(db, user_id, role)
        for role in {"admin", "platform_operations_admin", "security_admin", "billing_admin", "support_admin"}
    ):
        scopes = get_admin_scopes(db, user_id)
        for scope in scopes:
            if scope.scope_type == "organization" and scope.scope_id == organization_id:
                return True

    return False


def can_access_agency(db: Session, user_id: str, agency_id: str) -> bool:
    user = db.get(m.User, user_id)
    if not user:
        return False

    if user.primary_role_id:
        role = db.get(m.SystemRole, user.primary_role_id)
        if role and role.name == "super_admin":
            return True

    membership = db.scalar(
        select(m.AgencyMember).where(
            m.AgencyMember.user_id == user_id,
            m.AgencyMember.agency_id == agency_id,
            m.AgencyMember.active.is_(True),
        )
    )
    if membership:
        return True

    if any(
        user_has_role(db, user_id, role)
        for role in {"admin", "platform_operations_admin", "security_admin", "billing_admin", "support_admin"}
    ):
        scopes = get_admin_scopes(db, user_id)
        for scope in scopes:
            if scope.scope_type == "agency" and scope.scope_id == agency_id:
                return True

    return False


@lru_cache(maxsize=1)
def get_rbac_config() -> dict:
    return {
        "roles": SYSTEM_ROLES,
        "permissions": PERMISSIONS,
        "role_permissions": ROLE_PERMISSIONS,
    }
