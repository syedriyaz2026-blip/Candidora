import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const useQueryMock = vi.hoisted(() => vi.fn());

vi.mock("../ui", async (importOriginal) => {
  const original = await importOriginal<typeof import("../ui")>();
  return {
    ...original,
    useQuery: useQueryMock,
    useAction: () => ({ act: vi.fn(), busy: false }),
  };
});

import { Billing } from "./Billing";

describe("billing plan discovery", () => {
  beforeEach(() => useQueryMock.mockReset());

  it("requests only plans compatible with the backend-resolved subscriber", () => {
    useQueryMock.mockImplementation((path: string) => {
      if (path === "/billing/subscription") {
        return {
          data: { has_subscription: false, subscriber_type: "user", status: "NONE" },
          loading: false,
          error: "",
          reload: vi.fn(),
        };
      }
      return {
        data: [
          { id: "free", display_name: "Free", price_monthly: 0, target_entity_type: "user" },
          { id: "pro", display_name: "Pro", price_monthly: 999, target_entity_type: "user" },
        ],
        loading: false,
        error: "",
        reload: vi.fn(),
      };
    });

    render(<Billing />);

    expect(useQueryMock).toHaveBeenCalledWith("/billing/plans?entity_type=user");
    expect(screen.getByText(/no active subscription/i)).toBeInTheDocument();
    expect(screen.getByText("Select a plan to get started")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Start Free" })).toBeEnabled();
    expect(screen.getByRole("button", { name: "Paid checkout unavailable" })).toBeDisabled();
  });
});
