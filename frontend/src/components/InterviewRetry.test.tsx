import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import { send } from "../api";
import { InterviewAttemptLabel, InterviewRetry } from "./InterviewRetry";

vi.mock("../api", () => ({ send: vi.fn() }));
beforeEach(() => { vi.mocked(send).mockReset().mockResolvedValue({}); });

it.each(["FAILED", "EXPIRED", "CANCELLED", "NO_SHOW"])("authorizes a %s attempt with a reason and prevents duplicate clicks", async (status) => {
  const refresh = vi.fn();
  render(<InterviewRetry endpoint="/company/applications/a/interviews/s/retry" status={status} attempt={2} onRefresh={refresh} />);
  const button = screen.getByRole("button", { name: "Authorize new attempt" });
  expect(button).toBeDisabled();
  expect(screen.getByText(/Authorize attempt 3/)).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText("Retry authorization reason"), { target: { value: "   " } });
  expect(button).toBeDisabled();
  fireEvent.change(screen.getByLabelText("Retry authorization reason"), { target: { value: " Device issue verified " } });
  fireEvent.click(button);
  await waitFor(() => expect(send).toHaveBeenCalledWith("/company/applications/a/interviews/s/retry", { reason: "Device issue verified" }));
  expect(refresh).toHaveBeenCalledTimes(1);
  expect(screen.getByRole("button", { name: "Retry authorized" })).toBeDisabled();
});

it.each(["AUTHORIZED", "SCHEDULED", "IN_PROGRESS", "AWAITING_REVIEW", "COMPLETED"])("hides retry authorization for %s", (status) => {
  render(<InterviewRetry endpoint="/agency/interviews/s/retry" status={status} onRefresh={vi.fn()} />);
  expect(screen.queryByRole("button")).not.toBeInTheDocument();
});

it("keeps the reason and surfaces a server denial without claiming success", async () => {
  vi.mocked(send).mockRejectedValue(new Error("You are not assigned to this panel"));
  const refresh = vi.fn();
  render(<InterviewRetry endpoint="/agency/interviews/s/retry" status="FAILED" onRefresh={refresh} />);
  fireEvent.change(screen.getByLabelText("Retry authorization reason"), { target: { value: "Need another attempt" } });
  fireEvent.click(screen.getByRole("button", { name: "Authorize new attempt" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("You are not assigned to this panel");
  expect(refresh).not.toHaveBeenCalled();
  expect(screen.getByLabelText("Retry authorization reason")).toHaveValue("Need another attempt");
  expect(screen.getByRole("button", { name: "Authorize new attempt" })).toBeEnabled();
});

it("labels historical and current attempts independently", () => {
  render(<><InterviewAttemptLabel attempt={1} historical /><InterviewAttemptLabel attempt={2} /></>);
  expect(screen.getByText("Attempt 1 · Previous attempt (read only)")).toBeInTheDocument();
  expect(screen.getByText("Attempt 2")).toBeInTheDocument();
});
