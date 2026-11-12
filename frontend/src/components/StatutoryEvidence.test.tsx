import { afterEach, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { PfBatchPanel } from "./PfBatchPanel";
import { StatutoryDashboardPanel } from "./StatutoryDashboardPanel";

const verification = {
  local_only: true, filing_status: "UNVERIFIED", payment_status: "UNVERIFIED",
  government_filing_verified: false, provider_payment_verified: false,
};

afterEach(() => vi.unstubAllGlobals());

it("marks local portal readiness without claiming filing or payment and accepts the additive response fields", async () => {
  let status = "CHALLAN_READY";
  const requests: { url: string; method: string; body: unknown }[] = [];
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input), method = init?.method || "GET";
    requests.push({ url, method, body: init?.body });
    if (method === "POST") status = "PORTAL_SUBMISSION_READY";
    const batch = {
      id: "batch", period_year: 2026, period_month: 10, status, ...verification,
      errors: 0, totals: { challan: { total_payable: 100, status: "READY_FOR_PAYMENT", provider_payment_verified: false } },
    };
    const response = url.endsWith("monthly-batches") ? { items: [batch] } : { ...batch, rows: [], errors: [] };
    return new Response(JSON.stringify(response), { status: 200 });
  }));
  render(<PfBatchPanel visible />);
  fireEvent.click(await screen.findByRole("button", { name: "Mark portal-ready" }));
  expect(await screen.findByRole("cell", { name: "portal submission ready" })).toBeInTheDocument();
  expect(screen.getByRole("columnheader", { name: "Local preparation" })).toBeInTheDocument();
  expect(screen.getAllByRole("cell", { name: "Not verified" })).toHaveLength(2);
  expect(await screen.findByText(/Local preparation only; provider payment is unverified/)).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: /filed|paid|mark portal-ready/i })).not.toBeInTheDocument();
  expect(requests.filter((request) => request.method === "POST")).toEqual([
    { url: "/api/statutory/pf/monthly-batches/batch/portal-submission-ready", method: "POST", body: undefined },
  ]);
});

it("keeps portal-ready PF in the pending evidence list after refresh", async () => {
  let todoCalls = 0;
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    let result: unknown = { items: [] };
    if (url.endsWith("dashboard")) result = { pf_batch_status: { PORTAL_SUBMISSION_READY: 1 } };
    if (url.endsWith("calendar")) result = { year: 2026, holidays: [], pf_periods: [] };
    if (url.endsWith("todo")) {
      todoCalls++;
      result = { items: [{ id: "batch", type: "PF_BATCH", title: "PF 2026-10", status: "PORTAL_SUBMISSION_READY", ...verification }] };
    }
    return new Response(JSON.stringify(result), { status: 200 });
  }));
  render(<StatutoryDashboardPanel visible />);
  const pending = await screen.findByRole("region", { name: "PF filing evidence pending" });
  expect(within(pending).getByText("PF 2026-10")).toBeInTheDocument();
  expect(within(pending).getByText("Government filing: not verified · Payment: not verified")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Refresh statutory status" }));
  await waitFor(() => expect(todoCalls).toBe(2));
  expect(within(pending).getByText("portal submission ready")).toBeInTheDocument();
});

it("does not report an inaccessible pending queue as zero outstanding items", async () => {
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    if (url.endsWith("todo")) return new Response(JSON.stringify({ detail: "Permission required: documents.read" }), { status: 403 });
    const result = url.endsWith("calendar") ? { year: 2026, holidays: [], pf_periods: [] } : { items: [] };
    return new Response(JSON.stringify(result), { status: 200 });
  }));
  render(<StatutoryDashboardPanel visible />);
  expect(await screen.findByRole("alert")).toHaveTextContent("Permission required: documents.read");
  const row = screen.getByText("Pending statutory to-do items").parentElement!;
  expect(within(row).getByText("unavailable")).toBeInTheDocument();
  expect(within(row).queryByText("0")).not.toBeInTheDocument();
});
