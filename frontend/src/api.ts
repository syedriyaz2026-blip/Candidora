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
  candidate_status?: string;
  employee_status?: string;
  role?: string;
  primary_role?: string;
  portal?: "candidate" | "agency" | "company" | "employee" | "admin";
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
  const headers = new Headers(options.headers);
  const isFormData = typeof FormData !== "undefined" && options.body instanceof FormData;
  if (options.body !== undefined && !isFormData && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (csrf && !headers.has("X-CSRF-Token")) headers.set("X-CSRF-Token", csrf);
  const response = await fetch("/api" + path, {
    ...options,
    credentials: "include",
    headers,
  });
  const result = await response.json().catch(() => ({}));
  if (!response.ok) {
    if (
      response.status === 401 &&
      typeof window !== "undefined" &&
      !path.startsWith("/auth/me") &&
      !path.startsWith("/auth/login") &&
      !path.startsWith("/auth/register")
    ) {
      window.dispatchEvent(new CustomEvent("jobagent:session-expired"));
    }
    const detail = Array.isArray(result.detail)
      ? result.detail
          .map((e: any) => `${e.loc.slice(1).join(".")}: ${e.msg}`)
          .join("; ")
      : typeof result.detail === "string"
        ? result.detail
        : result.detail?.message;
    throw new Error(detail || `Request failed (${response.status})`);
  }
  return result as T;
}

export function withQuery(
  path: string,
  params?: Record<string, string | number | boolean | null | undefined>,
) {
  const query = new URLSearchParams();
  Object.entries(params || {}).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") {
      query.set(key, String(value));
    }
  });
  const encoded = query.toString();
  return encoded ? `${path}?${encoded}` : path;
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
  getPlatformDashboard: () => api("/admin/platform/dashboard"),
  listSecurityEvents: (params?: { severity?: string; event_type?: string; resolution_status?: string; page?: number; page_size?: number }) =>
    api(withQuery("/admin/security/events", params)),
  resolveSecurityEvent: (eventId: string, data: { status: string; action_taken?: string; notes?: string }) =>
    send(`/admin/security/events/${eventId}/resolution`, data),
  getOperationsHealth: () => api("/admin/operations/health"),
  listOperationJobs: (params?: { status?: string; page?: number; page_size?: number }) => api(withQuery("/admin/operations/jobs", params)),
  getStorageOperations: () => api("/admin/operations/storage"),
  reconcileStorage: (dryRun = true, limit = 500) =>
    api(withQuery("/admin/operations/storage/reconcile", { dry_run: dryRun, limit }), { method: "POST" }),
  getRetentionReport: () => api("/admin/privacy/retention-report"),
  runRetentionSweep: (dryRun = true) =>
    api(withQuery("/admin/privacy/retention-sweep", { dry_run: dryRun }), { method: "POST" }),
  listWorkflows: () => api("/admin/workflows"),
  getUsageEntitlement: (subscriberType: "organization" | "agency" | "user", subscriberId: string) =>
    api(`/admin/usage/entitlements/${subscriberType}/${subscriberId}`),
  reviewWorkflow: (workflowId: string, data: unknown) => send(`/admin/workflows/${workflowId}/review`, data),
  listUsers: (params?: { role?: string; organization_id?: string; agency_id?: string; active?: boolean; page?: number; page_size?: number }) =>
    api(withQuery("/admin/users", params)),
  getUser: (userId: string) => api(`/admin/users/${userId}`),
  createUser: (data: any) => send("/admin/users", data),
  updateUser: (userId: string, data: any) => api(`/admin/users/${userId}`, { method: "PUT", body: JSON.stringify(data) }),
  deleteUser: (userId: string) => api(`/admin/users/${userId}`, { method: "DELETE" }),
  resetPassword: (userId: string, newPassword: string) => send(`/admin/users/${userId}/reset-password`, { new_password: newPassword }),
  addUserRole: (userId: string, data: any) => send(`/admin/users/${userId}/roles`, data),
  removeUserRole: (userId: string, roleName: string, scopeType?: string, scopeId?: string) =>
    api(withQuery(`/admin/users/${userId}/roles/${roleName}`, { scope_type: scopeType, scope_id: scopeId }), { method: "DELETE" }),

  listOrganizations: (params?: { status?: string; page?: number; page_size?: number }) =>
    api(withQuery("/admin/organizations", params)),
  getOrganization: (orgId: string) => api(`/admin/organizations/${orgId}`),
  createOrganization: (data: any) => send("/admin/organizations", data),
  updateOrganization: (orgId: string, data: any) => api(`/admin/organizations/${orgId}`, { method: "PUT", body: JSON.stringify(data) }),
  deleteOrganization: (orgId: string) => api(`/admin/organizations/${orgId}`, { method: "DELETE" }),

  listAgencies: (params?: { status?: string; page?: number; page_size?: number }) =>
    api(withQuery("/admin/agencies", params)),
  createAgency: (data: any) => send("/admin/agencies", data),
  verifyAgency: (agencyId: string, data: any) => send(`/admin/agencies/${agencyId}/verify`, data, "PUT"),

  getAuditLogs: (params?: { user_id?: string; action?: string; page?: number; page_size?: number }) =>
    api(withQuery("/admin/audit-logs", params)),

  listAdminScopes: (adminUserId?: string) => api(withQuery("/admin/admin-scopes", { admin_user_id: adminUserId })),
  assignAdminScope: (data: any) => send("/admin/admin-scopes", data),
  removeAdminScope: (scopeId: string) => api(`/admin/admin-scopes/${scopeId}`, { method: "DELETE" }),

  getRbacConfig: () => api("/admin/rbac-config"),
  listRoles: () => api("/admin/roles"),
  listPermissions: () => api("/admin/permissions"),
  createWorkflow: (data: unknown) => send("/admin/workflows", data),
  updateWorkflow: (workflowId: string, data: unknown) => send(`/admin/workflows/${workflowId}`, data, "PUT"),
  decideWorkflow: (workflowId: string, status: "ACTIVATE" | "PAUSE" | "RETIRE") =>
    send(`/admin/workflows/${workflowId}/decision`, { status }),
  listLeads: (params?: { status?: string; lead_type?: string; search?: string; page?: number; page_size?: number }) =>
    api(withQuery("/admin/leads", params)),
  getLeadSummary: () => api("/admin/leads/summary"),
  updateLead: (leadId: string, data: unknown) => api(`/admin/leads/${leadId}`, { method: "PATCH", body: JSON.stringify(data) }),
  addLeadActivity: (leadId: string, data: unknown) => send(`/admin/leads/${leadId}/activities`, data),
};

export function workflowDefinitionPayload(workflow: {
  name: string;
  trigger: string;
  steps: unknown[];
  policy: Record<string, unknown>;
}) {
  return {
    name: workflow.name,
    trigger: workflow.trigger,
    definition: { steps: workflow.steps },
    policy: workflow.policy,
  };
}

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
  listInvoices: (params?: { status?: string; page?: number; page_size?: number }) => api(withQuery("/billing/invoices", params)),
  getInvoice: (invoiceId: string) => api("/billing/invoices/" + invoiceId),
  payInvoice: (invoiceId: string, data: { amount: number; currency: string; payment_method: string; transaction_id?: string }) => api("/billing/invoices/" + invoiceId + "/pay", { method: "POST", body: JSON.stringify(data) }),
  getUsage: () => api("/billing/usage"),
};
