import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AppContext } from "../ui";
import { setCsrf } from "../api";
import { ServiceCatalogue } from "./ServiceCatalogue";

const service = {
  id: "service-1", slug: "recruitment", module_code: "M01", name: "Recruitment",
  description: "Recruitment catalogue definition", features: ["Declared hiring workflow"],
  deliverables: [], eligibility: [], target_customers: ["Companies"], pricing_model: "CUSTOM",
  subscription_plans: [], required_documents: [], required_workflows: [],
  activation_notice: "Activation records a service entitlement only. It does not provision a workspace or connect providers.",
  activation_input_schema: { properties: { region: { description: "Optional two-letter region preference." } } },
  availability: { status: "PARTIAL_UI", summary: "Jobs and hiring screens.", gap: "External verification is unavailable.", screens: [{ label: "Jobs", path: "/jobs" }] },
  relationship_notice: "Catalogue discovery links do not verify operational integration.",
  relationships: [] as unknown[],
};
const entitlement = {
  id: "entitlement-1", service_id: service.id, service_name: service.name, service_slug: service.slug,
  status: "ACTIVE", effective_status: "ACTIVE", config: { region: "IN" },
  activated_at: "2026-11-01T00:00:00", expires_at: "2026-12-01T00:00:00",
};
const state = {
  subscriber_type: "organization", subscriber_id: "own-org", subscription_status: "ACTIVE",
  subscription_current: true, can_activate: true, activation_blocker: null as string | null,
  items: [] as (typeof entitlement)[],
};
const fetchMock = vi.fn();
let currentState = structuredClone(state);
let activationError = "";
let requestError = "";
let detail = structuredClone(service);
let empty = false;

function mount(path = "/service-catalog/recruitment", signedIn = true) {
  return render(<AppContext.Provider value={{
    user: { id: signedIn ? "user-1" : "", name: "User", email: "user@example.com", is_admin: false, permissions: ["catalog.activate"] },
    toast: vi.fn(), refreshUser: vi.fn(),
  }}><MemoryRouter initialEntries={[path]}><Routes>
    <Route path="/service-catalog" element={<ServiceCatalogue />} />
    <Route path="/service-catalog/:slug" element={<ServiceCatalogue />} />
  </Routes></MemoryRouter></AppContext.Provider>);
}

beforeEach(() => {
  currentState = structuredClone(state);
  detail = structuredClone(service);
  activationError = "";
  requestError = "";
  empty = false;
  setCsrf("test-csrf");
  fetchMock.mockReset();
  fetchMock.mockImplementation(async (input: string, options: RequestInit = {}) => {
    if (options.method === "POST") {
      if (activationError) return { ok: false, status: 409, json: async () => ({ detail: activationError }) };
      currentState.items = [entitlement];
      return { ok: true, json: async () => ({ ...entitlement, idempotent: false }) };
    }
    if (input.endsWith("/me/entitlements")) return { ok: true, json: async () => currentState };
    if (requestError) return { ok: false, status: 503, json: async () => ({ detail: requestError }) };
    const data = input.endsWith("/recruitment") ? detail : { items: empty ? [] : [service], total: empty ? 0 : 1 };
    return { ok: true, json: async () => data };
  });
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

describe("service catalogue", () => {
  it("searches by text and module through the current API and opens details", async () => {
    mount("/service-catalog");
    await screen.findByRole("link", { name: "Recruitment" });
    fireEvent.change(screen.getByLabelText("Search services"), { target: { value: "payroll & hr" } });
    fireEvent.change(screen.getByLabelText("Module"), { target: { value: "M01" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledWith("/api/service-catalog?q=payroll+%26+hr&module=M01", expect.anything()));
    fireEvent.click(await screen.findByRole("link", { name: "Recruitment" }));
    expect(await screen.findByRole("heading", { name: "Available today" })).toBeInTheDocument();
    expect(screen.getByText("External verification is unavailable.", { exact: false })).toBeInTheDocument();
  });

  it("submits only the supported preference with CSRF and refreshes server entitlements", async () => {
    mount();
    const button = await screen.findByRole("button", { name: "Activate entitlement" });
    await waitFor(() => expect(button).toBeEnabled());
    fireEvent.change(screen.getByLabelText("Region preference (optional)"), { target: { value: "in" } });
    fireEvent.click(button);
    expect(await screen.findByText(/Entitlement activated\. Status: ACTIVE/)).toBeInTheDocument();
    const [, request] = fetchMock.mock.calls.find(([, options]) => options.method === "POST")!;
    expect(JSON.parse(request.body)).toEqual({ region: "IN" });
    expect(request.headers.get("X-CSRF-Token")).toBe("test-csrf");
    await waitFor(() => expect(fetchMock.mock.calls.filter(([url]) => url.endsWith("/me/entitlements")).length).toBeGreaterThan(1));
    expect(screen.getByRole("button", { name: "Entitlement active" })).toBeDisabled();
  });

  it("shows server activation errors without claiming success", async () => {
    activationError = "A current active or trial subscription is required before activating a service";
    mount();
    const button = await screen.findByRole("button", { name: "Activate entitlement" });
    await waitFor(() => expect(button).toBeEnabled());
    fireEvent.click(button);
    expect(await screen.findByRole("alert")).toHaveTextContent(activationError);
    expect(screen.queryByText(/Entitlement activated/)).not.toBeInTheDocument();
    expect(button).toBeEnabled();
  });

  it("uses server-scoped activation eligibility even when the user has the permission globally", async () => {
    currentState.can_activate = false;
    currentState.activation_blocker = "Permission required for this subscriber: catalog.activate";
    mount();
    expect(await screen.findByRole("button", { name: "Activate entitlement" })).toBeDisabled();
    expect(await screen.findAllByText(currentState.activation_blocker)).toHaveLength(2);
    expect(fetchMock.mock.calls.some(([, options]) => options.method === "POST")).toBe(false);
  });

  it("shows expired entitlement history and permits reactivation", async () => {
    currentState.items = [{ ...entitlement, effective_status: "EXPIRED" }];
    mount();
    const button = await screen.findByRole("button", { name: "Reactivate entitlement" });
    await waitFor(() => expect(button).toBeEnabled());
    expect(screen.getAllByText("expired")).toHaveLength(2);
    fireEvent.click(button);
    expect(await screen.findByText(/Entitlement activated/)).toBeInTheDocument();
  });

  it("labels discovery links honestly and deduplicates reverse graph edges", async () => {
    const related = { ...service, id: "service-2", slug: "payroll", name: "Payroll" };
    detail.relationships = ["INBOUND", "OUTBOUND"].map((direction) => ({
      relationship_type: "CONNECTED_TO", direction, service: related,
      semantics: "DISCOVERY_ONLY", operational_integration_verified: false,
    }));
    mount();
    expect(await screen.findByRole("heading", { name: "Related catalogue services (1)" })).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "Payroll" })).toHaveLength(1);
    expect(screen.getByText(service.relationship_notice)).toBeInTheDocument();
  });

  it("supports public discovery without requesting private entitlements", async () => {
    mount(undefined, false);
    expect(await screen.findByRole("link", { name: "Sign in" })).toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([url]) => url.endsWith("/me/entitlements"))).toBe(false);
    expect(screen.queryByRole("button", { name: "Activate entitlement" })).not.toBeInTheDocument();
  });

  it("renders empty results and retries actual API failures", async () => {
    requestError = "Catalogue temporarily unavailable";
    mount("/service-catalog");
    expect(await screen.findByText(requestError)).toBeInTheDocument();
    requestError = "";
    empty = true;
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("heading", { name: "No services found" })).toBeInTheDocument();
  });
});
