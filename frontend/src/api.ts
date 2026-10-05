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
  account_type?: "candidate" | "agency" | "super_admin";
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
