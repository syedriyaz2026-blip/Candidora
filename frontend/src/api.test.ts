import { afterEach, describe, expect, it, vi } from "vitest";
import { adminApi, api, billingApi, withQuery, workflowDefinitionPayload } from "./api";

function jsonResponse(body: unknown = {}) {
  return Promise.resolve(
    new Response(JSON.stringify(body), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    }),
  );
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("API contracts", () => {
  it("encodes defined query values, including false", () => {
    expect(withQuery("/admin/users", { role: "admin", active: false, page: 2, ignored: undefined })).toBe(
      "/admin/users?role=admin&active=false&page=2",
    );
  });

  it("uses GET query parameters for list endpoints", async () => {
    const fetchMock = vi.fn((_input: RequestInfo | URL, _init?: RequestInit) => jsonResponse({ items: [] }));
    vi.stubGlobal("fetch", fetchMock);

    await adminApi.listUsers({ role: "admin", active: false, page: 2 });
    await adminApi.listOrganizations({ status: "ACTIVE" });
    await adminApi.listAgencies({ status: "PENDING" });
    await adminApi.getAuditLogs({ action: "user.created" });
    await adminApi.listAdminScopes("admin-1");
    await billingApi.listInvoices({ status: "OPEN", page_size: 50 });

    const requests = fetchMock.mock.calls.map(([url, options]) => ({ url, options }));
    expect(requests).toEqual([
      expect.objectContaining({ url: "/api/admin/users?role=admin&active=false&page=2", options: expect.not.objectContaining({ method: "POST" }) }),
      expect.objectContaining({ url: "/api/admin/organizations?status=ACTIVE" }),
      expect.objectContaining({ url: "/api/admin/agencies?status=PENDING" }),
      expect.objectContaining({ url: "/api/admin/audit-logs?action=user.created" }),
      expect.objectContaining({ url: "/api/admin/admin-scopes?admin_user_id=admin-1" }),
      expect.objectContaining({ url: "/api/billing/invoices?status=OPEN&page_size=50" }),
    ]);
  });

  it("uses the mutation methods expected by the admin backend", async () => {
    const fetchMock = vi.fn((_input: RequestInfo | URL, _init?: RequestInit) => jsonResponse({ ok: true }));
    vi.stubGlobal("fetch", fetchMock);

    await adminApi.verifyAgency("agency-1", { status: "VERIFIED" });
    await adminApi.removeUserRole("user-1", "manager", "organization", "org-1");
    await adminApi.decideWorkflow("workflow-1", "ACTIVATE");

    expect(fetchMock).toHaveBeenNthCalledWith(
      1,
      "/api/admin/agencies/agency-1/verify",
      expect.objectContaining({ method: "PUT" }),
    );
    expect(fetchMock).toHaveBeenNthCalledWith(
      2,
      "/api/admin/users/user-1/roles/manager?scope_type=organization&scope_id=org-1",
      expect.objectContaining({ method: "DELETE" }),
    );
    expect(fetchMock).toHaveBeenNthCalledWith(
      3,
      "/api/admin/workflows/workflow-1/decision",
      expect.objectContaining({ method: "POST", body: JSON.stringify({ status: "ACTIVATE" }) }),
    );
  });

  it("nests workflow steps under the backend definition contract", () => {
    expect(
      workflowDefinitionPayload({
        name: "Application follow-up",
        trigger: "application_created",
        steps: [{ id: "notify", conditions: [], actions: [] }],
        policy: { retry: true },
      }),
    ).toEqual({
      name: "Application follow-up",
      trigger: "application_created",
      definition: { steps: [{ id: "notify", conditions: [], actions: [] }] },
      policy: { retry: true },
    });
  });

  it("does not expose object values as unhelpful error text", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() =>
        Promise.resolve(
          new Response(JSON.stringify({ detail: { code: "invalid" } }), {
            status: 400,
            headers: { "Content-Type": "application/json" },
          }),
        ),
      ),
    );

    await expect(api("/broken")).rejects.toThrow("Request failed (400)");
  });
});
