import { afterEach, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { PayrollRegister } from "./PayrollRegister";
import { PfBatchPanel } from "./PfBatchPanel";
import { PfBatchDownloadsPanel } from "./PfBatchDownloadsPanel";
import { OneTimeStatutoryPanel } from "./OneTimeStatutoryPanel";
import { EmployeePfProfilePanel } from "./EmployeePfProfilePanel";
import { ItDeclarationPanel } from "./ItDeclarationPanel";

function mockApi(get: (url: string, method: string) => unknown) {
  const requests: { url: string; method: string; body: any }[] = [];
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input), method = init?.method || "GET";
    requests.push({ url, method, body: init?.body ? JSON.parse(String(init.body)) : null });
    return new Response(JSON.stringify(get(url, method)), { status: 200, headers: { "Content-Type": "application/json" } });
  }));
  return requests;
}
afterEach(() => vi.unstubAllGlobals());

it("corrects a failed PF batch with PUT and keeps the configured rates", async () => {
  const row = { id: "batch", period_year: 2026, period_month: 10, status: "VALIDATION_FAILED", errors: 1 };
  const requests = mockApi((url) => url.endsWith("/batch") ? { ...row, rows: [{ employee_number: "E1", gross_basic_monthly: 10000, working_days: 26, rules: { employee_rate: 0.1, employer_rate: 0.1, eps_rate: 0.04 } }], errors: [{ row: 2, employee_number: "E1", errors: ["Duplicate employee number"] }] } : { items: [row] });
  render(<PfBatchPanel visible />);
  fireEvent.click(await screen.findByRole("button", { name: "Review / correct" }));
  expect(await screen.findByText(/Duplicate employee number/)).toBeInTheDocument();
  expect(screen.getByLabelText("EPS rate")).toHaveValue(0.04);
  fireEvent.click(screen.getByRole("button", { name: "Save corrected batch" }));
  await waitFor(() => expect(requests).toContainEqual(expect.objectContaining({ url: "/api/statutory/pf/monthly-batches/batch", method: "PUT", body: expect.objectContaining({ eps_rate: 0.04, employer_rate: 0.1 }) })));
});

it("only offers the ZIP once the challan is ready", async () => {
  mockApi(() => ({ items: [{ id: "batch", period_year: 2026, period_month: 10, status: "WORKING_GENERATED" }] }));
  render(<PfBatchDownloadsPanel visible />);
  expect(await screen.findByRole("button", { name: "ECR" })).toBeInTheDocument();
  expect(screen.queryByRole("button", { name: "Activity ZIP" })).not.toBeInTheDocument();
});

it("records one-time fees and invoice reconciliation through the existing APIs", async () => {
  const row = { id: "projection", name: "License", state: "DRAFT", amount: 100, fees: [] };
  const requests = mockApi(() => ({ items: [row] }));
  render(<OneTimeStatutoryPanel visible />);
  fireEvent.click(await screen.findByRole("button", { name: "Manage License" }));
  fireEvent.change(screen.getByLabelText("Fee amount"), { target: { value: "50" } });
  fireEvent.change(screen.getByLabelText("Fee reference"), { target: { value: "REF-1" } });
  fireEvent.click(screen.getByRole("button", { name: "Record fee" }));
  await waitFor(() => expect(requests).toContainEqual(expect.objectContaining({ url: "/api/statutory/one-time/projections/projection/fees", method: "POST", body: { fee_type: "GOVERNMENT", amount: 50, reference: "REF-1" } })));
  await waitFor(() => expect(screen.getByRole("button", { name: "Save invoice" })).not.toBeDisabled());
  fireEvent.change(screen.getByLabelText("Invoice number"), { target: { value: "INV-1" } });
  fireEvent.change(screen.getByLabelText("Invoice reconciliation"), { target: { value: "RECONCILED" } });
  fireEvent.click(screen.getByRole("button", { name: "Save invoice" }));
  await waitFor(() => expect(requests).toContainEqual(expect.objectContaining({ url: "/api/statutory/one-time/projections/projection/invoice", method: "PUT", body: expect.objectContaining({ number: "INV-1", amount: 100, reconciliation: "RECONCILED" }) })));
});

it("requires a user-entered payment reference and sends it to payroll", async () => {
  const requests = mockApi((url) => ({ items: url.endsWith("/runs") ? [{ id: "run", status: "APPROVED", period_start: "2026-10-01", period_end: "2026-10-31" }] : [] }));
  render(<PayrollRegister visible />);
  fireEvent.click(await screen.findByRole("button", { name: "Record payment" }));
  expect(requests.filter((request) => request.method === "POST")).toHaveLength(0);
  await waitFor(() => expect(screen.getByRole("button", { name: "Record payment" })).not.toBeDisabled());
  fireEvent.change(screen.getByLabelText("Payroll decision note or payment reference"), { target: { value: "BANK-REFERENCE-1" } });
  fireEvent.click(screen.getByRole("button", { name: "Record payment" }));
  await waitFor(() => expect(requests).toContainEqual({ url: "/api/people/payroll/runs/run/decision", method: "POST", body: { decision: "PAID", note: "BANK-REFERENCE-1" } }));
});

it("exposes recalculation for reopened payroll", async () => {
  const requests = mockApi((url) => ({ items: url.endsWith("/runs") ? [{ id: "run", status: "REOPENED", period_start: "2026-10-01", period_end: "2026-10-31" }] : [] }));
  render(<PayrollRegister visible />);
  fireEvent.click(await screen.findByRole("button", { name: "Recalculate" }));
  await waitFor(() => expect(requests).toContainEqual(expect.objectContaining({ url: "/api/people/payroll/runs/run/calculate", method: "POST" })));
});

it("loads existing PF details before editing another field", async () => {
  mockApi(() => ({ items: [{ id: "profile", employee_id: "employee", uan: "UAN-1", pf_number: "PF-1", esi_number: "ESI-1", pf_eligible: false }] }));
  render(<EmployeePfProfilePanel visible employees={[{ id: "employee", employee_number: "E1", created_at: "2026-10-01", updated_at: "2026-10-01" }]} />);
  await screen.findByText("UAN-1");
  fireEvent.change(screen.getByLabelText("PF employee"), { target: { value: "employee" } });
  expect(screen.getByLabelText("UAN")).toHaveValue("UAN-1");
  expect(screen.getByLabelText("ESI number")).toHaveValue("ESI-1");
  expect(screen.getByLabelText("PF eligible")).not.toBeChecked();
});

it("releases approved IT declarations for local payroll processing", async () => {
  const requests = mockApi(() => ({ items: [{ id: "declaration", employee_id: "employee", financial_year: "2026-27", status: "APPROVED" }] }));
  render(<ItDeclarationPanel visible />);
  fireEvent.click(await screen.findByRole("button", { name: "Release for payroll" }));
  await waitFor(() => expect(requests).toContainEqual(expect.objectContaining({ url: "/api/people/payroll/income-tax/it-release", method: "POST", body: expect.objectContaining({ declaration_id: "declaration" }) })));
});
