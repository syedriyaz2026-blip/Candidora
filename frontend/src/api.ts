export type Row = {
  id: string;
  created_at: string;
  updated_at: string;
  [key: string]: any;
};
export type User = {
  id: string;
  name: string;
  email: string;
  is_admin: boolean;
  account_type?: "candidate" | "agency" | "company" | "super_admin";
  role?: string;
  primary_role?: string;
  organization_id?: string;
  permissions?: string[];
};
let csrf = "";
export function setCsrf(value: string) {
  csrf = value;
}

export async function api<T = any>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const response = await fetch("/api" + path, {
    ...options,
    credentials: "include",
    headers: {
      ...(options.body instanceof FormData
        ? {}
        : { "Content-Type": "application/json" }),
      ...(csrf ? { "X-CSRF-Token": csrf } : {}),
      ...options.headers,
    },
  });
  const result = await response.json().catch(() => ({}));
  if (!response.ok) {
    if (
      response.status === 401 &&
      typeof window !== "undefined" &&
      !path.startsWith("/auth/login") &&
      !path.startsWith("/auth/register")
    ) {
      window.dispatchEvent(new CustomEvent("jobagent:session-expired"));
    }
    const detail = Array.isArray(result.detail)
      ? result.detail
          .map((e: any) => `${e.loc.slice(1).join(".")}: ${e.msg}`)
          .join("; ")
      : result.detail;
    throw new Error(detail || `Request failed (${response.status})`);
  }
  return result as T;
}
export function send<T = any>(path: string, body?: unknown, method = "POST") {
  return api<T>(path, {
    method,
    ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
  });
}
export function parseInstant(value?: string | null) {
  if (!value) return null;
  const hasOffset = /(?:Z|[+-]\d{2}:?\d{2})$/i.test(value);
  const instant = new Date(hasOffset ? value : value + "Z");
  return Number.isNaN(instant.getTime()) ? null : instant;
}

export function dateTimeLocalToIso(value: string | null | undefined) {
  if (!value) return null;
  const instant = new Date(value);
  return Number.isNaN(instant.getTime()) ? null : instant.toISOString();
}

export function toDateTimeLocal(value?: string | null) {
  const instant = parseInstant(value);
  if (!instant) return "";
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${instant.getFullYear()}-${pad(instant.getMonth() + 1)}-${pad(instant.getDate())}T${pad(instant.getHours())}:${pad(instant.getMinutes())}`;
}

export function date(value?: string | null, withTime = false) {
  if (!value) return "—";
  const instant = parseInstant(value);
  if (!instant) return "—";
  return instant.toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    ...(withTime ? { hour: "2-digit", minute: "2-digit" } : {}),
  });
}
export function list(value: string) {
  return value
    .split(",")
    .map((v) => v.trim())
    .filter(Boolean);
}
export function money(value?: number | null, currency = "INR") {
  if (value == null) return "Not disclosed";
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency,
    notation: "compact",
    maximumFractionDigits: 1,
  }).format(value);
}

export const adminApi = {
  listUsers: (params?: { role?: string; organization_id?: string; agency_id?: string; active?: boolean; page?: number; page_size?: number }) =>
    api(`/admin/users`, { method: "POST", body: JSON.stringify(params) }),
  getUser: (userId: string) => api(`/admin/users/${userId}`),
  createUser: (data: any) => send("/admin/users", data),
  updateUser: (userId: string, data: any) => api(`/admin/users/${userId}`, { method: "PUT", body: JSON.stringify(data) }),
  deleteUser: (userId: string) => api(`/admin/users/${userId}`, { method: "DELETE" }),
  resetPassword: (userId: string, newPassword: string) => send(`/admin/users/${userId}/reset-password`, { new_password: newPassword }),
  addUserRole: (userId: string, data: any) => send(`/admin/users/${userId}/roles`, data),
  removeUserRole: (userId: string, roleName: string, scopeType?: string, scopeId?: string) =>
    api(`/admin/users/${userId}/roles/${roleName}`, { method: "DELETE", body: JSON.stringify({ scope_type: scopeType, scope_id: scopeId }) }),

  listOrganizations: (params?: { status?: string; page?: number; page_size?: number }) =>
    api(`/admin/organizations`, { method: "POST", body: JSON.stringify(params) }),
  getOrganization: (orgId: string) => api(`/admin/organizations/${orgId}`),
  createOrganization: (data: any) => send("/admin/organizations", data),
  updateOrganization: (orgId: string, data: any) => api(`/admin/organizations/${orgId}`, { method: "PUT", body: JSON.stringify(data) }),
  deleteOrganization: (orgId: string) => api(`/admin/organizations/${orgId}`, { method: "DELETE" }),

  listAgencies: (params?: { status?: string; page?: number; page_size?: number }) =>
    api(`/admin/agencies`, { method: "POST", body: JSON.stringify(params) }),
  createAgency: (data: any) => send("/admin/agencies", data),
  verifyAgency: (agencyId: string, data: any) => send(`/admin/agencies/${agencyId}/verify`, data),

  getAuditLogs: (params?: { user_id?: string; action?: string; page?: number; page_size?: number }) =>
    api(`/admin/audit-logs`, { method: "POST", body: JSON.stringify(params) }),

  listAdminScopes: (adminUserId?: string) => api(`/admin/admin-scopes`, { method: "POST", body: JSON.stringify({ admin_user_id: adminUserId }) }),
  assignAdminScope: (data: any) => send("/admin/admin-scopes", data),
  removeAdminScope: (scopeId: string) => api(`/admin/admin-scopes/${scopeId}`, { method: "DELETE" }),

  getRbacConfig: () => api("/admin/rbac-config"),
  listRoles: () => api("/admin/roles"),
  listPermissions: () => api("/admin/permissions"),
};

export function hasPermission(user: User | null, permission: string): boolean {
  if (!user) return false;
  if (user.permissions && user.permissions.includes(permission)) return true;
  if (hasRole(user, "super_admin")) return true;
  return false;
}

export function hasAnyPermission(user: User | null, permissions: string[]): boolean {
  if (!user) return false;
  if (hasRole(user, "super_admin")) return true;
  if (user.permissions) {
    return permissions.some(p => user.permissions!.includes(p));
  }
  return false;
}

export function hasRole(user: User | null, role: string): boolean {
  if (!user) return false;
  return user.primary_role === role || user.role === role;
}

export function isSuperAdmin(user: User | null): boolean {
  return hasRole(user, "super_admin");
}

export function isAdmin(user: User | null): boolean {
  return hasRole(user, "admin") || isSuperAdmin(user);
}

export function isCompanyUser(user: User | null): boolean {
  return hasRole(user, "company_user") || hasRole(user, "company_admin") || hasRole(user, "hr_admin") || hasRole(user, "manager") || isAdmin(user);
}

export function isEmployee(user: User | null): boolean {
  return hasRole(user, "employee");
}

export function isAgencyUser(user: User | null): boolean {
  return hasRole(user, "agency_user") || hasRole(user, "agency_admin") || hasRole(user, "agency_recruiter") || isAdmin(user);
}

export const aiApi = {
  analyzeResume: (resumeId: string) => api("/ai/resume/analyze", { method: "POST", body: JSON.stringify({ resume_id: resumeId }) }),
  analyzeJobMatch: (jobId: string, roleId: string) => api("/ai/jobs/" + jobId + "/match", { method: "POST", body: JSON.stringify({ role_id: roleId }) }),
  prepareInterview: (jobId: string, roleId: string) => api("/ai/interview/prepare", { method: "POST", body: JSON.stringify({ job_id: jobId, role_id: roleId }) }),
  getCareerAdvice: (data: { target_roles: string[]; resume_id?: string }) => api("/ai/career/advice", { method: "POST", body: JSON.stringify(data) }),
  compareResumes: (resumeIds: string[]) => api("/ai/resume/compare?resume_ids=" + encodeURIComponent(resumeIds.join(","))),
};

export const billingApi = {
  getSubscription: () => api("/billing/subscription"),
  getPlans: (entityType?: string) => api("/billing/plans" + (entityType ? "?entity_type=" + entityType : "")),
  createSubscription: (planId: string, billingCycle?: string) => api("/billing/subscription", { method: "POST", body: JSON.stringify({ plan_id: planId, billing_cycle: billingCycle || "monthly" }) }),
  cancelSubscription: (immediate: boolean = false) => api("/billing/subscription/cancel", { method: "POST", body: JSON.stringify({ immediate }) }),
  changePlan: (planId: string, prorate: boolean = true) => api("/billing/subscription/change-plan", { method: "POST", body: JSON.stringify({ new_plan_id: planId, prorate }) }),
  listInvoices: (params?: { status?: string; page?: number; page_size?: number }) => api("/billing/invoices", { method: "POST", body: JSON.stringify(params || {}) }),
  getInvoice: (invoiceId: string) => api("/billing/invoices/" + invoiceId),
  payInvoice: (invoiceId: string, data: { amount: number; currency: string; payment_method: string; transaction_id?: string }) => api("/billing/invoices/" + invoiceId + "/pay", { method: "POST", body: JSON.stringify(data) }),
  getUsage: () => api("/billing/usage"),
};
