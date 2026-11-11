import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({ send: vi.fn(), query: vi.fn(), reload: vi.fn() }));
vi.mock("../api", () => ({ send: mocks.send }));
vi.mock("../ui", async (original) => ({
  ...await original<typeof import("../ui")>(), useQuery: mocks.query,
  useAction: () => ({ busy: false, act: async (callback: () => Promise<unknown>) => { await callback(); return true; } }),
}));
import { CandidateSharingConsent } from "./CandidateSharingConsent";

beforeEach(() => {
  vi.clearAllMocks();
  mocks.send.mockResolvedValue({});
  mocks.query.mockImplementation((path: string) => ({
    data: path === "/resumes" ? [{ id: "resume", name: "Engineering CV" }, { id: "archived", name: "Archived CV", archived: true }] : {
      items: [{ id: "application", job: { title: "Engineer", company: "Employer", organization_id: "organization", agency_id: "agency", agency_name: "Recruiter Agency" } }],
    }, loading: false, error: "", reload: mocks.reload,
  }));
});

it("records the selected recipient and resume scope, then supports profile-only consent", async () => {
  render(<CandidateSharingConsent onSaved={mocks.reload} />);
  expect(screen.queryByRole("option", { name: "Archived CV" })).not.toBeInTheDocument();
  fireEvent.change(screen.getByLabelText("Sharing recipient"), { target: { value: "AGENCY" } });
  fireEvent.change(screen.getByLabelText("Resume to share"), { target: { value: "resume" } });
  fireEvent.click(screen.getByRole("button", { name: "Grant sharing consent" }));
  await waitFor(() => expect(mocks.send).toHaveBeenCalledWith("/candidate/sharing", expect.objectContaining({
    application_id: "application", target_type: "AGENCY", target_id: "agency", resume_id: "resume", scope: { profile: true, resume: true },
  })));
  fireEvent.change(screen.getByLabelText("Sharing recipient"), { target: { value: "COMPANY" } });
  fireEvent.change(screen.getByLabelText("Resume to share"), { target: { value: "" } });
  fireEvent.click(screen.getByRole("button", { name: "Grant sharing consent" }));
  await waitFor(() => expect(mocks.send).toHaveBeenLastCalledWith("/candidate/sharing", expect.objectContaining({
    target_type: "COMPANY", target_id: "organization", resume_id: null, scope: { profile: true, resume: false },
  })));
});
