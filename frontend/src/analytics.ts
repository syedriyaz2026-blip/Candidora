import { siteConfig } from "./siteConfig";

export type MarketingEventName =
  | "marketing_page_view"
  | "cta_click"
  | "candidate_registration_click"
  | "company_contact_click"
  | "agency_contact_click"
  | "pricing_view"
  | "job_search"
  | "job_detail_view"
  | "application_cta"
  | "contact_form_submission";

type ConsentState = "granted" | "denied" | "unset";
type SafeValue = string | number | boolean;

const CONSENT_KEY = "candidora-marketing-analytics-consent";
const EVENT_KEY_ALLOWLIST = new Set(["page", "target", "work_mode", "has_query", "job_id", "audience"]);
let memoryConsent: ConsentState = "unset";

export function getAnalyticsConsent(): ConsentState {
  if (typeof window === "undefined") return "unset";
  try {
    const value = window.localStorage?.getItem(CONSENT_KEY);
    if (value === "granted" || value === "denied") return value;
  } catch {
    // Some privacy-focused browsers disable localStorage; memory consent still works for the session.
  }
  return memoryConsent;
}

export function setAnalyticsConsent(value: Exclude<ConsentState, "unset">) {
  memoryConsent = value;
  try {
    if (typeof window !== "undefined") window.localStorage?.setItem(CONSENT_KEY, value);
  } catch {
    // Consent remains in memory when persistent storage is unavailable.
  }
}

function safeProperties(properties: Record<string, SafeValue>) {
  return Object.fromEntries(
    Object.entries(properties)
      .filter(([key, value]) => EVENT_KEY_ALLOWLIST.has(key) && ["string", "number", "boolean"].includes(typeof value))
      .slice(0, 10),
  );
}

export function trackMarketingEvent(event: MarketingEventName, properties: Record<string, SafeValue> = {}) {
  if (getAnalyticsConsent() !== "granted" || typeof window === "undefined") return false;
  const payload = {
    event,
    properties: safeProperties(properties),
    path: window.location.pathname,
    occurred_at: new Date().toISOString(),
  };

  // The default is an in-page event so the site has no hidden third-party
  // tracking. Deployments may opt into a first-party/edge collector explicitly.
  window.dispatchEvent(new CustomEvent("candidora:marketing-event", { detail: payload }));
  if (!siteConfig.analyticsEndpoint) return true;
  const body = JSON.stringify(payload);
  try {
    if (navigator.sendBeacon) {
      navigator.sendBeacon(siteConfig.analyticsEndpoint, new Blob([body], { type: "application/json" }));
    } else {
      void fetch(siteConfig.analyticsEndpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body,
        keepalive: true,
        credentials: "omit",
      });
    }
  } catch {
    // Analytics must never interrupt navigation or conversion actions.
  }
  return true;
}
