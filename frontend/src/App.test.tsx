import { StrictMode } from "react";
import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { send } from "./api";
import { VerifyEmail } from "./App";

vi.mock("./api", async (importOriginal) => {
  const original = await importOriginal<typeof import("./api")>();
  return { ...original, send: vi.fn() };
});

describe("email verification", () => {
  beforeEach(() => {
    vi.mocked(send).mockReset();
    window.history.replaceState({}, "", "/verify-email?token=single-use-token");
  });

  it("confirms a single-use token only once under StrictMode", async () => {
    vi.mocked(send).mockResolvedValue({ ok: true });

    render(
      <StrictMode>
        <VerifyEmail signedIn onComplete={() => undefined} />
      </StrictMode>,
    );

    await waitFor(() => expect(send).toHaveBeenCalledTimes(1));
    expect(send).toHaveBeenCalledWith(
      "/auth/email-verification/confirm",
      { token: "single-use-token" },
      "POST",
    );
    expect(await screen.findByText("Email verified. You can return to your workspace.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Continue to workspace" })).toBeInTheDocument();
  });

  it("does not submit an empty verification token", () => {
    window.history.replaceState({}, "", "/verify-email");
    render(<VerifyEmail onComplete={() => undefined} />);

    expect(send).not.toHaveBeenCalled();
    expect(screen.getByRole("status")).toHaveTextContent("Verification link is invalid or missing.");
  });
});
