import { afterEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { AdminLeaveOperationsPanel } from "../components/AdminLeaveOperationsPanel";
import { EmployeeProfileEditor } from "../components/EmployeeProfileEditor";
import { FinalSettlementDetailsPanel } from "../components/FinalSettlementDetailsPanel";
import {
  monitoringSignals,
  MonitoringPolicyPanel,
} from "../components/MonitoringPolicyPanel";
import { OneTimeStatutoryPanel } from "../components/OneTimeStatutoryPanel";
import { PayrollComponentCatalogPanel } from "../components/PayrollComponentCatalogPanel";

type RequestRecord = { url: string; method: string; body?: unknown };

function installApiMock(responseFor: (url: string, method: string) => unknown) {
  const requests: RequestRecord[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = init?.method || "GET";
      const body =
        typeof init?.body === "string" ? JSON.parse(init.body) : undefined;
      requests.push({ url, method, body });
      return new Response(JSON.stringify(responseFor(url, method)), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }),
  );
  return requests;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("HR frontend and backend contracts", () => {
  it("saves payroll components with the backend PUT contract", async () => {
    const requests = installApiMock(() => ({ items: [] }));
    render(<PayrollComponentCatalogPanel visible />);

    fireEvent.change(screen.getByLabelText("Payroll component code"), {
      target: { value: "BONUS" },
    });
    fireEvent.change(screen.getByLabelText("Payroll component name"), {
      target: { value: "Bonus" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save component" }));

    await waitFor(() =>
      expect(requests).toEqual(
        expect.arrayContaining([
          expect.objectContaining({
            url: "/api/people/payroll/components",
            method: "PUT",
          }),
        ]),
      ),
    );
  });

  it("updates employee profiles with the backend PATCH contract", async () => {
    const employee = {
      id: "employee-1",
      employee_number: "EMP-001",
      status: "ACTIVE",
      profile: {},
    };
    const requests = installApiMock((url) => {
      if (url.endsWith("/ctc")) {
        return {
          currency: "INR",
          monthly_gross: 0,
          monthly_deductions: 0,
          monthly_net: 0,
          annual_ctc: 0,
          effective_from: null,
        };
      }
      if (url.endsWith("/api/people/employees/employee-1")) {
        return { employee };
      }
      return { items: [employee] };
    });
    render(<EmployeeProfileEditor visible />);

    const picker = await screen.findByLabelText("Edit employee");
    await waitFor(() => expect(picker).toHaveTextContent("EMP-001"));
    fireEvent.change(picker, { target: { value: "employee-1" } });
    fireEvent.click(screen.getByRole("button", { name: "Save profile" }));

    await waitFor(() =>
      expect(requests).toEqual(
        expect.arrayContaining([
          expect.objectContaining({
            url: "/api/people/employees/employee-1",
            method: "PATCH",
          }),
        ]),
      ),
    );
  });

  it("filters the admin leave queue and sends decisions with PUT", async () => {
    const requests = installApiMock((url) => {
      if (url.includes("/leave/reports/consolidated")) {
        return {
          items: [
            {
              id: "leave-1",
              employee_number: "EMP-001",
              leave_type: "Annual",
              start_date: "2030-01-01T00:00:00",
              end_date: "2030-01-01T00:00:00",
              days: 1,
              status: "PENDING",
            },
          ],
        };
      }
      return { categories: [], schemes: [], options: { year: 2030 } };
    });
    render(<AdminLeaveOperationsPanel visible />);

    expect(
      await screen.findByRole("button", { name: "Approve" }),
    ).toBeEnabled();
    expect(requests).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          url: "/api/people/leave/reports/consolidated?status=PENDING",
          method: "GET",
        }),
      ]),
    );
    fireEvent.click(screen.getByRole("button", { name: "Approve" }));

    await waitFor(() =>
      expect(requests).toEqual(
        expect.arrayContaining([
          expect.objectContaining({
            url: "/api/people/leave/requests/leave-1/admin",
            method: "PUT",
          }),
        ]),
      ),
    );
  });

  it("keeps attendance-only monitoring from enabling work sessions", async () => {
    expect(monitoringSignals("ATTENDANCE_ONLY")).toEqual(["attendance"]);
    const requests = installApiMock((url, method) => {
      if (url.endsWith("/monitoring/policy") && method === "GET") {
        return {
          data: {
            id: "policy-1",
            version: 1,
            status: "DRAFT",
            collection_mode: "ATTENDANCE_ONLY",
            consent_required: true,
            idle_threshold_minutes: 15,
            retention_days: 90,
            prohibited_signals: [],
          },
        };
      }
      return { data: { id: "policy-1", status: "DRAFT" } };
    });
    render(<MonitoringPolicyPanel />);

    fireEvent.click(await screen.findByRole("button", { name: "Save draft" }));

    await waitFor(() =>
      expect(requests).toEqual(
        expect.arrayContaining([
          expect.objectContaining({
            url: "/api/people/monitoring/policy",
            method: "PUT",
            body: expect.objectContaining({
              collection_mode: "ATTENDANCE_ONLY",
              allowed_signals: ["attendance"],
            }),
          }),
        ]),
      ),
    );
  });

  it("loads final-settlement reports with the backend GET contract", async () => {
    const requests = installApiMock((url) =>
      url.endsWith("/report")
        ? { report_type: "FINAL_AND_FULL_SETTLEMENT", settlement: { net: 100 } }
        : { settlement: { net: 100 }, locked: false },
    );
    render(
      <FinalSettlementDetailsPanel
        visible
        exits={[{ id: "exit-1", employee_id: "employee-1", status: "PENDING", created_at: "", updated_at: "" }]}
      />,
    );

    fireEvent.change(screen.getByLabelText("Final settlement case"), {
      target: { value: "exit-1" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Report" }));

    expect(await screen.findByText("final and full settlement")).toBeVisible();
    expect(requests).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          url: "/api/people/exit-cases/exit-1/final-settlement/report",
          method: "GET",
        }),
      ]),
    );
  });

  it("approves one-time statutory projections with the backend PUT contract", async () => {
    const requests = installApiMock((url, method) => {
      if (
        url.endsWith("/statutory/one-time/projections") &&
        method === "GET"
      ) {
        return {
          items: [
            {
              id: "projection-1",
              name: "Local license",
              amount: 500,
              state: "DRAFT",
              fees: [],
            },
          ],
        };
      }
      return { ok: true };
    });
    render(<OneTimeStatutoryPanel visible />);

    fireEvent.click(await screen.findByRole("button", { name: "Manage Local license" }));
    fireEvent.click(screen.getByRole("button", { name: "Approve projection" }));

    await waitFor(() =>
      expect(requests).toEqual(
        expect.arrayContaining([
          expect.objectContaining({
            url: "/api/statutory/one-time/projections/projection-1/approval",
            method: "PUT",
          }),
        ]),
      ),
    );
  });
});
