const viteEnv = (import.meta as ImportMeta & { env?: Record<string, string | undefined> }).env || {};

export const siteConfig = {
  contactEmail: (viteEnv.VITE_CONTACT_EMAIL || "").trim(),
  analyticsEndpoint: (viteEnv.VITE_ANALYTICS_ENDPOINT || "").trim(),
};

export function contactHref(subject = "Candidora enquiry") {
  if (!siteConfig.contactEmail) return "";
  return `mailto:${siteConfig.contactEmail}?subject=${encodeURIComponent(subject)}`;
}
