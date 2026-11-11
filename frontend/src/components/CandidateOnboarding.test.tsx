import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({ send: vi.fn(), query: vi.fn(), reload: vi.fn() }));
vi.mock("../api", async (original) => ({ ...await original<typeof import("../api")>(), send: mocks.send }));
vi.mock("../ui", async (original) => ({ ...await original<typeof import("../ui")>(), useQuery: mocks.query }));
import { CandidateOnboarding } from "./CandidateOnboarding";

const onboardingCase = (id: string, overrides = {}) => ({
  id, status: "IN_PROGRESS", organization_id: "employer", company: "Example Employer", job_title: `Engineer ${id}`,
  employee_id: "employee", candidate_data: { legal_name: `Candidate ${id}`, email: "candidate@example.com" },
  required_items: ["LEGAL_NAME", "DECLARATIONS"], item_status: { LEGAL_NAME: "NOT_STARTED", DECLARATIONS: "NOT_STARTED" },
  documents: [], progress: { completed: 1, total: 2, score: 50, missing: ["DECLARATIONS"] }, ...overrides,
});
const show = (items = [onboardingCase("first")]) => render(<CandidateOnboarding
  onboarding={{ data: { items }, loading: false, error: "", reload: mocks.reload }}
  busy={false} act={async (callback) => { await callback(); return true; }} onSaved={mocks.reload}
/>);

describe("candidate onboarding handoff", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mocks.send.mockResolvedValue({});
    mocks.query.mockReturnValue({ data: { reviews: [{ item_key: "LEGAL_NAME", status: "RESUBMISSION_REQUIRED", note: "Use the name on your identity document", created_at: "2026-11-10T10:00:00Z" }] }, loading: false, error: "", reload: mocks.reload });
  });

  it("saves typed details and declaration with PUT before submitting for review", async () => {
    show();
    fireEvent.change(screen.getByLabelText("Emergency contact name"), { target: { value: "Family Contact" } });
    fireEvent.change(screen.getByLabelText("Bank account last four digits"), { target: { value: "1234" } });
    fireEvent.click(screen.getByRole("checkbox", { name: /I declare/ }));
    fireEvent.click(screen.getByRole("button", { name: "Save and submit for HR review" }));
    await waitFor(() => expect(mocks.send).toHaveBeenCalledTimes(2));
    expect(mocks.send.mock.calls[0]).toEqual(["/candidate/onboarding/first/details", expect.objectContaining({ legal_name: "Candidate first", emergency_contact: { name: "Family Contact" }, bank_details: { account_last4: "1234" }, declarations: { accepted: true } }), "PUT"]);
    expect(mocks.send.mock.calls[1][0]).toBe("/candidate/onboarding/first/submit");
  });

  it("saves details without the unsupported checklist POST and exposes HR notes", async () => {
    show();
    fireEvent.click(screen.getByRole("button", { name: "Save details" }));
    await waitFor(() => expect(mocks.send).toHaveBeenCalledTimes(1));
    expect(mocks.send.mock.calls[0][0]).toBe("/candidate/onboarding/first/details");
    expect(mocks.send.mock.calls[0][2]).toBe("PUT");
    expect(screen.getByText("Use the name on your identity document")).toBeInTheDocument();
    expect(screen.queryByLabelText(/Onboarding status/)).not.toBeInTheDocument();
  });

  it("switches employers without sending another case's draft", async () => {
    show([onboardingCase("first"), onboardingCase("second")]);
    fireEvent.change(screen.getByLabelText("Legal name"), { target: { value: "Unsaved first case" } });
    fireEvent.change(screen.getByLabelText("Onboarding case"), { target: { value: "second" } });
    expect(screen.getByLabelText("Legal name")).toHaveValue("Candidate second");
    fireEvent.click(screen.getByRole("button", { name: "Save details" }));
    await waitFor(() => expect(mocks.send).toHaveBeenCalledWith("/candidate/onboarding/second/details", expect.objectContaining({ legal_name: "Candidate second" }), "PUT"));
    expect(mocks.query).toHaveBeenCalledWith("/candidate/onboarding/second");
  });

  it("locks reviewed cases and explains the pending HR document handoff", () => {
    show([onboardingCase("first", { status: "UNDER_REVIEW", employee_id: null })]);
    expect(screen.getByLabelText("Legal name")).toBeDisabled();
    expect(screen.getByRole("button", { name: "Save details" })).toBeDisabled();
    expect(screen.getByLabelText("File")).toBeDisabled();
    expect(screen.getByText(/HR must start onboarding/)).toBeInTheDocument();
  });
});
