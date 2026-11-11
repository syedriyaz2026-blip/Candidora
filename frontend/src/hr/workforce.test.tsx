import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { SelfServiceClockPanel } from "../components/SelfServiceClockPanel";
import { SelfServiceWorkforcePanel } from "../components/SelfServiceWorkforcePanel";
import { HRWorkspace } from "../pages/HR";
import { HR_TABS } from "./tabs";

type Request = { url: string; method: string; body?: unknown };
function mockApi(resolve: (request: Request) => unknown) {
  const requests: Request[] = [];
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const request = { url: String(input), method: init?.method || "GET", body: typeof init?.body === "string" ? JSON.parse(init.body) : undefined };
    requests.push(request);
    return new Response(JSON.stringify(resolve(request)), { status: 200, headers: { "Content-Type": "application/json" } });
  }));
  return requests;
}
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });
const workforce = {
  attendance: [{ id: "att-1", work_date: "2026-11-01", status: "ABSENT", hours: 0 }],
  attendance_regularizations: [],
  leave_requests: [{ id: "leave-1", start_date: "2026-11-02", end_date: "2026-11-02", days: 1, status: "PENDING" }],
  performance_reviews: [{ id: "review-1", cycle_id: "cycle-1", goals: { delivery: "Ship" }, rating: null, status: "DRAFT" }],
  exit_cases: [{ id: "exit-1", last_working_day: "2026-12-01", status: "PENDING" }],
  assets: [{ id: "asset-1", asset_code: "LAP-01", asset_type: "Laptop", status: "ISSUED" }],
  shifts: [{ id: "shift-1", name: "Day shift", start_time: "09:00", end_time: "18:00", effective_from: "2026-01-01", effective_to: null }],
};

describe("employee workforce connectivity", () => {
  it("renders every declared HR tab against empty backend collections", async () => {
    mockApi(request => request.url.includes("/people/leave/calendar?") ? { leave: [], holidays: [] } : request.url.endsWith("/statutory/calendar") ? { year: 2026, holidays: [], pf_periods: [] } : request.url.endsWith("/hr/organization") ? { organization: null, units: [], positions: [], employees: [] } : request.url.endsWith("/people/self-service") ? ({
      items: [], organization: null, units: [], positions: [], employees: [], roles: [],
      data: null, checks: {}, blocking_checks: [], metrics: {},
      employee: { id: "employee-1", employee_number: "EMP-001", status: "ACTIVE", profile: {} },
      leave_policies: [], leave_requests: [], attendance: [], assets: [], shifts: [],
      attendance_regularizations: [], documents: [], salary: [], payroll_entries: [],
      performance_reviews: [], exit_cases: [],
    }) : { items: [] });
    render(<HRWorkspace />);
    const headings: Record<string, string> = {
      people: "Workforce overview", organization: "Organization structure", monitoring: "Employee monitoring",
      reports: "Workforce reports", approvals: "Approval center", audit: "HR audit trail", launch: "Launch gate",
      compliance: "Register employee document", payroll: "Salary register", leave: "Attendance & leave",
      performance: "Create performance cycle", exit: "Initiate exit", self: "Employee self-service",
    };
    for (const [key, label] of HR_TABS) {
      fireEvent.click(screen.getByRole("tab", { name: label }));
      expect(await screen.findByRole("heading", { name: headings[key] })).toBeVisible();
      expect(screen.getByRole("tab", { name: label })).toHaveAttribute("aria-selected", "true");
    }
  }, 20000);

  it("loads persisted clock state before toggling and refreshes from the server", async () => {
    let clockedIn = true;
    const requests = mockApi(request => {
      if (request.method === "POST") clockedIn = false;
      return { clocked_in: clockedIn };
    });
    render(<SelfServiceClockPanel visible />);
    fireEvent.click(await screen.findByRole("button", { name: "Clock out" }));
    await waitFor(() => expect(screen.getByText("Clocked out")).toBeVisible());
    expect(requests).toContainEqual({ url: "/api/people/self-service/attendance/clock", method: "POST", body: {} });
  });

  it("submits an employee attendance correction without directly changing attendance", async () => {
    const requests = mockApi(() => workforce);
    render(<SelfServiceWorkforcePanel visible />);
    fireEvent.click(await screen.findByRole("button", { name: "Request correction" }));
    fireEvent.change(screen.getByLabelText("Corrected status"), { target: { value: "PRESENT" } });
    fireEvent.change(screen.getByLabelText("Corrected hours"), { target: { value: "8" } });
    fireEvent.change(screen.getByLabelText("Correction reason"), { target: { value: "Missing clock record" } });
    fireEvent.click(screen.getByRole("button", { name: "Submit correction" }));
    await waitFor(() => expect(requests).toContainEqual({
      url: "/api/people/attendance/att-1/regularize", method: "POST",
      body: { requested_status: "PRESENT", requested_hours: 8, reason: "Missing clock record" },
    }));
    expect(requests.some(request => request.method === "PATCH")).toBe(false);
  });

  it("wires withdrawal actions and exposes only employee-linked shift and asset data", async () => {
    const requests = mockApi(() => workforce);
    render(<SelfServiceWorkforcePanel visible />);
    expect(await screen.findByText("LAP-01 · Laptop")).toBeVisible();
    expect(screen.getByText("Day shift · 09:00 – 18:00")).toBeVisible();
    fireEvent.click(screen.getByRole("button", { name: "Withdraw leave" }));
    await waitFor(() => expect(requests).toContainEqual({ url: "/api/people/leave/leave-1/withdraw", method: "POST", body: undefined }));
    fireEvent.click(await screen.findByRole("button", { name: "Withdraw exit" }));
    await waitFor(() => expect(requests).toContainEqual({ url: "/api/people/exit-cases/exit-1/withdraw", method: "POST", body: undefined }));
    expect(requests.some(request => request.url.includes("/people/employees"))).toBe(false);
  });

  it("submits goals to the employee performance endpoint", async () => {
    const requests = mockApi(() => workforce);
    render(<SelfServiceWorkforcePanel visible />);
    fireEvent.click(await screen.findByRole("button", { name: "Edit self-review" }));
    fireEvent.change(screen.getByLabelText("My review rating"), { target: { value: "4" } });
    fireEvent.click(screen.getByRole("button", { name: "Submit self-review" }));
    await waitFor(() => expect(requests).toContainEqual({
      url: "/api/people/self-service/performance/review-1/submit", method: "POST",
      body: { goals: { delivery: "Ship" }, rating: 4, status: "SUBMITTED" },
    }));
  });

  it("blocks a second pending correction and hides controls for closed workflows", async () => {
    mockApi(() => ({ ...workforce,
      attendance_regularizations: [{ id: "regularization-1", attendance_id: "att-1", status: "PENDING", requested_hours: 8, requested_status: "PRESENT" }],
      leave_requests: [{ ...workforce.leave_requests[0], status: "WITHDRAWN" }],
      exit_cases: [{ ...workforce.exit_cases[0], status: "WITHDRAWN" }],
      performance_reviews: [{ ...workforce.performance_reviews[0], status: "ACKNOWLEDGED" }],
    }));
    render(<SelfServiceWorkforcePanel visible />);
    expect(await screen.findByRole("button", { name: "Request correction" })).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Withdraw leave" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Withdraw exit" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Edit self-review" })).not.toBeInTheDocument();
  });
});
