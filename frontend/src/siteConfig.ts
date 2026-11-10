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
    summary: "Profiles, resume versions, preparation, applications, and the next clear step.",
    href: "/for-candidates",
    status: "PUBLIC OVERVIEW",
  },
  {
    id: "recruitment",
    label: "Recruitment operations",
    kicker: "COMPANY HIRING",
    summary: "Role context, candidate review, interviews, approvals, and a traceable hire handoff.",
    href: "/for-companies",
    status: "PUBLIC OVERVIEW",
  },
  {
    id: "agency",
    label: "Agency collaboration",
    kicker: "AGENCY WORK",
    summary: "Source, submit, coordinate, and keep candidate-to-company work in view.",
    href: "/for-agencies",
    status: "PUBLIC OVERVIEW",
  },
  {
    id: "people",
    label: "HR & employee operations",
    kicker: "PEOPLE OPERATIONS",
    summary: "Onboarding, employee self-service, leave, attendance, and everyday people workflows.",
    href: "/hr-platform",
    status: "PUBLIC OVERVIEW",
  },
  {
    id: "payroll",
    label: "Payroll & compliance",
    kicker: "CONTROLLED OPERATIONS",
    summary: "Payroll preparation, statutory workflows, approvals, evidence, and access boundaries.",
    href: "/payroll-compliance",
    status: "PUBLIC OVERVIEW",
  },
  {
    id: "governance",
    label: "Protected workflows",
    kicker: "GOVERNANCE",
    summary: "Authentication, role-based access, audit trails, and explicit handoffs for sensitive work.",
    href: "/features",
    status: "PUBLIC OVERVIEW",
  },
] as const;

export function contactHref(subject = "Candidora enquiry") {
  if (!siteConfig.contactEmail) return "";
  return `mailto:${siteConfig.contactEmail}?subject=${encodeURIComponent(subject)}`;
}
