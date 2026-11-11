import { useState, type ReactNode } from "react";
import {
  Activity,
  ArrowLeft,
  BookOpen,
  Gauge,
  HardDrive,
  RefreshCw,
  Scale,
  ShieldCheck,
  Workflow,
} from "lucide-react";
import { NavLink } from "react-router-dom";
import { adminApi, hasAnyPermission, parseInstant, send } from "../api";
import {
  Badge,
  Button,
  Empty,
  Field,
  LoadState,
  PageHeader,
  Panel,
  useAction,
  useApp,
  useQuery,
} from "../ui";

function ModuleFrame({
  title,
  description,
  icon: Icon,
  children,
}: {
  title: string;
  description: string;
  icon: typeof Activity;
  children: ReactNode;
}) {
  return (
    <div className="page-stack">
      <PageHeader
        eyebrow="PLATFORM ADMINISTRATION"
        title={title}
        description={description}
      >
        <NavLink className="button ghost" to="/admin/platform">
          <ArrowLeft size={16} /> Control center
        </NavLink>
      </PageHeader>
      <div className="panel-heading">
        <Icon size={20} />
        <span className="muted">
          Backend authorization is enforced for every operation.
        </span>
      </div>
      {children}
    </div>
  );
}

type PageResult<T> = {
  items: T[];
  total: number;
  page: number;
  page_size: number;
};
const readable = (value: string) => value.replaceAll("_", " ");
const dateLabel = (value?: string | null) =>
  parseInstant(value)?.toLocaleString() || "—";

function Pagination({
  page,
  size,
  total,
  loading,
  onChange,
}: {
  page: number;
  size: number;
  total: number;
  loading: boolean;
  onChange: (page: number) => void;
}) {
  return (
    <div className="inline-actions" aria-label="Pagination">
      <Button
        variant="ghost"
        disabled={loading || page <= 1}
        onClick={() => onChange(page - 1)}
      >
        Previous page
      </Button>
      <span>
        Page {page} · {total} records
      </span>
      <Button
        variant="ghost"
        disabled={loading || page * size >= total}
        onClick={() => onChange(page + 1)}
      >
        Next page
      </Button>
    </div>
  );
}

type SecurityEvent = {
  id: string;
  event_type: string;
  severity: string;
  effective_status?: string;
  resolution_status?: string;
  created_at?: string;
  target_type?: string;
  target_id?: string;
  investigation_notes?: string;
  latest_resolution?: {
    status: string;
    action_taken: string;
    notes: string;
  } | null;
};

export function PlatformSecurity() {
  const { user } = useApp();
  const canRead = hasAnyPermission(user, ["security.read"]);
  const canManage = hasAnyPermission(user, ["security.manage"]);
  const [page, setPage] = useState(1);
  const events = useQuery<PageResult<SecurityEvent>>(
    canRead ? `/admin/security/events?page_size=50&page=${page}` : "",
  );
  const { act, busy } = useAction();
  const [selected, setSelected] = useState<SecurityEvent | null>(null);
  const [resolution, setResolution] = useState({
    status: "INVESTIGATING",
    action_taken: "",
    notes: "",
  });
  return (
    <ModuleFrame
      title="Security operations"
      description="Review structured security events and investigation status."
      icon={ShieldCheck}
    >
      {canRead ? (
        <Panel
          title="Recent security events"
          action={
            <Button variant="ghost" onClick={events.reload}>
              <RefreshCw size={16} /> Refresh
            </Button>
          }
        >
          <LoadState
            loading={events.loading}
            error={events.error}
            retry={events.reload}
          >
            {events.data?.items.length ? (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Event / target</th>
                      <th>Severity</th>
                      <th>Status</th>
                      <th>Investigation</th>
                      <th>Created</th>
                      {canManage && <th>Actions</th>}
                    </tr>
                  </thead>
                  <tbody>
                    {events.data.items.map((event) => (
                      <tr key={event.id}>
                        <td>
                          <strong>{event.event_type}</strong>
                          <div>{event.id}</div>
                          <small>
                            {event.target_type} {event.target_id}
                          </small>
                        </td>
                        <td>
                          <Badge>{event.severity}</Badge>
                        </td>
                        <td>
                          <Badge>
                            {event.effective_status ||
                              event.resolution_status ||
                              "OPEN"}
                          </Badge>
                        </td>
                        <td>
                          {event.latest_resolution?.action_taken && (
                            <div>{event.latest_resolution.action_taken}</div>
                          )}
                          {event.latest_resolution?.notes ||
                            event.investigation_notes ||
                            "—"}
                        </td>
                        <td>{dateLabel(event.created_at)}</td>
                        {canManage && (
                          <td>
                            <Button
                              variant="secondary"
                              busy={busy}
                              onClick={() => {
                                setSelected(event);
                                setResolution({
                                  status:
                                    event.effective_status || "INVESTIGATING",
                                  action_taken: "",
                                  notes: "",
                                });
                              }}
                            >
                              Update resolution
                            </Button>
                          </td>
                        )}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <Empty
                title="No security events"
                text="There are no events in the current scope."
              />
            )}
          </LoadState>
          <Pagination
            page={page}
            size={50}
            total={events.data?.total || 0}
            loading={events.loading}
            onChange={setPage}
          />
        </Panel>
      ) : (
        <p className="muted">Security event access requires security.read.</p>
      )}
      {canRead && canManage && selected && (
        <Panel
          title="Record a security resolution"
          subtitle={`${selected.event_type} · ${selected.id}`}
        >
          <form
            className="form-grid compact-grid"
            onSubmit={(event) => {
              event.preventDefault();
              void act(async () => {
                await adminApi.resolveSecurityEvent(
                  encodeURIComponent(selected.id),
                  resolution,
                );
                setSelected(null);
                events.reload();
              }, "Security resolution recorded");
            }}
          >
            <Field label="Resolution status">
              <select
                value={resolution.status}
                onChange={(event) =>
                  setResolution({ ...resolution, status: event.target.value })
                }
              >
                {[
                  "OPEN",
                  "INVESTIGATING",
                  "CONTAINED",
                  "RESOLVED",
                  "DISMISSED",
                ].map((status) => (
                  <option key={status} value={status}>
                    {readable(status)}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Action taken">
              <input
                maxLength={500}
                value={resolution.action_taken}
                onChange={(event) =>
                  setResolution({
                    ...resolution,
                    action_taken: event.target.value,
                  })
                }
              />
            </Field>
            <Field label="Investigation notes">
              <textarea
                rows={3}
                maxLength={2000}
                value={resolution.notes}
                onChange={(event) =>
                  setResolution({ ...resolution, notes: event.target.value })
                }
              />
            </Field>
            <div className="inline-actions">
              <Button type="submit" busy={busy}>
                Save resolution
              </Button>
              <Button
                variant="ghost"
                disabled={busy}
                onClick={() => setSelected(null)}
              >
                Cancel
              </Button>
            </div>
          </form>
        </Panel>
      )}
    </ModuleFrame>
  );
}

type OperationJob = {
  id: string;
  kind: string;
  status: string;
  attempts: number;
  max_attempts: number;
  error?: string | null;
  available_at?: string;
  target_id?: string;
};
type OperationsHealth = {
  queue?: Record<string, number>;
  failed_jobs?: number;
  webhook_failures?: number;
  notification_failures?: number;
  [key: string]: unknown;
};

export function PlatformOperations() {
  const { user } = useApp();
  const canRead = hasAnyPermission(user, ["operations.read"]);
  const canManage = hasAnyPermission(user, ["operations.manage"]);
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState("");
  const health = useQuery<OperationsHealth>(
    canRead ? "/admin/operations/health" : "",
  );
  const jobs = useQuery<PageResult<OperationJob>>(
    canRead
      ? `/admin/operations/jobs?page_size=20&page=${page}${status ? `&status=${status}` : ""}`
      : "",
  );
  const { act, busy } = useAction();
  return (
    <ModuleFrame
      title="Platform operations"
      description="Monitor service health, queue state, and operational jobs."
      icon={Activity}
    >
      {canRead ? (
        <>
          <Panel
            title="Service health"
            action={
              <Button variant="ghost" onClick={health.reload}>
                <RefreshCw size={16} /> Refresh
              </Button>
            }
          >
            <LoadState
              loading={health.loading}
              error={health.error}
              retry={health.reload}
            >
              <div className="status-list">
                {Object.entries(health.data || {})
                  .filter(([key]) =>
                    [
                      "api",
                      "database",
                      "storage",
                      "redis",
                      "worker",
                      "scheduler",
                      "email",
                      "payment_provider",
                      "migrations",
                      "backups",
                    ].includes(key),
                  )
                  .map(([key, value]) => (
                    <div className="status-row" key={key}>
                      <span>{readable(key)}</span>
                      <Badge>{String(value)}</Badge>
                    </div>
                  ))}
              </div>
              <div className="status-list">
                {Object.entries(health.data?.queue || {}).map(
                  ([state, count]) => (
                    <div className="status-row" key={state}>
                      <span>Queue: {readable(state)}</span>
                      <strong>{count}</strong>
                    </div>
                  ),
                )}
              </div>
              <p>
                Failed jobs: {health.data?.failed_jobs ?? "—"} · Webhook
                failures: {health.data?.webhook_failures ?? "—"} · Notification
                failures: {health.data?.notification_failures ?? "—"}
              </p>
            </LoadState>
          </Panel>
          <Panel
            title="Operational jobs"
            action={
              <Button variant="ghost" onClick={jobs.reload}>
                <RefreshCw size={16} /> Refresh
              </Button>
            }
          >
            <Field label="Job status">
              <select
                value={status}
                onChange={(event) => {
                  setStatus(event.target.value);
                  setPage(1);
                }}
              >
                <option value="">All statuses</option>
                {[
                  "PENDING",
                  "RUNNING",
                  "FAILED",
                  "DEAD",
                  "RETRY",
                  "COMPLETED",
                  "CANCELLED",
                ].map((value) => (
                  <option key={value} value={value}>
                    {readable(value)}
                  </option>
                ))}
              </select>
            </Field>
            <LoadState
              loading={jobs.loading}
              error={jobs.error}
              retry={jobs.reload}
            >
              {jobs.data?.items.length ? (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Job / target</th>
                        <th>Status</th>
                        <th>Attempts</th>
                        <th>Error</th>
                        <th>Available</th>
                        {canManage && <th>Actions</th>}
                      </tr>
                    </thead>
                    <tbody>
                      {jobs.data.items.map((job) => (
                        <tr key={job.id}>
                          <td>
                            <strong>{readable(job.kind)}</strong>
                            <div>{job.id}</div>
                            <small>{job.target_id}</small>
                          </td>
                          <td>
                            <Badge>{job.status}</Badge>
                          </td>
                          <td>
                            {job.attempts} / {job.max_attempts}
                          </td>
                          <td>{job.error || "—"}</td>
                          <td>{dateLabel(job.available_at)}</td>
                          {canManage && (
                            <td>
                              {["FAILED", "DEAD", "RETRY"].includes(
                                job.status,
                              ) && (
                                <Button
                                  variant="secondary"
                                  busy={busy}
                                  onClick={() =>
                                    void act(async () => {
                                      await send(
                                        `/admin/operations/jobs/${encodeURIComponent(job.id)}/retry`,
                                        {},
                                      );
                                      jobs.reload();
                                      health.reload();
                                    }, "Job queued for retry")
                                  }
                                >
                                  Retry job
                                </Button>
                              )}
                            </td>
                          )}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <Empty
                  title="No jobs"
                  text="No operational jobs match the selected status in this scope."
                />
              )}
            </LoadState>
            <Pagination
              page={page}
              size={20}
              total={jobs.data?.total || 0}
              loading={jobs.loading}
              onChange={setPage}
            />
          </Panel>
        </>
      ) : (
        <p className="muted">Operations access requires operations.read.</p>
      )}
    </ModuleFrame>
  );
}

type RetentionRecord = {
  user_id?: string;
  sender_id?: string;
  recipient_id?: string;
  resume_id?: string;
  report_id?: string;
  document_id?: string;
  notification_id?: string;
  message_id?: string;
  eligible_after?: string;
  retention_days?: number;
};
type RetentionReport = Record<string, RetentionRecord[]>;
type SweepResult = {
  dry_run: boolean;
  eligible?: RetentionReport;
  deleted_or_redacted?: Record<string, string[]>;
};

function RetentionRecords({ records }: { records: RetentionReport }) {
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Category</th>
            <th>Eligible records</th>
            <th>Record details</th>
          </tr>
        </thead>
        <tbody>
          {Object.entries(records).map(([category, rows]) => (
            <tr key={category}>
              <td>
                {readable(category)}
                {category === "accounts" && (
                  <small>
                    {" "}
                    · Report only; accounts are not deleted by this sweep.
                  </small>
                )}
              </td>
              <td>{rows.length}</td>
              <td>
                {rows.length > 0 && (
                  <details>
                    <summary>View {rows.length} records</summary>
                    <table>
                      <thead>
                        <tr>
                          <th>Record</th>
                          <th>User / sender</th>
                          <th>Recipient</th>
                          <th>Retention days</th>
                          <th>Eligibility cutoff</th>
                        </tr>
                      </thead>
                      <tbody>
                        {rows.map((row, index) => (
                          <tr key={index}>
                            <td>
                              {row.resume_id ||
                                row.report_id ||
                                row.document_id ||
                                row.notification_id ||
                                row.message_id ||
                                row.user_id ||
                                "—"}
                            </td>
                            <td>{row.user_id || row.sender_id || "—"}</td>
                            <td>{row.recipient_id || "—"}</td>
                            <td>{row.retention_days ?? "—"}</td>
                            <td>{dateLabel(row.eligible_after)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </details>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function PlatformPrivacy() {
  const { user } = useApp();
  const canRead = hasAnyPermission(user, ["retention.read"]);
  const canManage = hasAnyPermission(user, ["retention.manage"]);
  const report = useQuery<RetentionReport>(
    canRead ? "/admin/privacy/retention-report" : "",
  );
  const { act, busy } = useAction();
  const [result, setResult] = useState<SweepResult | null>(null);
  return (
    <ModuleFrame
      title="Privacy and retention"
      description="Review eligible records and execute governed retention operations."
      icon={Scale}
    >
      {canRead && (
        <Panel
          title="Retention report"
          action={
            <Button
              variant="ghost"
              onClick={() => {
                setResult(null);
                report.reload();
              }}
            >
              <RefreshCw size={16} /> Refresh
            </Button>
          }
        >
          <LoadState
            loading={report.loading}
            error={report.error}
            retry={report.reload}
          >
            {report.data && <RetentionRecords records={report.data} />}
          </LoadState>
        </Panel>
      )}
      <Panel
        title="Controlled sweep"
        subtitle="The current sweep covers platform-wide eligible data and honors active legal holds. Both preview and execution require retention.manage."
      >
        {canManage ? (
          <>
            <p>
              Preview the categories before execution. Execution recalculates
              eligibility and deletes or redacts eligible resumes, interview
              evidence, messages, documents, and notifications.
            </p>
            <div className="inline-actions">
              <Button
                variant="secondary"
                busy={busy}
                onClick={() => {
                  setResult(null);
                  void act(
                    async () =>
                      setResult(
                        (await adminApi.runRetentionSweep(true)) as SweepResult,
                      ),
                    "Retention preview ready",
                  );
                }}
              >
                Preview eligible records
              </Button>
              <Button
                busy={busy}
                disabled={!result?.dry_run || !result.eligible}
                onClick={() => {
                  setResult(null);
                  void act(async () => {
                    setResult(
                      (await adminApi.runRetentionSweep(false)) as SweepResult,
                    );
                    report.reload();
                  }, "Retention sweep completed");
                }}
              >
                Execute sweep
              </Button>
            </div>
            {result?.dry_run && result.eligible && (
              <>
                <h3>Sweep preview</h3>
                <RetentionRecords records={result.eligible} />
              </>
            )}
            {result && !result.dry_run && result.deleted_or_redacted && (
              <>
                <h3>Deleted or redacted records</h3>
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Category</th>
                        <th>Processed</th>
                        <th>Record IDs</th>
                      </tr>
                    </thead>
                    <tbody>
                      {Object.entries(result.deleted_or_redacted).map(
                        ([category, ids]) => (
                          <tr key={category}>
                            <td>{readable(category)}</td>
                            <td>{ids.length}</td>
                            <td>
                              {ids.length ? (
                                <details>
                                  <summary>View processed records</summary>
                                  <ul>
                                    {ids.map((id) => (
                                      <li key={id}>{id}</li>
                                    ))}
                                  </ul>
                                </details>
                              ) : (
                                "—"
                              )}
                            </td>
                          </tr>
                        ),
                      )}
                    </tbody>
                  </table>
                </div>
              </>
            )}
          </>
        ) : (
          <p className="muted">
            Your role cannot preview or execute retention sweeps.
          </p>
        )}
      </Panel>
    </ModuleFrame>
  );
}

type PlatformWorkflow = {
  id: string;
  name: string;
  version: number;
  status: string;
  approval_status: string;
  test_mode: boolean;
  timeout_seconds?: number;
};

export function PlatformWorkflows() {
  const { user } = useApp();
  const canRead = hasAnyPermission(user, ["workflows.read"]);
  const canManage = hasAnyPermission(user, ["workflows.manage"]);
  const workflows = useQuery<PlatformWorkflow[]>(
    canRead ? "/admin/workflows" : "",
  );
  const { act, busy } = useAction();
  const [selected, setSelected] = useState<PlatformWorkflow | null>(null);
  const [review, setReview] = useState({
    status: "UNDER_REVIEW",
    reason: "",
    test_mode: true,
    timeout_seconds: "",
  });
  return (
    <ModuleFrame
      title="Workflow governance"
      description="Inspect platform workflow versions and record approval decisions."
      icon={Workflow}
    >
      {canRead ? (
        <Panel
          title="Platform workflows"
          action={
            <Button variant="ghost" onClick={workflows.reload}>
              <RefreshCw size={16} /> Refresh
            </Button>
          }
        >
          <LoadState
            loading={workflows.loading}
            error={workflows.error}
            retry={workflows.reload}
          >
            {workflows.data?.length ? (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Name</th>
                      <th>Version</th>
                      <th>Status</th>
                      <th>Approval</th>
                      <th>Test mode</th>
                      <th>Timeout</th>
                      {canManage && <th>Actions</th>}
                    </tr>
                  </thead>
                  <tbody>
                    {workflows.data.map((workflow) => (
                      <tr key={workflow.id}>
                        <td>{workflow.name}</td>
                        <td>{workflow.version}</td>
                        <td>
                          <Badge>{workflow.status}</Badge>
                        </td>
                        <td>
                          <Badge>{workflow.approval_status}</Badge>
                        </td>
                        <td>{workflow.test_mode ? "Yes" : "No"}</td>
                        <td>
                          {workflow.timeout_seconds == null
                            ? "—"
                            : `${workflow.timeout_seconds}s`}
                        </td>
                        {canManage && (
                          <td>
                            <Button
                              variant="secondary"
                              busy={busy}
                              onClick={() => {
                                setSelected(workflow);
                                setReview({
                                  status: "UNDER_REVIEW",
                                  reason: "",
                                  test_mode: workflow.test_mode,
                                  timeout_seconds:
                                    workflow.timeout_seconds?.toString() || "",
                                });
                              }}
                            >
                              Review workflow
                            </Button>
                          </td>
                        )}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <Empty
                title="No workflows"
                text="No platform workflows are configured."
              />
            )}
          </LoadState>
        </Panel>
      ) : (
        <p className="muted">Workflow access requires workflows.read.</p>
      )}
      {canRead && canManage && selected && (
        <Panel
          title="Workflow review"
          subtitle={`${selected.name} · Version ${selected.version}`}
        >
          <form
            className="form-grid compact-grid"
            onSubmit={(event) => {
              event.preventDefault();
              void act(async () => {
                await adminApi.reviewWorkflow(encodeURIComponent(selected.id), {
                  status: review.status,
                  reason: review.reason,
                  test_mode: review.test_mode,
                  ...(review.timeout_seconds
                    ? { timeout_seconds: Number(review.timeout_seconds) }
                    : {}),
                });
                setSelected(null);
                workflows.reload();
              }, "Workflow review saved");
            }}
          >
            <Field
              label="Review decision"
              hint="Activation is available after approval has been saved."
            >
              <select
                value={review.status}
                onChange={(event) =>
                  setReview({ ...review, status: event.target.value })
                }
              >
                {[
                  "UNDER_REVIEW",
                  "APPROVED",
                  "REJECTED",
                  ...(selected.approval_status === "APPROVED"
                    ? ["ACTIVE"]
                    : []),
                  "PAUSED",
                  "DEPRECATED",
                  "ARCHIVED",
                ].map((status) => (
                  <option key={status} value={status}>
                    {readable(status)}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Review reason">
              <textarea
                maxLength={1000}
                rows={3}
                value={review.reason}
                onChange={(event) =>
                  setReview({ ...review, reason: event.target.value })
                }
              />
            </Field>
            <Field label="Test mode">
              <input
                type="checkbox"
                checked={review.test_mode}
                onChange={(event) =>
                  setReview({ ...review, test_mode: event.target.checked })
                }
              />
            </Field>
            <Field label="Timeout (seconds)">
              <input
                type="number"
                min={1}
                max={86400}
                step={1}
                value={review.timeout_seconds}
                onChange={(event) =>
                  setReview({ ...review, timeout_seconds: event.target.value })
                }
              />
            </Field>
            <div className="inline-actions">
              <Button type="submit" busy={busy}>
                Save review
              </Button>
              <Button
                variant="ghost"
                disabled={busy}
                onClick={() => setSelected(null)}
              >
                Cancel
              </Button>
            </div>
          </form>
        </Panel>
      )}
    </ModuleFrame>
  );
}

type Entitlements = {
  has_subscription: boolean;
  status: string;
  plan?: { display_name?: string; name: string } | null;
  current_period_start?: string;
  current_period_end?: string;
  allotments?: Record<string, number>;
  usage?: Record<string, { used: number; limit: number }>;
};

export function PlatformUsage() {
  const { user } = useApp();
  const canRead = hasAnyPermission(user, ["usage.read"]);
  const [subscriber, setSubscriber] = useState({ type: "user", id: user.id });
  const [query, setQuery] = useState(subscriber);
  const usage = useQuery<Entitlements>(
    canRead && query.id
      ? `/admin/usage/entitlements/${query.type}/${encodeURIComponent(query.id)}`
      : "",
  );
  const features = [
    ...new Set([
      ...Object.keys(usage.data?.allotments || {}),
      ...Object.keys(usage.data?.usage || {}),
    ]),
  ];
  return (
    <ModuleFrame
      title="Usage and entitlements"
      description="Query user, organization, or agency entitlements within your authorized scope."
      icon={Gauge}
    >
      {canRead ? (
        <>
          <Panel title="Subscriber lookup">
            <form
              className="form-grid compact-grid"
              onSubmit={(event) => {
                event.preventDefault();
                const next = { ...subscriber, id: subscriber.id.trim() };
                if (!next.id) return;
                if (next.type === query.type && next.id === query.id)
                  usage.reload();
                else setQuery(next);
              }}
            >
              <Field label="Subscriber type">
                <select
                  value={subscriber.type}
                  onChange={(event) =>
                    setSubscriber({ ...subscriber, type: event.target.value })
                  }
                >
                  <option value="user">User</option>
                  <option value="organization">Organization</option>
                  <option value="agency">Agency</option>
                </select>
              </Field>
              <Field
                label="Subscriber ID"
                hint="Enter an ID you are authorized to inspect."
              >
                <input
                  required
                  value={subscriber.id}
                  onChange={(event) =>
                    setSubscriber({ ...subscriber, id: event.target.value })
                  }
                />
              </Field>
              <Button
                type="submit"
                disabled={!subscriber.id.trim()}
                busy={usage.loading}
              >
                Look up entitlements
              </Button>
            </form>
          </Panel>
          <Panel
            title="Subscriber entitlements"
            subtitle={`${readable(query.type)} · ${query.id}`}
          >
            <LoadState
              loading={usage.loading}
              error={usage.error}
              retry={usage.reload}
            >
              {usage.data && (
                <>
                  <div className="status-list">
                    <div className="status-row">
                      <span>Subscription status</span>
                      <Badge>{usage.data.status}</Badge>
                    </div>
                    <div className="status-row">
                      <span>Plan</span>
                      <strong>
                        {usage.data.plan?.display_name ||
                          usage.data.plan?.name ||
                          "No plan"}
                      </strong>
                    </div>
                  </div>
                  {usage.data.current_period_start && (
                    <p>
                      Current period:{" "}
                      {dateLabel(usage.data.current_period_start)} –{" "}
                      {dateLabel(usage.data.current_period_end)}
                    </p>
                  )}
                  {!usage.data.has_subscription && (
                    <Empty
                      title="No subscription"
                      text="No subscription is recorded for this subscriber."
                    />
                  )}
                  {features.length > 0 && (
                    <div className="table-wrap">
                      <table>
                        <thead>
                          <tr>
                            <th>Feature</th>
                            <th>Allotment</th>
                            <th>Used this period</th>
                            <th>Period limit</th>
                          </tr>
                        </thead>
                        <tbody>
                          {features.map((feature) => (
                            <tr key={feature}>
                              <td>{readable(feature)}</td>
                              <td>
                                {usage.data?.allotments?.[feature] === -1
                                  ? "Unlimited"
                                  : (usage.data?.allotments?.[feature] ?? "—")}
                              </td>
                              <td>
                                {usage.data?.usage?.[feature]?.used ?? "—"}
                              </td>
                              <td>
                                {usage.data?.usage?.[feature]?.limit === -1
                                  ? "Unlimited"
                                  : (usage.data?.usage?.[feature]?.limit ??
                                    "—")}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </>
              )}
            </LoadState>
          </Panel>
        </>
      ) : (
        <p className="muted">Entitlement access requires usage.read.</p>
      )}
    </ModuleFrame>
  );
}

type StorageInventory = {
  backend: string;
  usage_bytes: number;
  manifest_usage_bytes: number;
  manifest_objects: number;
  manifest_by_category: {
    organization_id?: string;
    user_id?: string;
    category: string;
    objects: number;
    bytes: number;
  }[];
  cleanup: Record<string, number>;
};
type Reconciliation = {
  dry_run: boolean;
  objects_scanned: number;
  references_scanned: number;
  manifest_rows: number;
  counts: Record<string, number>;
  missing: string[];
  unmanifested: string[];
  registered: { key: string; source_type: string }[];
  unreadable: { key: string; error: string }[];
  orphaned: string[];
  pending_cleanup: string[];
  deleted_manifest_objects: string[];
  unreferenced_manifests: string[];
};

function ReconciliationRecords({ result }: { result: Reconciliation }) {
  const groups = [
    "missing",
    "unmanifested",
    "registered",
    "unreadable",
    "orphaned",
    "pending_cleanup",
    "deleted_manifest_objects",
    "unreferenced_manifests",
  ] as const;
  return (
    <>
      <h3>
        {result.dry_run ? "Reconciliation preview" : "Reconciliation result"}
      </h3>
      <p>
        {result.objects_scanned} objects scanned · {result.references_scanned}{" "}
        references scanned · {result.manifest_rows} existing manifests
      </p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Category</th>
              <th>Records shown</th>
              <th>Objects</th>
            </tr>
          </thead>
          <tbody>
            {groups.map((category) => {
              const records = result[category] || [];
              return (
                <tr key={category}>
                  <td>{readable(category)}</td>
                  <td>{records.length}</td>
                  <td>
                    {records.length > 0 && (
                      <details>
                        <summary>View objects</summary>
                        <table>
                          <thead>
                            <tr>
                              <th>Storage key</th>
                              <th>Source / error</th>
                            </tr>
                          </thead>
                          <tbody>
                            {records.map((record) => (
                              <tr
                                key={
                                  typeof record === "string"
                                    ? record
                                    : record.key
                                }
                              >
                                <td>
                                  {typeof record === "string"
                                    ? record
                                    : record.key}
                                </td>
                                <td>
                                  {typeof record === "string"
                                    ? "—"
                                    : "error" in record
                                      ? record.error
                                      : record.source_type}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </details>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </>
  );
}

export function PlatformStorage() {
  const { user } = useApp();
  const canRead = hasAnyPermission(user, ["storage.read"]);
  const canManage = hasAnyPermission(user, ["storage.manage"]);
  const storage = useQuery<StorageInventory>(
    canRead ? "/admin/operations/storage" : "",
  );
  const { act, busy } = useAction();
  const [reconciliation, setReconciliation] = useState<Reconciliation | null>(
    null,
  );
  const [limit, setLimit] = useState("500");
  const validLimit =
    Number.isInteger(Number(limit)) &&
    Number(limit) >= 1 &&
    Number(limit) <= 5000;
  return (
    <ModuleFrame
      title="Storage operations"
      description="Review byte attribution, cleanup state, and reconcile historical manifests."
      icon={HardDrive}
    >
      {canRead && (
        <Panel
          title="Storage inventory"
          action={
            <Button
              variant="ghost"
              onClick={() => {
                setReconciliation(null);
                storage.reload();
              }}
            >
              <RefreshCw size={16} /> Refresh
            </Button>
          }
        >
          <LoadState
            loading={storage.loading}
            error={storage.error}
            retry={storage.reload}
          >
            {storage.data && (
              <>
                <div className="status-list">
                  <div className="status-row">
                    <span>Storage backend</span>
                    <strong>{storage.data.backend}</strong>
                  </div>
                  <div className="status-row">
                    <span>Local storage bytes (platform)</span>
                    <strong>
                      {storage.data.backend === "local"
                        ? storage.data.usage_bytes.toLocaleString()
                        : "Not measured for remote storage"}
                    </strong>
                  </div>
                  <div className="status-row">
                    <span>Attributed bytes in scope</span>
                    <strong>
                      {storage.data.manifest_usage_bytes.toLocaleString()}
                    </strong>
                  </div>
                  <div className="status-row">
                    <span>Manifest objects in scope</span>
                    <strong>{storage.data.manifest_objects}</strong>
                  </div>
                </div>
                {storage.data.manifest_by_category.length ? (
                  <div className="table-wrap">
                    <table>
                      <thead>
                        <tr>
                          <th>Category</th>
                          <th>Organization</th>
                          <th>User</th>
                          <th>Objects</th>
                          <th>Bytes</th>
                        </tr>
                      </thead>
                      <tbody>
                        {storage.data.manifest_by_category.map((row, index) => (
                          <tr key={index}>
                            <td>{readable(row.category)}</td>
                            <td>{row.organization_id || "—"}</td>
                            <td>{row.user_id || "—"}</td>
                            <td>{row.objects}</td>
                            <td>{row.bytes.toLocaleString()}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <p className="muted">No attributed objects in this scope.</p>
                )}
                <h3>Platform cleanup queue</h3>
                <div className="status-list">
                  {Object.entries(storage.data.cleanup).map(
                    ([status, count]) => (
                      <div className="status-row" key={status}>
                        <Badge>{status}</Badge>
                        <strong>{count}</strong>
                      </div>
                    ),
                  )}
                </div>
              </>
            )}
          </LoadState>
        </Panel>
      )}
      <Panel
        title="Manifest reconciliation"
        subtitle="Reconciliation scans platform-wide storage. Unknown or unreadable objects remain unclaimed for operator review."
      >
        {canManage ? (
          <>
            <Field
              label="Maximum records shown per category"
              hint="1–5,000. This limits displayed results; applying reconciliation processes all eligible referenced objects."
            >
              <input
                type="number"
                min={1}
                max={5000}
                step={1}
                disabled={busy}
                value={limit}
                onChange={(event) => {
                  setLimit(event.target.value);
                  setReconciliation(null);
                }}
              />
            </Field>
            <div className="inline-actions">
              <Button
                variant="secondary"
                busy={busy}
                disabled={!validLimit}
                onClick={() => {
                  setReconciliation(null);
                  void act(
                    async () =>
                      setReconciliation(
                        (await adminApi.reconcileStorage(
                          true,
                          Number(limit),
                        )) as Reconciliation,
                      ),
                    "Storage preview ready",
                  );
                }}
              >
                Preview reconciliation
              </Button>
              <Button
                busy={busy}
                disabled={!validLimit || !reconciliation?.dry_run}
                onClick={() => {
                  setReconciliation(null);
                  void act(async () => {
                    setReconciliation(
                      (await adminApi.reconcileStorage(
                        false,
                        Number(limit),
                      )) as Reconciliation,
                    );
                    storage.reload();
                  }, "Storage manifests reconciled");
                }}
              >
                Apply referenced manifests
              </Button>
            </div>
            {reconciliation && (
              <ReconciliationRecords result={reconciliation} />
            )}
          </>
        ) : (
          <p className="muted">
            Your role can view storage but cannot reconcile manifests.
          </p>
        )}
      </Panel>
    </ModuleFrame>
  );
}

export function PlatformAssessment() {
  const { user } = useApp();
  const canManage = hasAnyPermission(user, ["assessment.manage"]);
  const coverage = useQuery<{ buckets: any[] }>("/assessments/coverage");
  const questions = useQuery<any[]>("/assessments/question-bank?limit=25");
  const roles = useQuery<any[]>("/universal/roles?limit=1000");
  const subjects = useQuery<any[]>("/universal/subjects");
  const questionTypes = useQuery<any[]>("/assessments/question-types");
  const experienceLevels = useQuery<any[]>("/assessments/experience-levels");
  const generationJobs = useQuery<any[]>(canManage ? "/assessments/generation-jobs?limit=20" : "");
  const { act, busy } = useAction();
  const [form, setForm] = useState({ role_id: "", subject_id: "", question_type_id: "", difficulty_code: "MODERATE", experience_level_code: "MID_LEVEL", prompt: "", reference_answer: "", expected_keywords: "" });
  const buckets = coverage.data?.buckets || [];
  const validated = buckets.reduce((total, bucket) => total + Number(bucket.validated_count || 0), 0);
  const gaps = buckets.reduce((total, bucket) => total + Number(bucket.gap || 0), 0);
  return <ModuleFrame title="Assessment content" description="Inspect validated question inventory, rotate questions safely, and manage the replenishment gap without exposing candidate answers." icon={BookOpen}><div className="stat-grid"><div className="stat-card"><span>Inventory buckets</span><strong>{buckets.length || "—"}</strong><small>Role × subject × difficulty</small></div><div className="stat-card"><span>Validated questions</span><strong>{validated.toLocaleString()}</strong><small>Approved for candidate rotation</small></div><div className="stat-card"><span>Replenishment gap</span><strong>{gaps.toLocaleString()}</strong><small>Target inventory not yet met</small></div></div><Panel title="Coverage by bucket" action={<Button variant="ghost" onClick={() => { coverage.reload(); questions.reload(); generationJobs.reload(); }}><RefreshCw size={16} /> Refresh</Button>}><LoadState loading={coverage.loading} error={coverage.error} retry={coverage.reload}>{buckets.length ? <div className="table-wrap"><table><thead><tr><th>Role</th><th>Subject</th><th>Difficulty</th><th>Validated</th><th>Target</th><th>Status</th></tr></thead><tbody>{buckets.slice(0, 100).map((bucket) => <tr key={`${bucket.role_id}-${bucket.subject_id}-${bucket.difficulty_code}`}><td>{bucket.role_id}</td><td>{bucket.subject_id}</td><td><Badge>{bucket.difficulty_code}</Badge></td><td>{bucket.validated_count}</td><td>{bucket.target_count}</td><td><Badge>{bucket.gap ? "REPLENISH" : "READY"}</Badge></td></tr>)}</tbody></table></div> : <Empty title="No inventory targets" text="Seed the universal catalogue before managing assessment coverage." />}</LoadState></Panel>{canManage && <Panel title="Add a validated-content candidate" subtitle="New questions remain pending validation until an assessment administrator approves them."><form className="form-grid compact-grid" onSubmit={(event) => { event.preventDefault(); void act(async () => { await send("/assessments/question-bank", { ...form, expected_keywords: form.expected_keywords.split(",").map((item) => item.trim()).filter(Boolean) }); setForm({ ...form, prompt: "", reference_answer: "", expected_keywords: "" }); questions.reload(); coverage.reload(); }, "Question saved for validation"); }}><Field label="Universal role"><select required value={form.role_id} onChange={(event) => setForm({ ...form, role_id: event.target.value })}><option value="">Select role</option>{roles.data?.map((role) => <option key={role.id} value={role.id}>{role.canonical_title}</option>)}</select></Field><Field label="Subject"><select required value={form.subject_id} onChange={(event) => setForm({ ...form, subject_id: event.target.value })}><option value="">Select subject</option>{subjects.data?.map((subject) => <option key={subject.id} value={subject.id}>{subject.name}</option>)}</select></Field><Field label="Question type"><select required value={form.question_type_id} onChange={(event) => setForm({ ...form, question_type_id: event.target.value })}><option value="">Select type</option>{questionTypes.data?.map((type) => <option key={type.id} value={type.id}>{type.name}</option>)}</select></Field><Field label="Difficulty"><select value={form.difficulty_code} onChange={(event) => setForm({ ...form, difficulty_code: event.target.value })}><option value="EASY">Easy</option><option value="MODERATE">Moderate</option><option value="ADVANCED">Advanced</option><option value="EXPERT">Expert</option></select></Field><Field label="Experience"><select value={form.experience_level_code} onChange={(event) => setForm({ ...form, experience_level_code: event.target.value })}><option value="">Select level</option>{experienceLevels.data?.map((level) => <option key={level.id} value={level.code}>{level.name}</option>)}</select></Field><Field label="Prompt"><textarea required minLength={10} rows={3} value={form.prompt} onChange={(event) => setForm({ ...form, prompt: event.target.value })} /></Field><Field label="Reference answer"><textarea rows={3} value={form.reference_answer} onChange={(event) => setForm({ ...form, reference_answer: event.target.value })} /></Field><Field label="Expected keywords" hint="Comma-separated"><input value={form.expected_keywords} onChange={(event) => setForm({ ...form, expected_keywords: event.target.value })} /></Field><Button type="submit" busy={busy}>Save pending question</Button></form></Panel>}{canManage && <Panel title="Replenishment jobs" subtitle="Queue an auditable generation request; no question is treated as validated until review completes."><div className="inline-actions"><Button variant="secondary" busy={busy} disabled={!form.role_id || !form.subject_id || !form.experience_level_code} onClick={() => void act(async () => { await send("/assessments/generation-jobs", { role_id: form.role_id, subject_id: form.subject_id, difficulty_code: form.difficulty_code, experience_level_code: form.experience_level_code, target_count: 1000 }); generationJobs.reload(); }, "Replenishment job queued")}>Queue 1,000-question target</Button></div>{generationJobs.data?.length ? <div className="stack-list">{generationJobs.data.map((job) => <div className="list-row" key={job.id}><span><strong>{job.id}</strong><small>{job.difficulty_code} · {job.experience_level_code} · {job.provider}</small></span><Badge>{job.status}</Badge></div>)}</div> : <Empty title="No replenishment jobs" text="Queue a role and subject bucket when content needs review." />}</Panel>}<Panel title="Recently added questions" subtitle="Question prompts are visible to authorized assessment users; reference answers remain restricted to the hiring-side review boundary."><LoadState loading={questions.loading} error={questions.error} retry={questions.reload}>{questions.data?.length ? <div className="stack-list">{questions.data.map((question) => <div className="list-row" key={question.id}><span><strong>{question.prompt}</strong><small>{question.role?.title || question.role_id} · {question.subject?.name || question.subject_id} · {question.difficulty_code}</small></span><div className="inline-actions"><Badge>{question.status}</Badge>{canManage && ["PENDING_VALIDATION", "REJECTED"].includes(question.status) && <Button variant="ghost" busy={busy} onClick={() => void act(async () => { await send(`/assessments/question-bank/${question.id}/validate`, { status: "APPROVED", notes: "Approved by assessment administrator" }); questions.reload(); coverage.reload(); }, "Question approved")}>Approve</Button>}</div></div>)}</div> : <Empty title="No questions yet" text="Questions must be generated or entered, validated, and approved before they can be assigned." />}</LoadState></Panel></ModuleFrame>;
}
