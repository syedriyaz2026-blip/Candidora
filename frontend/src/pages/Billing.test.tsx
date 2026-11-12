import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const useQueryMock = vi.hoisted(() => vi.fn());
const sendMock = vi.hoisted(() => vi.fn());
const createSubscriptionMock = vi.hoisted(() => vi.fn());

vi.mock("../api", async (importOriginal) => ({
  ...await importOriginal<typeof import("../api")>(),
  send: sendMock,
  billingApi: { createSubscription: createSubscriptionMock },
}));

vi.mock("../ui", async (importOriginal) => {
  const original = await importOriginal<typeof import("../ui")>();
  return {
    ...original,
    useQuery: useQueryMock,
    useAction: () => ({ act: async (fn: () => Promise<unknown>) => fn(), busy: false }),
  };
});

import { Billing } from "./Billing";

function mockBilling(
  status: Record<string, unknown> = {},
  queryState: { loading?: boolean; error?: string } = {},
) {
  const subscription = {
    data: { has_subscription: false, subscriber_type: "agency", status: "NONE", can_manage: true, ...status },
    loading: false, error: "", reload: vi.fn(), ...queryState,
  };
  useQueryMock.mockImplementation((path: string) => {
    if (path === "/billing/subscription") return subscription;
    let data: unknown = null;
    if (path.startsWith("/billing/plans?")) data = [
      { id: "free", display_name: "Free", price_monthly: 0, target_entity_type: subscription.data.subscriber_type },
      { id: "pro", display_name: "Pro", price_monthly: 999, target_entity_type: subscription.data.subscriber_type },
      { id: "other", display_name: "Wrong tenant type", price_monthly: 0, target_entity_type: "other" },
    ];
    if (path.startsWith("/billing/invoices?")) data = { items: [{
      id: "invoice-1", invoice_number: "OWN-1", status: "SENT", amount: 100, tax_amount: 0,
      total_amount: 100, currency: "INR", line_items: [],
    }], total: 1 };
    if (path === "/billing/usage") data = { usage: {} };
    return { data, loading: false, error: "", reload: vi.fn() };
  });
  return subscription;
}

const activeSubscription = {
  has_subscription: true,
  status: "ACTIVE",
  current_period_end: "2027-01-01T00:00:00Z",
  plan: { id: "current", display_name: "Current", price_monthly: 0, target_entity_type: "agency" },
};

describe("billing capabilities", () => {
  beforeEach(() => vi.clearAllMocks());
  afterEach(() => vi.restoreAllMocks());

  it("requests only plans compatible with the backend-resolved subscriber", () => {
    mockBilling({ subscriber_type: "user" });
    render(<Billing />);
    expect(useQueryMock).toHaveBeenCalledWith("/billing/plans?entity_type=user");
    expect(screen.getByText(/no active subscription/i)).toBeInTheDocument();
    expect(screen.getByText("Select a plan to get started")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Start Free" })).toBeEnabled();
    expect(screen.getByRole("button", { name: "Paid checkout unavailable" })).toBeDisabled();
    expect(screen.queryByText("Wrong tenant type")).not.toBeInTheDocument();
  });

  it.each(["user", "agency", "organization"])("requires an explicit capability for a %s subscriber", (subscriberType) => {
    mockBilling({ subscriber_type: subscriberType, can_manage: undefined });
    render(<Billing />);
    expect(screen.getByRole("button", { name: "Start Free" })).toBeDisabled();
    expect(screen.queryByText("Invoices")).not.toBeInTheDocument();
    expect(useQueryMock).not.toHaveBeenCalledWith(expect.stringMatching(/^\/billing\/invoices/));
    fireEvent.click(screen.getByRole("button", { name: "Start Free" }));
    expect(createSubscriptionMock).not.toHaveBeenCalled();
  });

  it("lets an authorized agency owner start a free subscription", async () => {
    const subscription = mockBilling();
    render(<Billing />);
    expect(useQueryMock).toHaveBeenCalledWith("/billing/invoices?page=1&page_size=20");
    fireEvent.click(screen.getByRole("button", { name: "Start Free" }));
    await waitFor(() => expect(createSubscriptionMock).toHaveBeenCalledWith("free", "monthly"));
    await waitFor(() => expect(subscription.reload).toHaveBeenCalled());
  });

  it("lets an authorized agency owner switch plans and cancel renewal", async () => {
    const subscription = mockBilling(activeSubscription);
    vi.spyOn(window, "confirm").mockReturnValue(true);
    render(<Billing />);
    fireEvent.click(screen.getByRole("button", { name: "Switch to this plan" }));
    await waitFor(() => expect(sendMock).toHaveBeenCalledWith("/billing/subscription/change-plan", {
      new_plan_id: "free", prorate: true,
    }));
    fireEvent.click(screen.getByRole("button", { name: "Cancel renewal" }));
    await waitFor(() => expect(sendMock).toHaveBeenCalledWith("/billing/subscription/cancel", { immediate: false }));
    await waitFor(() => expect(subscription.reload).toHaveBeenCalledTimes(2));
  });

  it("does not expose management or invoices to a recruiter", () => {
    mockBilling({ ...activeSubscription, can_manage: false });
    render(<Billing />);
    expect(screen.getByRole("button", { name: "Switch to this plan" })).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Cancel renewal" })).not.toBeInTheDocument();
    expect(screen.queryByText("Invoices")).not.toBeInTheDocument();
    expect(screen.getByText("Your account administrator manages this subscription.")).toBeInTheDocument();
    expect(useQueryMock).not.toHaveBeenCalledWith(expect.stringMatching(/^\/billing\/invoices/));
    fireEvent.click(screen.getByRole("button", { name: "Switch to this plan" }));
    expect(sendMock).not.toHaveBeenCalled();
  });

  it.each([{ loading: true }, { error: "Access denied" }])("does not trust stale capabilities during %j", (queryState) => {
    mockBilling(activeSubscription, queryState);
    render(<Billing />);
    expect(screen.queryByRole("button", { name: "Cancel renewal" })).not.toBeInTheDocument();
    expect(screen.queryByText("Invoices")).not.toBeInTheDocument();
    expect(useQueryMock).not.toHaveBeenCalledWith(expect.stringMatching(/^\/billing\/invoices/));
  });

  it("closes and clears an invoice when management access is revoked", () => {
    // jsdom does not implement the native dialog methods used by Modal.
    Object.defineProperty(HTMLDialogElement.prototype, "showModal", {
      configurable: true, value() { this.setAttribute("open", ""); },
    });
    Object.defineProperty(HTMLDialogElement.prototype, "close", {
      configurable: true, value() { this.removeAttribute("open"); },
    });
    const subscription = mockBilling(activeSubscription);
    const { rerender } = render(<Billing />);
    fireEvent.click(screen.getByRole("button", { name: "View invoice" }));
    expect(screen.getByRole("dialog", { name: "Invoice OWN-1" })).toBeInTheDocument();
    subscription.data.can_manage = false;
    rerender(<Billing />);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Cancel renewal" })).not.toBeInTheDocument();
    subscription.data.can_manage = true;
    rerender(<Billing />);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});
