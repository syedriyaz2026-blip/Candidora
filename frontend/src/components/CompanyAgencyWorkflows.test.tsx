import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { api, dateTimeLocalToIso, send } from "../api";
import type { Row } from "../api";
import { AppContext } from "../ui";
import { AgencyInterviewSchedule, AgencyJobActions, AgencySubmissionPanel } from "./AgencyWorkflowControls";
import { CompanyHandoverPanel } from "./CompanyHandoverPanel";
import { CompanyAgencyInvoiceActions } from "./CompanyAgencyInvoiceActions";
import { CompanyJobEditor } from "./CompanyJobEditor";
import { AgencyDashboard } from "../pages/Agency";

vi.mock("../api", async (importOriginal) => ({ ...await importOriginal<typeof import("../api")>(), api: vi.fn(), send: vi.fn() }));
const row = (values: Record<string, unknown>) => ({ created_at: "", updated_at: "", ...values }) as Row;

describe("company and agency workflow connectivity", () => {
  beforeEach(() => { vi.mocked(api).mockReset().mockResolvedValue({ items: [] }); vi.mocked(send).mockReset().mockResolvedValue({}); });

  it("shows pending shares and refreshes after accepting an invitation", async () => {
    vi.mocked(api).mockResolvedValue({ items: [{ id: "share-1", job_title: "Engineer", status: "PENDING" }] });
    const refresh = vi.fn();
    render(<AgencySubmissionPanel requests={[]} submissions={[]} onRefresh={refresh} />);
    fireEvent.click(await screen.findByRole("button", { name: "Accept job invitation" }));
    await waitFor(() => expect(send).toHaveBeenCalledWith("/agency/job-shares/share-1/accept", undefined, "POST"));
    expect(refresh).toHaveBeenCalled();
  });

  it("uses the consented candidate, role and job rather than freeform identifiers", async () => {
    const requests = [row({ id: "consent", status: "GRANTED", candidate_user_id: "candidate", role_id: "role", job_id: "job", candidate: { name: "Riya" }, job: { title: "Engineer" } }), row({ id: "pending", status: "REQUESTED", candidate: { name: "Pending candidate" } })];
    const refresh = vi.fn();
    render(<AgencySubmissionPanel requests={requests} submissions={[]} onRefresh={refresh} />);
    expect(screen.queryByRole("option", { name: /Pending candidate/ })).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Consented candidate and job"), { target: { value: "consent" } });
    fireEvent.change(screen.getByLabelText("Candidate summary"), { target: { value: "Experienced engineer" } });
    fireEvent.click(screen.getByRole("button", { name: "Submit candidate to company" }));
    await waitFor(() => expect(send).toHaveBeenCalledWith("/agency/jobs/job/candidate-submissions", expect.objectContaining({ candidate_user_id: "candidate", role_id: "role", candidate_summary: "Experienced engineer", salary_expectation: null })));
    expect(refresh).toHaveBeenCalled();
  });

  it("schedules an agency interview with timezone-aware time", async () => {
    const refresh = vi.fn();
    render(<AgencyInterviewSchedule interview={row({ id: "session", status: "AUTHORIZED" })} onRefresh={refresh} />);
    fireEvent.change(screen.getByLabelText("Schedule interview session"), { target: { value: "2026-12-15T10:30" } });
    fireEvent.click(screen.getByRole("button", { name: "Schedule interview" }));
    await waitFor(() => expect(send).toHaveBeenCalledWith("/agency/interviews/session/schedule", { scheduled_for: dateTimeLocalToIso("2026-12-15T10:30") }));
    expect(refresh).toHaveBeenCalled();
  });

  it("does not offer agency lifecycle mutations for company jobs", () => {
    render(<AgencyJobActions job={row({ id: "company-job", posting_type: "COMPANY", lifecycle_status: "PUBLISHED" })} onRefresh={vi.fn()} />);
    expect(screen.getByText("Company controlled")).toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
  });

  it("switches agency route tabs without requesting candidate jobs or applications", async () => {
    vi.mocked(api).mockImplementation(async (path) => {
      if (["/agency/applications", "/agency/members"].includes(path)) return [];
      if (path === "/agency/profile") return { name: "Agency", status: "ACTIVE", membership_role: "RECRUITER" };
      return { items: [] };
    });
    const view = render(<MemoryRouter><AgencyDashboard defaultTab="jobs" /></MemoryRouter>);
    expect(await screen.findByRole("heading", { name: "Your job postings" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Applicant review" })).not.toBeInTheDocument();
    view.rerender(<MemoryRouter><AgencyDashboard defaultTab="applications" /></MemoryRouter>);
    expect(await screen.findByRole("heading", { name: "Applicant review" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Your job postings" })).not.toBeInTheDocument();
    expect(vi.mocked(api).mock.calls.some(([path]) => path === "/jobs" || path === "/applications")).toBe(false);
  });

  it("preserves salary and requirements when editing job copy", async () => {
    render(<CompanyJobEditor jobs={[row({ id: "job", posting_type: "COMPANY", title: "Engineer", company: "Example", description: "Build reliable software services", url: "https://example.com/job", details: { salary_min: 100000, mandatory_skill_proficiency: { Python: "advanced" } }, recruiter_contact: "", mandatory_skills: ["Python"], hiring_mode: "AGENCY_ONLY" })]} onRefresh={vi.fn()} />);
    fireEvent.change(screen.getByLabelText("Job to edit"), { target: { value: "job" } });
    fireEvent.change(screen.getByLabelText("Edited job title"), { target: { value: "Senior engineer" } });
    fireEvent.click(screen.getByRole("button", { name: "Save job details" }));
    await waitFor(() => expect(send).toHaveBeenCalledWith("/company/jobs/job", expect.objectContaining({ title: "Senior engineer", salary_min: 100000, mandatory_skills: ["Python"], hiring_mode: "AGENCY_ONLY", mandatory_skill_proficiency: { Python: "advanced" }, recruiter_contact: null }), "PUT"));
  });

  it("starts HR onboarding from an accepted offer with the original candidate ID", async () => {
    const refresh = vi.fn();
    render(<AppContext.Provider value={{ user: { id: "hr", name: "HR", email: "hr@example.com", is_admin: false, permissions: ["employees.manage"] }, toast: vi.fn(), refreshUser: vi.fn() }}>
      <CompanyHandoverPanel applications={[row({ id: "application", candidate_user_id: "candidate", candidate_name: "Riya", job_title: "Engineer", status: "OFFER_ACCEPTED", offer: { id: "offer", status: "ACCEPTED" } })]} onRefresh={refresh} />
    </AppContext.Provider>);
    fireEvent.change(screen.getByLabelText("Handover application"), { target: { value: "application" } });
    fireEvent.change(screen.getByLabelText("Employee number"), { target: { value: "EMP-123" } });
    fireEvent.click(screen.getByRole("button", { name: "Start employee onboarding" }));
    await waitFor(() => expect(send).toHaveBeenCalledWith("/people/offers/offer/convert-to-employee", { user_id: "candidate", employee_number: "EMP-123", joined_at: null }));
    expect(refresh).toHaveBeenCalled();
  });

  it("records a partial refund with its amount and note without implying a provider payment", async () => {
    render(<CompanyAgencyInvoiceActions company invoice={row({ id: "invoice", invoice_number: "INV-1", status: "PAID", total_amount: 100, refund_amount: 0 })} onRefresh={vi.fn()} />);
    expect(screen.queryByRole("option", { name: "Void invoice" })).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Invoice action INV-1"), { target: { value: "REFUND" } });
    fireEvent.change(screen.getByLabelText("Amount INV-1"), { target: { value: "40" } });
    fireEvent.change(screen.getByLabelText("Finance note INV-1"), { target: { value: "Bank refund reference" } });
    fireEvent.click(screen.getByRole("button", { name: "Save invoice action" }));
    await waitFor(() => expect(send).toHaveBeenCalledWith("/company/agency-invoices/invoice/action", { action: "REFUND", amount: 40, note: "Bank refund reference", provider: "local" }));
    expect(screen.getByText(/No payment or email is sent/)).toBeInTheDocument();
  });
});
