import { hasAnyPermission, hasRole, isAdmin, isAgencyUser, isCompanyUser } from "./api";
import type { User } from "./api";

export function isPlatformOperator(user: User) {
  return ["super_admin", "admin", "platform_operations_admin", "security_admin", "billing_admin", "support_admin", "assessment_admin"].some(role => hasRole(user, role));
}

export function workspacePath(user: User) {
  if (isAdmin(user)) return "/admin";
  if (isPlatformOperator(user)) return "/admin/platform";
  if (isAgencyUser(user)) return "/agency";
  if (hasRole(user, "employee")) return "/people/self-service";
  if (isCompanyUser(user)) return hasRole(user, "manager") ? "/hr" : "/company";
  return "/candidate";
}

export const workspacePermissions: Record<string, string[]> = {
  "/admin/support": ["support.manage"],
  "/admin/users": ["users.read"],
  "/admin/organizations": ["organizations.read"],
  "/admin/agencies": ["agencies.read"],
  "/admin/leads": ["leads.read"],
  "/admin/audit-logs": ["audit.read"],
  "/admin/workflows": ["workflows.read"],
  "/admin/platform/security": ["security.read"],
  "/admin/platform/operations": ["operations.read"],
  "/admin/platform/privacy": ["retention.read"],
  "/admin/platform/workflows": ["workflows.read"],
  "/admin/platform/usage": ["usage.read"],
  "/admin/platform/storage": ["storage.read"],
  "/admin/platform/assessment": ["assessment.read", "assessment.manage"],
  "/system-health": ["operations.read"],
};

export function canOpenWorkspacePath(user: User, path: string) {
  const required = workspacePermissions[path];
  return !required || hasAnyPermission(user, required);
}
