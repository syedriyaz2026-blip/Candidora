import type { ReactElement } from "react";
import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AppContext } from "../ui";
import {
  PlatformAssessment,
  PlatformOperations,
  PlatformPrivacy,
  PlatformSecurity,
  PlatformStorage,
  PlatformUsage,
  PlatformWorkflows,
} from "./PlatformModules";

type Reply = { body: unknown; status?: number };
const fetchMock = vi.fn<typeof fetch>();
const toast = vi.fn();
let responses: Record<string, unknown>;
let mutation: (path: string, options: RequestInit) => Reply | Promise<Reply>;

const securityPath = "/api/admin/security/events?page_size=50&page=1";
const jobsPath = "/api/admin/operations/jobs?page_size=20&page=1";
const workflowsPath = "/api/admin/workflows";
const reportPath = "/api/admin/privacy/retention-report";
const storagePath = "/api/admin/operations/storage";
const retention = {
  accounts: [
    {
      user_id: "account-1",
      retention_days: 365,
      eligible_after: "2025-11-10T00:00:00Z",
    },
  ],
  resumes: [
    {
      resume_id: "resume-1",
      user_id: "candidate-1",
      retention_days: 90,
      eligible_after: "2026-08-10T00:00:00Z",
    },
  ],
  notifications: [],
};
const reconciliation = {
  dry_run: true,
  objects_scanned: 12,
  references_scanned: 8,
  manifest_rows: 6,
  counts: { unmanifested: 1, orphaned: 1 },
  missing: [],
  unmanifested: ["resume/key-1"],
  registered: [],
  unreadable: [],
  orphaned: ["unknown/key-2"],
  pending_cleanup: [],
  deleted_manifest_objects: [],
  unreferenced_manifests: [],
};

function mount(element: ReactElement, permissions: string[] = []) {
  return render(
    <MemoryRouter>
      <AppContext.Provider
        value={{
          user: {
            id: "operator-1",
            name: "Operator",
            email: "operator@example.test",
            is_admin: false,
            permissions,
          },
          toast,
          refreshUser: vi.fn(),
        }}
      >
        {element}
      </AppContext.Provider>
    </MemoryRouter>,
  );
}

function requests(method = "GET") {
  return fetchMock.mock.calls.filter(
    ([, options]) => (options?.method || "GET") === method,
  );
}

function requestBody(index = 0) {
  return JSON.parse(requests("POST")[index][1]?.body as string);
}

beforeEach(() => {
  toast.mockReset();
  fetchMock.mockReset();
  responses = {
    [securityPath]: {
      items: [
        {
          id: "event-1",
          event_type: "login_failed",
          severity: "HIGH",
          effective_status: "OPEN",
          created_at: "2026-11-10T10:00:00Z",
          latest_resolution: null,
        },
      ],
      total: 1,
      page: 1,
      page_size: 50,
    },
    "/api/admin/operations/health": {
      api: "UP",
      database: "UP",
      queue: { FAILED: 1 },
      failed_jobs: 1,
      webhook_failures: 2,
      notification_failures: 0,
    },
    [jobsPath]: {
      items: ["FAILED", "DEAD", "RETRY", "RUNNING", "COMPLETED"].map(
        (status, index) => ({
          id: `job-${index}`,
          kind: "resume_scan",
          status,
          attempts: 2,
          max_attempts: 3,
          error: status === "FAILED" ? "Provider unavailable" : null,
        }),
      ),
      total: 5,
      page: 1,
      page_size: 20,
    },
    [workflowsPath]: [
      {
        id: "workflow-1",
        name: "Candidate screening",
        version: 2,
        status: "DRAFT",
        approval_status: "PENDING",
        test_mode: true,
        timeout_seconds: 60,
      },
    ],
    [reportPath]: retention,
    [storagePath]: {
      backend: "local",
      usage_bytes: 4096,
      manifest_usage_bytes: 2048,
      manifest_objects: 2,
      manifest_by_category: [
        {
          category: "resumes",
          organization_id: "org-1",
          user_id: "candidate-1",
          objects: 2,
          bytes: 2048,
        },
      ],
      cleanup: { PENDING: 1 },
    },
    "/api/admin/usage/entitlements/user/operator-1": {
      has_subscription: false,
      status: "NONE",
      allotments: {},
      usage: {},
    },
    "/api/assessments/coverage": { buckets: [] },
    "/api/assessments/question-bank?limit=25": [],
    "/api/universal/roles?limit=1000": [
      { id: "role-1", canonical_title: "Engineer" },
    ],
    "/api/universal/subjects": [{ id: "subject-1", name: "Python" }],
    "/api/assessments/question-types": [
      { id: "type-1", name: "Written answer" },
    ],
    "/api/assessments/experience-levels": [
      { id: "level-1", code: "MID_LEVEL", name: "Mid level" },
    ],
    "/api/assessments/generation-jobs?limit=20": [],
  };
  mutation = () => ({ body: { ok: true } });
  fetchMock.mockImplementation(async (input, options = {}) => {
    const path = String(input);
    const reply =
      options.method && options.method !== "GET"
        ? await mutation(path, options)
        : path in responses
          ? { body: responses[path] }
          : { status: 404, body: { detail: `Unexpected query: ${path}` } };
    return new Response(JSON.stringify(reply.body), {
      status: reply.status || 200,
      headers: { "Content-Type": "application/json" },
    });
  });
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("platform module permissions", () => {
  it.each([
    [
      "security",
      <PlatformSecurity />,
      "security.read",
      "Update resolution",
      "login_failed",
    ],
    [
      "operations",
      <PlatformOperations />,
      "operations.read",
      "Retry job",
      "Provider unavailable",
    ],
    [
      "privacy",
      <PlatformPrivacy />,
      "retention.read",
      "Preview eligible records",
      "resume-1",
    ],
    [
      "workflows",
      <PlatformWorkflows />,
      "workflows.read",
      "Review workflow",
      "Candidate screening",
    ],
    [
      "storage",
      <PlatformStorage />,
      "storage.read",
      "Preview reconciliation",
      "org-1",
    ],
  ] as const)(
    "keeps %s readers free of management actions",
    async (_name, element, permission, action, loadedText) => {
      mount(element, [permission]);
      await screen.findByText(loadedText);
      expect(
        screen.queryByRole("button", { name: action }),
      ).not.toBeInTheDocument();
      expect(
        screen.queryByRole("button", { name: "Execute sweep" }),
      ).not.toBeInTheDocument();
      expect(
        screen.queryByRole("button", { name: "Apply referenced manifests" }),
      ).not.toBeInTheDocument();
      expect(requests("POST")).toHaveLength(0);
    },
  );

  it.each([
    PlatformSecurity,
    PlatformOperations,
    PlatformPrivacy,
    PlatformWorkflows,
    PlatformUsage,
    PlatformStorage,
  ])(
    "does not query restricted data without read permissions (%s)",
    (Component) => {
      mount(<Component />);
      expect(fetchMock).not.toHaveBeenCalled();
      expect(
        screen.queryByRole("button", {
          name: /Save|Execute|Preview|Retry job|Look up|Apply referenced/,
        }),
      ).not.toBeInTheDocument();
    },
  );

  it("preserves the assessment reader's conditional generation-job query", async () => {
    mount(<PlatformAssessment />, ["assessment.read"]);
    await screen.findByText("No questions yet");
    expect(requests().map(([path]) => path)).not.toContain(
      "/api/assessments/generation-jobs?limit=20",
    );
    expect(
      screen.queryByRole("button", { name: "Queue 1,000-question target" }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Save pending question" }),
    ).not.toBeInTheDocument();
  });
});

describe("security resolutions", () => {
  it("posts the selected event resolution and refreshes the event list", async () => {
    mutation = () => {
      responses[securityPath] = {
        items: [
          {
            id: "event-1",
            event_type: "login_failed",
            severity: "HIGH",
            effective_status: "RESOLVED",
            latest_resolution: {
              action_taken: "Reset credentials",
              notes: "Confirmed recovery",
            },
          },
        ],
        total: 1,
      };
      return { body: { event_id: "event-1" } };
    };
    mount(<PlatformSecurity />, ["security.read", "security.manage"]);
    fireEvent.click(
      await screen.findByRole("button", { name: "Update resolution" }),
    );
    fireEvent.change(screen.getByLabelText("Resolution status"), {
      target: { value: "RESOLVED" },
    });
    fireEvent.change(screen.getByLabelText("Action taken"), {
      target: { value: "Reset credentials" },
    });
    fireEvent.change(screen.getByLabelText("Investigation notes"), {
      target: { value: "Confirmed recovery" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save resolution" }));
    await screen.findByText("Confirmed recovery");
    expect(requests("POST")[0][0]).toBe(
      "/api/admin/security/events/event-1/resolution",
    );
    expect(requestBody()).toEqual({
      status: "RESOLVED",
      action_taken: "Reset credentials",
      notes: "Confirmed recovery",
    });
    expect(
      screen.queryByLabelText("Resolution status"),
    ).not.toBeInTheDocument();
    expect(toast).toHaveBeenCalledWith("Security resolution recorded");
  });

  it("preserves investigation input and reports a rejected save", async () => {
    mutation = () => ({
      status: 403,
      body: { detail: "Permission was revoked" },
    });
    mount(<PlatformSecurity />, ["security.read", "security.manage"]);
    fireEvent.click(
      await screen.findByRole("button", { name: "Update resolution" }),
    );
    fireEvent.change(screen.getByLabelText("Investigation notes"), {
      target: { value: "Keep these notes" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save resolution" }));
    await waitFor(() =>
      expect(toast).toHaveBeenCalledWith("Permission was revoked", true),
    );
    expect(screen.getByLabelText("Investigation notes")).toHaveValue(
      "Keep these notes",
    );
  });
});

describe("operational job retry", () => {
  it("offers retry only for supported states and refreshes jobs and health", async () => {
    mount(<PlatformOperations />, ["operations.read", "operations.manage"]);
    await screen.findByText("Provider unavailable");
    expect(screen.getAllByRole("button", { name: "Retry job" })).toHaveLength(
      3,
    );
    for (const id of ["job-3", "job-4"])
      expect(
        within(screen.getByText(id).closest("tr")!).queryByRole("button"),
      ).not.toBeInTheDocument();
    fireEvent.click(
      within(screen.getByText("job-0").closest("tr")!).getByRole("button", {
        name: "Retry job",
      }),
    );
    await waitFor(() =>
      expect(toast).toHaveBeenCalledWith("Job queued for retry"),
    );
    expect(requests("POST")[0][0]).toBe(
      "/api/admin/operations/jobs/job-0/retry",
    );
    await waitFor(() =>
      expect(requests().filter(([path]) => path === jobsPath)).toHaveLength(2),
    );
    expect(
      requests().filter(([path]) => path === "/api/admin/operations/health"),
    ).toHaveLength(2);
  });

  it("disables duplicate retries while pending and surfaces a backend conflict", async () => {
    let finish!: (reply: Reply) => void;
    mutation = () =>
      new Promise<Reply>((resolve) => {
        finish = resolve;
      });
    mount(<PlatformOperations />, ["operations.read", "operations.manage"]);
    const buttons = await screen.findAllByRole("button", { name: "Retry job" });
    fireEvent.click(buttons[0]);
    fireEvent.click(buttons[0]);
    expect(buttons[0]).toBeDisabled();
    expect(requests("POST")).toHaveLength(1);
    finish({
      status: 409,
      body: { detail: "Only failed or retryable jobs can be retried" },
    });
    await waitFor(() =>
      expect(toast).toHaveBeenCalledWith(
        "Only failed or retryable jobs can be retried",
        true,
      ),
    );
    expect(screen.getByText("Provider unavailable")).toBeInTheDocument();
  });

  it("filters jobs and paginates the backend result", async () => {
    responses["/api/admin/operations/jobs?page_size=20&page=1&status=FAILED"] =
      { items: [], total: 25, page: 1 };
    responses["/api/admin/operations/jobs?page_size=20&page=2&status=FAILED"] =
      {
        items: [
          {
            id: "older-job",
            kind: "mail",
            status: "FAILED",
            attempts: 3,
            max_attempts: 3,
          },
        ],
        total: 25,
        page: 2,
      };
    mount(<PlatformOperations />, ["operations.read"]);
    await screen.findByText("Provider unavailable");
    fireEvent.change(screen.getByLabelText("Job status"), {
      target: { value: "FAILED" },
    });
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Next page" })).toBeEnabled(),
    );
    fireEvent.click(screen.getByRole("button", { name: "Next page" }));
    await screen.findByText("older-job");
    expect(screen.getByText("Page 2 · 25 records")).toBeInTheDocument();
  });
});

describe("governed retention", () => {
  it("requires a successful preview, executes the real sweep, and shows processed records", async () => {
    mutation = (path) =>
      path.endsWith("dry_run=true")
        ? { body: { dry_run: true, eligible: retention } }
        : {
            body: {
              dry_run: false,
              deleted_or_redacted: { resumes: ["resume-1"], messages: [] },
            },
          };
    mount(<PlatformPrivacy />, ["retention.read", "retention.manage"]);
    expect(
      screen.getByRole("button", { name: "Execute sweep" }),
    ).toBeDisabled();
    fireEvent.click(
      screen.getByRole("button", { name: "Preview eligible records" }),
    );
    await screen.findByText("Sweep preview");
    expect(
      screen.getAllByText(/accounts are not deleted/).length,
    ).toBeGreaterThan(0);
    fireEvent.click(screen.getByRole("button", { name: "Execute sweep" }));
    await screen.findByText("Deleted or redacted records");
    expect(requests("POST").map(([path]) => path)).toEqual([
      "/api/admin/privacy/retention-sweep?dry_run=true",
      "/api/admin/privacy/retention-sweep?dry_run=false",
    ]);
    expect(
      screen.getByRole("button", { name: "Execute sweep" }),
    ).toBeDisabled();
    await waitFor(() =>
      expect(requests().filter(([path]) => path === reportPath)).toHaveLength(2),
    );
    expect(screen.getByText("View processed records")).toBeInTheDocument();
  });

  it("invalidates a prior preview when a new preview fails", async () => {
    mutation = () => ({ body: { dry_run: true, eligible: retention } });
    mount(<PlatformPrivacy />, ["retention.read", "retention.manage"]);
    fireEvent.click(
      screen.getByRole("button", { name: "Preview eligible records" }),
    );
    await screen.findByText("Sweep preview");
    mutation = () => ({
      status: 403,
      body: { detail: "Retention permission required" },
    });
    fireEvent.click(
      screen.getByRole("button", { name: "Preview eligible records" }),
    );
    await waitFor(() =>
      expect(toast).toHaveBeenCalledWith("Retention permission required", true),
    );
    expect(
      screen.getByRole("button", { name: "Execute sweep" }),
    ).toBeDisabled();
    expect(screen.queryByText("Sweep preview")).not.toBeInTheDocument();
  });
});

describe("workflow governance", () => {
  it("saves approval and permits activation only after the approved version reloads", async () => {
    mutation = (_path, options) => {
      const data = JSON.parse(options.body as string);
      const workflow = (
        responses[workflowsPath] as Record<string, unknown>[]
      )[0];
      responses[workflowsPath] = [
        {
          ...workflow,
          ...(data.status === "APPROVED"
            ? { approval_status: "APPROVED" }
            : { status: data.status }),
          test_mode: data.test_mode,
          timeout_seconds: data.timeout_seconds,
        },
      ];
      return { body: (responses[workflowsPath] as unknown[])[0] };
    };
    mount(<PlatformWorkflows />, ["workflows.read", "workflows.manage"]);
    fireEvent.click(
      await screen.findByRole("button", { name: "Review workflow" }),
    );
    expect(
      screen.queryByRole("option", { name: /^ACTIVE$/ }),
    ).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Review decision"), {
      target: { value: "APPROVED" },
    });
    fireEvent.change(screen.getByLabelText("Review reason"), {
      target: { value: "Version 2 reviewed" },
    });
    fireEvent.change(screen.getByLabelText("Timeout (seconds)"), {
      target: { value: "120" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save review" }));
    await screen.findByText("approved");
    expect(requests("POST")[0][0]).toBe(
      "/api/admin/workflows/workflow-1/review",
    );
    expect(requestBody()).toEqual({
      status: "APPROVED",
      reason: "Version 2 reviewed",
      test_mode: true,
      timeout_seconds: 120,
    });
    fireEvent.click(screen.getByRole("button", { name: "Review workflow" }));
    fireEvent.change(screen.getByLabelText("Review decision"), {
      target: { value: "ACTIVE" },
    });
    fireEvent.click(screen.getByLabelText("Test mode"));
    fireEvent.click(screen.getByRole("button", { name: "Save review" }));
    await screen.findByText("active");
    expect(requestBody(1)).toEqual({
      status: "ACTIVE",
      reason: "",
      test_mode: false,
      timeout_seconds: 120,
    });
  });

  it("leaves review input available after a rejected transition", async () => {
    mutation = () => ({
      status: 409,
      body: { detail: "Workflow must be approved before activation" },
    });
    mount(<PlatformWorkflows />, ["workflows.read", "workflows.manage"]);
    fireEvent.click(
      await screen.findByRole("button", { name: "Review workflow" }),
    );
    fireEvent.change(screen.getByLabelText("Review reason"), {
      target: { value: "Recheck this version" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Save review" }));
    await waitFor(() =>
      expect(toast).toHaveBeenCalledWith(
        "Workflow must be approved before activation",
        true,
      ),
    );
    expect(screen.getByLabelText("Review reason")).toHaveValue(
      "Recheck this version",
    );
  });
});

describe("subscriber entitlement queries", () => {
  it.each(["organization", "agency"])(
    "queries an entered %s only on submission and renders allotments and usage",
    async (type) => {
      responses[`/api/admin/usage/entitlements/${type}/tenant%2Fone`] = {
        has_subscription: true,
        status: "ACTIVE",
        plan: { name: "pro", display_name: "Professional" },
        allotments: { resumes: 0, ai_credits: -1 },
        usage: { resumes: { used: 7, limit: 10 } },
      };
      mount(<PlatformUsage />, ["usage.read"]);
      await screen.findByText("No subscription");
      fireEvent.change(screen.getByLabelText("Subscriber type"), {
        target: { value: type },
      });
      fireEvent.change(screen.getByLabelText("Subscriber ID"), {
        target: { value: " tenant/one " },
      });
      expect(fetchMock).toHaveBeenCalledTimes(1);
      fireEvent.click(
        screen.getByRole("button", { name: "Look up entitlements" }),
      );
      await screen.findByText("Professional");
      expect(requests()[1][0]).toBe(
        `/api/admin/usage/entitlements/${type}/tenant%2Fone`,
      );
      expect(screen.getByText("Unlimited")).toBeInTheDocument();
      const row = screen.getByText("resumes").closest("tr")!;
      expect(within(row).getByText("0")).toBeInTheDocument();
      expect(within(row).getByText("7")).toBeInTheDocument();
      expect(within(row).getByText("10")).toBeInTheDocument();
      expect(requests("POST")).toHaveLength(0);
    },
  );

  it("shows scoped lookup errors without displaying stale entitlement results", async () => {
    mount(<PlatformUsage />, ["usage.read"]);
    await screen.findByText("No subscription");
    fireEvent.change(screen.getByLabelText("Subscriber ID"), {
      target: { value: "outside-scope" },
    });
    fireEvent.click(
      screen.getByRole("button", { name: "Look up entitlements" }),
    );
    await screen.findByRole("alert");
    expect(screen.queryByText("No subscription")).not.toBeInTheDocument();
  });
});

describe("storage reconciliation", () => {
  it("previews and applies manifests with the display limit, retaining object-level errors", async () => {
    mutation = (path) => ({
      body: path.includes("dry_run=true")
        ? reconciliation
        : {
            ...reconciliation,
            dry_run: false,
            registered: [{ key: "resume/key-1", source_type: "RESUME" }],
            unreadable: [{ key: "broken/key", error: "Unable to decrypt" }],
          },
    });
    mount(<PlatformStorage />, ["storage.read", "storage.manage"]);
    await screen.findByText("org-1");
    expect(
      screen.getByRole("button", { name: "Apply referenced manifests" }),
    ).toBeDisabled();
    fireEvent.change(
      screen.getByLabelText("Maximum records shown per category"),
      { target: { value: "25" } },
    );
    fireEvent.click(
      screen.getByRole("button", { name: "Preview reconciliation" }),
    );
    await screen.findByText("Reconciliation preview");
    expect(screen.getByText("unknown/key-2")).toBeInTheDocument();
    fireEvent.click(
      screen.getByRole("button", { name: "Apply referenced manifests" }),
    );
    await screen.findByText("Unable to decrypt");
    expect(requests("POST").map(([path]) => path)).toEqual([
      "/api/admin/operations/storage/reconcile?dry_run=true&limit=25",
      "/api/admin/operations/storage/reconcile?dry_run=false&limit=25",
    ]);
    expect(screen.getByText("Reconciliation result")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Apply referenced manifests" }),
    ).toBeDisabled();
    expect(requests().filter(([path]) => path === storagePath)).toHaveLength(2);
  });

  it("validates limits and invalidates the preview when the limit changes", async () => {
    mutation = () => ({ body: reconciliation });
    mount(<PlatformStorage />, ["storage.read", "storage.manage"]);
    const limit = screen.getByLabelText("Maximum records shown per category");
    fireEvent.change(limit, { target: { value: "5001" } });
    expect(
      screen.getByRole("button", { name: "Preview reconciliation" }),
    ).toBeDisabled();
    fireEvent.change(limit, { target: { value: "500" } });
    fireEvent.click(
      screen.getByRole("button", { name: "Preview reconciliation" }),
    );
    await screen.findByText("Reconciliation preview");
    fireEvent.change(limit, { target: { value: "100" } });
    expect(
      screen.getByRole("button", { name: "Apply referenced manifests" }),
    ).toBeDisabled();
    expect(
      screen.queryByText("Reconciliation preview"),
    ).not.toBeInTheDocument();
  });

  it("reports reconciliation failure and requires a new preview", async () => {
    mutation = (path) =>
      path.includes("dry_run=true")
        ? { body: reconciliation }
        : { status: 503, body: { detail: "Storage provider unavailable" } };
    mount(<PlatformStorage />, ["storage.read", "storage.manage"]);
    fireEvent.click(
      screen.getByRole("button", { name: "Preview reconciliation" }),
    );
    await screen.findByText("Reconciliation preview");
    fireEvent.click(
      screen.getByRole("button", { name: "Apply referenced manifests" }),
    );
    await waitFor(() =>
      expect(toast).toHaveBeenCalledWith("Storage provider unavailable", true),
    );
    expect(
      screen.getByRole("button", { name: "Apply referenced manifests" }),
    ).toBeDisabled();
    expect(screen.queryByText("Reconciliation result")).not.toBeInTheDocument();
  });
});

describe("assessment manager connectivity", () => {
  it("loads and queues generation jobs without weakening the reader permission gate", async () => {
    mount(<PlatformAssessment />, ["assessment.read", "assessment.manage"]);
    await screen.findByRole("option", { name: "Engineer" });
    expect(requests().map(([path]) => path)).toContain(
      "/api/assessments/generation-jobs?limit=20",
    );
    fireEvent.change(screen.getByLabelText("Universal role"), {
      target: { value: "role-1" },
    });
    fireEvent.change(screen.getByLabelText("Subject"), {
      target: { value: "subject-1" },
    });
    fireEvent.click(
      screen.getByRole("button", { name: "Queue 1,000-question target" }),
    );
    await waitFor(() =>
      expect(toast).toHaveBeenCalledWith("Replenishment job queued"),
    );
    expect(requests("POST")[0][0]).toBe("/api/assessments/generation-jobs");
    expect(requestBody()).toEqual({
      role_id: "role-1",
      subject_id: "subject-1",
      difficulty_code: "MODERATE",
      experience_level_code: "MID_LEVEL",
      target_count: 1000,
    });
  });
});
