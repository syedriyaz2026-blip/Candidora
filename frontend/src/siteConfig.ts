const viteEnv = (import.meta as ImportMeta & { env?: Record<string, string | undefined> }).env || {};

export const siteConfig = {
  contactEmail: (viteEnv.VITE_CONTACT_EMAIL || "").trim(),
  analyticsEndpoint: (viteEnv.VITE_ANALYTICS_ENDPOINT || "").trim(),
};

/**
 * Public-safe platform manifest shared by the marketing surface and the
 * feature overview. Keep this capability-level only: tenant records,
 * employee data, counts, and operational status never belong in public UI.
 */
export const publicPlatformSurfaces = [
  {
    id: "candidate",
    label: "Candidate workspace",
    kicker: "CANDIDATE WORK",
    summary: "Manage your profile, resume versions, interview preparation, applications, and next steps.",
    href: "/for-candidates",
    status: "CAPABILITY 01",
  },
  {
    id: "recruitment",
    label: "Recruitment operations",
    kicker: "COMPANY HIRING",
    summary: "Align job requirements, candidate review, interviews, approvals, offers, and the HR handoff.",
    href: "/for-companies",
    status: "CAPABILITY 02",
  },
  {
    id: "agency",
    label: "Agency collaboration",
    kicker: "AGENCY WORK",
    summary: "Manage sourcing, candidate consent, client submissions, interviews, placements, and billing context.",
    href: "/for-agencies",
    status: "CAPABILITY 03",
  },
  {
    id: "people",
    label: "HR & employee operations",
    kicker: "PEOPLE OPERATIONS",
    summary: "Move from accepted offer to onboarding, attendance, leave, employee requests, and HR records.",
    href: "/hr-platform",
    status: "CAPABILITY 04",
  },
  {
    id: "payroll",
    label: "Payroll & compliance",
    kicker: "CONTROLLED OPERATIONS",
    summary: "Prepare payroll and statutory work with approvals, evidence, documents, and clear access boundaries.",
    href: "/payroll-compliance",
    status: "CAPABILITY 05",
  },
  {
    id: "governance",
    label: "Protected workflows",
    kicker: "GOVERNANCE",
    summary: "Protect sensitive workflows with authentication, role-based permissions, audit trails, and explicit handoffs.",
    href: "/features",
    status: "CAPABILITY 06",
  },
] as const;

/** Capability-level inventory of the signed-in workspace, written for public
 * product education. It intentionally contains module names only, never live
 * records, tenant counts, or operational telemetry. */
export const publicPlatformModuleGroups = [
  {
    id: "candidate",
    eyebrow: "CANDIDATE WORKSPACE",
    label: "Candidate journey",
    description: "Everything a candidate needs to move from profile setup to a well-prepared application and a clear next step.",
    href: "/for-candidates",
    modules: ["Overview", "Discover jobs", "Job roles", "Applications", "Messages", "Automation", "Resumes", "Job sources", "Contacts", "Email outreach", "Schedules", "Profile", "Connections", "Billing & subscription", "Lifecycle", "Onboarding", "Privacy & sharing"],
  },
  {
    id: "recruitment",
    eyebrow: "HIRING & RECRUITMENT",
    label: "Hiring operations",
    description: "A structured route from job definition to candidate review, interview evidence, approval, offer, and onboarding.",
    href: "/for-companies",
    modules: ["Job roles", "Job postings", "Candidate applications", "Interview panels", "Scorecards & feedback", "Offer approvals", "Agency collaboration", "Job lifecycle", "Candidate-to-employee handoff"],
  },
  {
    id: "agency",
    eyebrow: "AGENCY DELIVERY",
    label: "Recruitment agency operations",
    description: "Manage agency delivery with the controls needed for recruiter assignment, candidate consent, client submissions, placements, and billing.",
    href: "/for-agencies",
    modules: ["Agency profile", "Jobs", "Recruiter team", "Recruiter assignments", "Candidate database", "Consent requests", "Client submissions", "Interview workflow", "Placements", "Client contracts", "Invoices", "Agency metrics"],
  },
  {
    id: "people",
    eyebrow: "PEOPLE OPERATIONS",
    label: "HR & employee operations",
    description: "Carry the accepted hire into employee records, organization structure, approvals, attendance, leave, performance, and exit work.",
    href: "/hr-platform",
    modules: ["Employee master", "Organization", "Onboarding review", "Employee documents", "Attendance", "Leave", "Shifts", "Employee self-service", "Performance", "Reports", "Approvals", "Audit trail", "Exit & final settlement", "Launch readiness"],
  },
  {
    id: "payroll",
    eyebrow: "PAYROLL & COMPLIANCE",
    label: "Payroll and statutory operations",
    description: "Prepare salary, statutory contributions, tax declarations, documents, and compliance reviews with evidence at each step.",
    href: "/payroll-compliance",
    modules: ["Salary structures", "Payroll runs", "Payroll adjustments", "Advances & loans", "Payslip history", "PF & ESI profiles", "PF batches", "Tax declarations", "Tax proofs", "Compliance documents", "Statutory configuration", "Compliance review", "Audit evidence"],
  },
  {
    id: "governance",
    eyebrow: "ADMINISTRATION & GOVERNANCE",
    label: "Platform control",
    description: "Give authorized administrators a clear view of access, organizations, CRM leads, workflows, privacy, storage, and service health.",
    href: "/features",
    modules: ["Platform control center", "User management", "Organizations", "Agencies", "CRM leads", "Security operations", "Service operations", "Privacy & retention", "Workflow governance", "Usage & entitlements", "Storage", "Audit logs", "System health"],
  },
] as const;

export function contactHref(subject = "Candidora enquiry") {
  if (!siteConfig.contactEmail) return "";
  return `mailto:${siteConfig.contactEmail}?subject=${encodeURIComponent(subject)}`;
}
