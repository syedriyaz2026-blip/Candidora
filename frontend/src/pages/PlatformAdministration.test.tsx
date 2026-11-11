import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
const mocks = vi.hoisted(() => ({ permissions: [] as string[], dashboard: vi.fn(), health: vi.fn(), events: vi.fn(), toast: vi.fn() }));
vi.mock("../ui", async (importOriginal) => ({ ...await importOriginal<typeof import("../ui")>(), useApp: () => ({ user: { permissions: mocks.permissions }, toast: mocks.toast }) }));
vi.mock("../api", async (importOriginal) => ({ ...await importOriginal<typeof import("../api")>(), adminApi: { getPlatformDashboard: mocks.dashboard, getOperationsHealth: mocks.health, listSecurityEvents: mocks.events } }));
import { PlatformAdministration } from "./PlatformAdministration";

describe("specialist administrator landing pages", () => {
  beforeEach(() => { vi.clearAllMocks(); mocks.permissions = []; mocks.dashboard.mockResolvedValue({ users: 1, tasks: {} }); });
  it("allows assessment admins to use their workspace without forbidden health requests", async () => {
    mocks.permissions = ["assessment.read"];
    render(<MemoryRouter><PlatformAdministration /></MemoryRouter>);
    expect(screen.getByRole("link", { name: /Assessment content/i })).toHaveAttribute("href", "/admin/platform/assessment");
    await waitFor(() => expect(screen.getByRole("button", { name: /Refresh/i })).toBeEnabled());
    expect(mocks.dashboard).not.toHaveBeenCalled();
    expect(mocks.health).not.toHaveBeenCalled();
    expect(mocks.events).not.toHaveBeenCalled();
    expect(mocks.toast).not.toHaveBeenCalled();
  });
  it("loads billing dashboard counts without requesting operations or security data", async () => {
    mocks.permissions = ["billing.read", "usage.read"];
    render(<MemoryRouter><PlatformAdministration /></MemoryRouter>);
    await waitFor(() => expect(mocks.dashboard).toHaveBeenCalledOnce());
    expect(mocks.health).not.toHaveBeenCalled();
    expect(mocks.events).not.toHaveBeenCalled();
    expect(screen.getByRole("link", { name: /Usage & entitlements/i })).toBeVisible();
  });
});
