import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Activity,
  ArrowDownToLine,
  ArrowRight,
  Bell,
  Building2,
  CalendarClock,
  Check,
  CheckCircle2,
  ChevronRight,
  Clock3,
  FileText,
  Globe2,
  Info,
  Pause,
  Play,
  Plus,
  RefreshCw,
  Save,
  Send,
  Settings2,
  ShieldCheck,
  Target,
  Trash2,
  UserRound,
  Workflow,
  X,
  Zap,
} from "lucide-react";
import { api, date, send } from "../api";
import type { Row } from "../api";
import {
  Badge,
  Button,
  Empty,
  Field,
  LoadState,
  Modal,
  PageHeader,
  Panel,
  Toggle,
  useAction,
  useApp,
  useQuery,
} from "../ui";

function ScheduleEditor({
  row,
  onClose,
  onSaved,
}: {
  row: Row | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  const roles = useQuery<Row[]>("/roles");
  const { act, busy } = useAction();
  const [form, setForm] = useState({
    role_id: row?.role_id || "",
    enabled: row?.enabled ?? true,
    hour: row?.hour ?? 8,
    minute: row?.minute ?? 0,
    timezone: row?.timezone || "Asia/Kolkata",
  });
  return (
    <Modal title="Give your search a routine" onClose={onClose}>
      <form
        className="stack"
        onSubmit={(e) => {
          e.preventDefault();
          act(async () => {
            await send("/scheduler", form);
            onSaved();
            onClose();
          }, "Daily schedule saved");
        }}
      >
        <Field label="Job role">
          <select
            required
            value={form.role_id}
            onChange={(e) => setForm({ ...form, role_id: e.target.value })}
          >
            <option value="">Choose a role</option>
            {roles.data?.map((r) => (
              <option key={r.id} value={r.id}>
                {r.name}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Daily run time">
          <input
            type="time"
            required
            value={`${String(form.hour).padStart(2, "0")}:${String(form.minute).padStart(2, "0")}`}
            onChange={(e) => {
              const [hour, minute] = e.target.value.split(":").map(Number);
              setForm({ ...form, hour, minute });
            }}
          />
        </Field>
        <Field
          label="Timezone"
          hint="Use an IANA timezone, such as Asia/Kolkata or America/New_York."
        >
          <input
            required
            value={form.timezone}
            onChange={(e) => setForm({ ...form, timezone: e.target.value })}
          />
        </Field>
        <div className="setting-row">
          <span>Schedule enabled</span>
          <Toggle
            checked={form.enabled}
            onChange={(enabled) => setForm({ ...form, enabled })}
            label="Schedule enabled"
          />
        </div>
        <div className="info-strip compact">
          <Clock3 size={18} />
          <span>
            The schedule uses this role’s selected sources, match threshold, and
            daily limits. Missed runs are consolidated into one catch-up run.
          </span>
        </div>
        <div className="form-actions">
          <Button type="button" variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button busy={busy} type="submit">
            <CalendarClock size={16} /> Save schedule
          </Button>
        </div>
      </form>
    </Modal>
  );
}

export function Scheduler() {
  const query = useQuery<Row[]>("/scheduler");
  const roles = useQuery<Row[]>("/roles");
  const [edit, setEdit] = useState<Row | null | undefined>();
  const { act, busy } = useAction();
  return (
    <>
      <PageHeader
        eyebrow="SMALL ROUTINES. BIG POSSIBILITIES."
        title="Let your search find its rhythm."
        description="Create an independent daily schedule for each of your job roles."
      >
        <Button onClick={() => setEdit(null)}>
          <Plus size={17} /> Add schedule
        </Button>
      </PageHeader>
      <div className="info-strip">
        <CalendarClock size={19} />
        <span>
          Schedules run in their selected timezone, even when your browser is
          closed. Check System health to confirm your scheduler and worker are
          running.
        </span>
        <Link to="/system-health">
          System health <ArrowRight size={14} />
        </Link>
      </div>
      <LoadState {...query} retry={query.reload}>
        <div className="schedule-grid">
          {query.data?.map((row) => (
            <Panel key={row.id} className="schedule-card">
              <div className="split">
                <div className="large-icon c0">
                  <CalendarClock size={23} />
                </div>
                <Badge>{row.enabled ? "Active" : "Paused"}</Badge>
              </div>
              <h2>
                {roles.data?.find((r) => r.id === row.role_id)?.name ||
                  "Job role"}
              </h2>
              <div className="schedule-time">
                {String(row.hour).padStart(2, "0")}
                <span>:</span>
                {String(row.minute).padStart(2, "0")}
                <small>every day</small>
              </div>
              <p className="muted">{row.timezone}</p>
              <div className="capability-list">
                <div>
                  <span>Next run</span>
                  <strong>
                    {row.enabled ? date(row.next_run, true) : "Paused"}
                  </strong>
                </div>
                <div>
                  <span>Last run</span>
                  <strong>{date(row.last_run, true)}</strong>
                </div>
              </div>
              <div className="role-card-actions">
                <Button variant="secondary" onClick={() => setEdit(row)}>
                  <Settings2 size={15} /> Configure
                </Button>
                <Button
                  variant="ghost"
                  busy={busy}
                  onClick={() =>
                    act(
                      async () => {
                        await send("/scheduler", {
                          role_id: row.role_id,
                          enabled: !row.enabled,
                          hour: row.hour,
                          minute: row.minute,
                          timezone: row.timezone,
                        });
                        query.reload();
                      },
                      row.enabled ? "Schedule paused" : "Schedule resumed",
                    )
                  }
                >
                  {row.enabled ? <Pause size={15} /> : <Play size={15} />}
                  {row.enabled ? "Pause" : "Resume"}
                </Button>
                <Button
                  variant="ghost"
                  busy={busy}
                  onClick={() =>
                    act(async () => {
                      await send(`/roles/${row.role_id}/run`);
                    }, "Search queued")
                  }
                >
                  <Zap size={15} /> Run
                </Button>
              </div>
            </Panel>
          ))}
        </div>
        {!query.data?.length && (
          <Empty
            title="Consistency can be your quiet advantage."
            text="Schedule a daily search and return to a workspace full of possibilities."
          >
            <Button variant="secondary" onClick={() => setEdit(null)}>
              Create a schedule <Plus size={15} />
            </Button>
          </Empty>
        )}
      </LoadState>
      {edit !== undefined && (
        <ScheduleEditor
          row={edit}
          onClose={() => setEdit(undefined)}
          onSaved={query.reload}
        />
      )}
    </>
  );
}

export function Automation() {
  const query = useQuery<Row[]>("/automation");
  const roles = useQuery<Row[]>("/roles");
  const [selected, setSelected] = useState<Row | null>(null);
  const { act, busy } = useAction();
  const [autoRefresh, setAutoRefresh] = useState(true);
  useEffect(() => {
    if (!autoRefresh) return;
    const timer = setInterval(query.reload, 10000);
    return () => clearInterval(timer);
  }, [autoRefresh]);
  const stages = [
    { label: "Your profile", icon: UserRound, link: "/profile" },
    { label: "Resume", icon: FileText, link: "/resumes" },
    { label: "Job role", icon: Target, link: "/roles" },
    { label: "Sources", icon: Globe2, link: "/sources" },
    { label: "Discovery", icon: Zap, link: "/jobs" },
    { label: "Matching", icon: Workflow, link: "/jobs" },
    { label: "Review & apply", icon: CheckCircle2, link: "/applications" },
    { label: "Outreach", icon: Send, link: "/emails" },
  ];
  return (
    <>
      <PageHeader
        eyebrow="A CLEAR VIEW OF THE PROCESS"
        title="Your search, working in the background."
        description="Follow each run from discovery to review, with a record of every step."
      >
        <Button variant="secondary" onClick={query.reload}>
          <RefreshCw size={16} /> Refresh
        </Button>
        <Link className="button primary" to="/scheduler">
          <CalendarClock size={16} /> Manage schedules
        </Link>
      </PageHeader>
      <Panel
        title="From experience to opportunity"
        subtitle="Each step has a place. You decide when it moves forward."
      >
        <div className="pipeline">
          {stages.map(({ label, icon: Icon, link }, index) => (
            <div key={label}>
              <Link to={link}>
                <span>
                  <Icon size={21} />
                </span>
                <strong>{label}</strong>
                <small>0{index + 1}</small>
              </Link>
              {index < stages.length - 1 && <ChevronRight size={16} />}
            </div>
          ))}
        </div>
      </Panel>
      <div className="run-summary">
        <div>
          <span className="status-dot on" />
          <strong>
            {query.data?.filter((r) =>
              ["RUNNING", "QUEUED", "RETRY"].includes(r.status),
            ).length || 0}
          </strong>{" "}
          active runs
        </div>
        <div>
          <CheckCircle2 size={16} />
          <strong>
            {query.data?.filter((r) => r.status === "COMPLETED").length || 0}
          </strong>{" "}
          completed
        </div>
        <div>
          <Info size={16} />
          <strong>
            {query.data?.filter((r) =>
              ["FAILED", "ACTION_REQUIRED"].includes(r.status),
            ).length || 0}
          </strong>{" "}
          need attention
        </div>
        <label className="checkbox-line">
          <input
            type="checkbox"
            checked={autoRefresh}
            onChange={(e) => setAutoRefresh(e.target.checked)}
          />{" "}
          Live updates
        </label>
      </div>
      <Panel
        title="Run history"
        subtitle="Open a run to see its source activity, results, and errors."
      >
        <LoadState {...query} retry={query.reload}>
          {query.data?.length ? (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Role / run ID</th>
                    <th>Started</th>
                    <th>Found</th>
                    <th>Matched</th>
                    <th>Errors</th>
                    <th>Status</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {query.data.map((run) => (
                    <tr key={run.id}>
                      <td>
                        <button
                          className="table-link"
                          onClick={() => setSelected(run)}
                        >
                          {roles.data?.find((r) => r.id === run.role_id)
                            ?.name || "Role"}
                        </button>
                        <small>{run.id.slice(0, 8)}</small>
                      </td>
                      <td>{date(run.started_at || run.created_at, true)}</td>
                      <td>{run.counters.found || 0}</td>
                      <td>{run.counters.matched || 0}</td>
                      <td>{run.counters.errors || 0}</td>
                      <td>
                        <Badge>{run.status}</Badge>
                      </td>
                      <td>
                        <div className="row-actions">
                          <Button
                            variant="ghost"
                            onClick={() => setSelected(run)}
                          >
                            Logs
                          </Button>
                          {["FAILED", "ACTION_REQUIRED", "CANCELLED"].includes(
                            run.status,
                          ) && (
                            <button
                              className="icon-button"
                              disabled={busy}
                              aria-label="Retry run"
                              onClick={() =>
                                act(async () => {
                                  await send(
                                    "/automation/" + run.id + "/retry",
                                  );
                                  query.reload();
                                }, "Retry queued")
                              }
                            >
                              <RefreshCw size={16} />
                            </button>
                          )}
                          {["RUNNING", "QUEUED", "RETRY"].includes(
                            run.status,
                          ) && (
                            <button
                              className="icon-button"
                              disabled={busy}
                              aria-label="Cancel run"
                              onClick={() =>
                                act(async () => {
                                  await send(
                                    "/automation/" + run.id + "/cancel",
                                  );
                                  query.reload();
                                }, "Run cancellation requested")
                              }
                            >
                              <X size={16} />
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Empty
              title="Ready when you are."
              text="Run a job role or create a schedule. Every execution will appear here with its full history."
            />
          )}
        </LoadState>
      </Panel>
      {selected && (
        <Modal
          title={"Run " + selected.id.slice(0, 8)}
          onClose={() => setSelected(null)}
          wide
        >
          <Badge>{selected.status}</Badge>
          <dl className="data-list">
            <dt>Started</dt>
            <dd>{date(selected.started_at, true)}</dd>
            <dt>Finished</dt>
            <dd>{date(selected.ended_at, true)}</dd>
            <dt>Applications submitted</dt>
            <dd>{selected.counters.applications || 0}</dd>
            <dt>Emails sent</dt>
            <dd>{selected.counters.emails || 0}</dd>
            <dt>Outreach drafts prepared</dt>
            <dd>{selected.counters.email_drafts || 0}</dd>
          </dl>
          <div className="run-logs">
            {selected.logs?.length ? (
              selected.logs.map((log: any, index: number) => (
                <div key={index}>
                  <time>{date(log.time, true)}</time>
                  <strong>{log.source || "Worker"}</strong>
                  <p>{log.message}</p>
                </div>
              ))
            ) : (
              <p className="muted">
                Waiting for the worker to start. Check system health if the run
                stays queued.
              </p>
            )}
          </div>
        </Modal>
      )}
    </>
  );
}

export function Companies() {
  const query = useQuery<Row[]>("/companies");
  return (
    <>
      <PageHeader
        title="Get to know your next workplace."
        description="See the companies behind your opportunities, conversations, and applications."
      />
      <LoadState {...query} retry={query.reload}>
        <div className="company-grid">
          {query.data?.map((company, index) => (
            <Panel key={company.id}>
              <div className={`large-icon c${index % 4}`}>
                <Building2 size={23} />
              </div>
              <h2>{company.name}</h2>
              <p className="muted">
                {company.location || "Location not listed"}
              </p>
              <div className="company-metrics">
                <div>
                  <strong>{company.jobs}</strong>
                  <span>Jobs</span>
                </div>
                <div>
                  <strong>{company.applications}</strong>
                  <span>Applications</span>
                </div>
                <div>
                  <strong>{company.interviews}</strong>
                  <span>Interviews</span>
                </div>
              </div>
              <Link
                to={"/jobs?q=" + encodeURIComponent(company.name)}
                className="text-link"
              >
                Explore opportunities <ArrowRight size={15} />
              </Link>
            </Panel>
          ))}
        </div>
        {!query.data?.length && (
          <Empty
            title="Your company shortlist starts with a job."
            text="Companies are added as you discover or import opportunities."
          />
        )}
      </LoadState>
    </>
  );
}

export function Notifications() {
  const query = useQuery<Row[]>("/notifications");
  const { act, busy } = useAction();
  return (
    <>
      <PageHeader
        title="A little clarity on what’s next."
        description="Your discoveries, reviews, and automation updates, all together."
      >
        <Button
          variant="secondary"
          busy={busy}
          onClick={() =>
            act(async () => {
              await send("/notifications/read-all");
              query.reload();
            }, "All notifications marked as read")
          }
        >
          <Check size={16} /> Mark all read
        </Button>
      </PageHeader>
      <Panel>
        <LoadState {...query} retry={query.reload}>
          {query.data?.length ? (
            <div className="notification-list">
              {query.data.map((row) => (
                <Link
                  to={row.href}
                  key={row.id}
                  className={row.read ? "" : "unread"}
                >
                  <div className={"notification-icon " + row.category}>
                    <Bell size={19} />
                  </div>
                  <div>
                    <h3>{row.title}</h3>
                    <p>{row.body}</p>
                    <small>{date(row.created_at, true)}</small>
                  </div>
                  <ChevronRight size={17} />
                </Link>
              ))}
            </div>
          ) : (
            <Empty
              title="A quiet moment is a good thing."
              text="We’ll keep you updated when there’s something worth your attention."
            />
          )}
        </LoadState>
      </Panel>
    </>
  );
}

export function Health() {
  const query = useQuery("/system-health");
  return (
    <>
      <PageHeader
        title="A clear pulse on your workspace."
        description="Live service checks and the background activity behind your search."
      >
        <Button variant="secondary" onClick={query.reload}>
          <RefreshCw size={16} /> Check again
        </Button>
      </PageHeader>
      <LoadState {...query} retry={query.reload}>
        <div className="health-grid">
          {["api", "database", "redis", "worker", "scheduler", "email"].map(
            (key) => (
              <Panel key={key}>
                <div className="split">
                  <div className="large-icon c0">
                    <Activity size={23} />
                  </div>
                  <Badge>{query.data?.[key] || "UNKNOWN"}</Badge>
                </div>
                <h2 className="capitalize">{key}</h2>
                <p className="muted">
                  {key === "database"
                    ? query.data?.database_engine + " database connection"
                    : key === "worker" || key === "scheduler"
                      ? "Last heartbeat: " +
                        date(query.data?.heartbeats?.[key], true)
                      : key === "redis"
                        ? "Queue broker connectivity"
                        : key === "email"
                          ? "Administrator-provided SMTP settings"
                          : "API responds to requests"}
                </p>
              </Panel>
            ),
          )}
        </div>
        <Panel title="Your task queue">
          <div className="queue-grid">
            {Object.entries(query.data?.tasks || {}).map(([status, count]) => (
              <div key={status}>
                <strong>{String(count)}</strong>
                <Badge>{status}</Badge>
              </div>
            ))}
          </div>
          {!Object.keys(query.data?.tasks || {}).length && (
            <div className="quiet-empty">No tasks have been queued yet.</div>
          )}
        </Panel>
        {query.data?.database_engine === "sqlite" && (
          <div className="warning-note">
            This instance uses the local SQLite development fallback. Use the
            MySQL deployment configuration before production.
          </div>
        )}
      </LoadState>
    </>
  );
}

export function Settings({
  dark,
  setDark,
}: {
  dark: boolean;
  setDark: (v: boolean) => void;
}) {
  const matching = useQuery("/matching");
  const preferences = useQuery("/settings");
  const mfaStatus = useQuery<{ enabled: boolean }>("/auth/mfa");
  const emailVerification = useQuery<{ verified: boolean }>("/auth/email-verification");
  const privacy = useQuery<{ privacy: { analytics_opt_out: boolean; retention_days: number } }>("/privacy");
  const privacyPurposes = useQuery<{ items: Array<{ purpose: string; label: string; description: string; version: string }> }>("/privacy/purposes");
  const consents = useQuery<{ items: Array<{ id: string; purpose: string; version: string; action: string; source: string; created_at: string }> }>("/privacy/consents");
  const currentConsents = useQuery<{ items: Array<{ purpose: string; version: string; action: string }> }>("/privacy/consents/current");
  const [dailySummary, setDailySummary] = useState(true);
  const [highMatchNotifications, setHighMatchNotifications] = useState(true);
  const [emailNotifications, setEmailNotifications] = useState(false);
  const [quietHoursStart, setQuietHoursStart] = useState("");
  const [quietHoursEnd, setQuietHoursEnd] = useState("");
    const sessions = useQuery<Row[]>("/auth/sessions");
    const loginHistory = useQuery<Row[]>("/auth/login-history");
  const { act, busy } = useAction();
  const { refreshUser } = useApp();
  const [weights, setWeights] = useState<Record<string, number>>({});
  const [deleting, setDeleting] = useState(false);
  const [deactivating, setDeactivating] = useState(false);
  const [password, setPassword] = useState("");
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [analyticsOptOut, setAnalyticsOptOut] = useState(false);
  const [retentionDays, setRetentionDays] = useState(365);
  const [mfaSecret, setMfaSecret] = useState("");
  const [mfaBackupCodes, setMfaBackupCodes] = useState<string[]>([]);
  const [mfaCode, setMfaCode] = useState("");
  useEffect(() => {
    if (matching.data) setWeights(matching.data.weights);
  }, [matching.data]);
  useEffect(() => {
    if (preferences.data)
      setDailySummary(preferences.data.preferences?.daily_summary ?? true);
    if (preferences.data) {
      setHighMatchNotifications(preferences.data.preferences?.high_match_notifications ?? true);
      setEmailNotifications(preferences.data.preferences?.email_notifications ?? false);
      setQuietHoursStart(preferences.data.preferences?.quiet_hours_start ?? "");
      setQuietHoursEnd(preferences.data.preferences?.quiet_hours_end ?? "");
    }
    if (privacy.data?.privacy) {
      setAnalyticsOptOut(privacy.data.privacy.analytics_opt_out);
      setRetentionDays(privacy.data.privacy.retention_days);
    }
  }, [preferences.data, privacy.data]);
  const savePreferences = (next: Partial<{ theme: "light" | "dark"; daily_summary: boolean; high_match_notifications: boolean; email_notifications: boolean; quiet_hours_start: string | null; quiet_hours_end: string | null }>) =>
    act(async () => {
      await send(
        "/settings",
        { theme: dark ? "dark" : "light", daily_summary: dailySummary, high_match_notifications: highMatchNotifications, email_notifications: emailNotifications, quiet_hours_start: quietHoursStart || null, quiet_hours_end: quietHoursEnd || null, ...next },
        "PUT",
      );
      preferences.reload();
    }, "Notification preferences saved");
  const total = Object.values(weights).reduce((a, b) => a + b, 0);
  const exportData = () =>
    act(async () => {
      const data = await api("/account/export");
      const url = URL.createObjectURL(
        new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
      );
      const link = document.createElement("a");
      link.href = url;
      link.download = "jobagent-export.json";
      link.click();
      URL.revokeObjectURL(url);
    }, "Account export downloaded");
  return (
    <>
      <PageHeader
        eyebrow="A WORKSPACE THAT FITS YOU"
        title="Make the details work for you."
        description="Tune your matches, manage your account, and choose how your workspace feels."
      />
      <div className="settings-links">
        {[
          ["/profile", "Profile", UserRound],
          ["/resumes", "Resumes", FileText],
          ["/roles", "Roles & filters", Target],
          ["/sources", "Job sources", Globe2],
          ["/connections", "Credentials", ShieldCheck],
          ["/email-templates", "Email templates", MailIcon],
          ["/answer-bank", "Answer bank", FileText],
          ["/scheduler", "Scheduler", CalendarClock],
        ].map(([path, label, Icon]) => {
          const Component = Icon as typeof UserRound;
          return (
            <Link to={path as string} key={path as string}>
              <Component size={18} />
              <span>{label as string}</span>
              <ChevronRight size={14} />
            </Link>
          );
        })}
      </div>
      <div className="detail-grid">
        <Panel
          title="What makes a good match?"
          subtitle="Choose the signals that matter. Weights must add up to 100%."
        >
          <LoadState {...matching} retry={matching.reload}>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                act(async () => {
                  await send("/matching", { weights }, "PUT");
                }, "Matching preferences saved. Recalculate roles to update existing matches.");
              }}
            >
              <div className="weight-sliders">
                {Object.entries(weights).map(([key, value]) => (
                  <Field key={key} label={key.replace("_", " ")}>
                    <div>
                      <input
                        aria-label={key + " weight"}
                        type="range"
                        min={0}
                        max={100}
                        value={value}
                        onChange={(e) =>
                          setWeights({
                            ...weights,
                            [key]: Number(e.target.value),
                          })
                        }
                      />
                      <input
                        aria-label={key + " weight percent"}
                        type="number"
                        min={0}
                        max={100}
                        value={value}
                        onChange={(e) =>
                          setWeights({
                            ...weights,
                            [key]: Number(e.target.value),
                          })
                        }
                      />
                      <span>%</span>
                    </div>
                  </Field>
                ))}
              </div>
              <div
                className={
                  "weight-total " + (total === 100 ? "valid" : "invalid")
                }
              >
                <span>Total weight</span>
                <strong>
                  {total}% {total === 100 && <CheckCircle2 size={16} />}
                </strong>
              </div>
              <p className="field-note">
                Unknown job details are excluded from the estimate and disclosed
                in the explanation. Scores help prioritize your review; they
                don’t predict a hiring outcome.
              </p>
              <div className="form-actions">
                <Button type="submit" busy={busy} disabled={total !== 100}>
                  <Save size={16} /> Save matching preferences
                </Button>
              </div>
            </form>
          </LoadState>
        </Panel>
        <div>
          <Panel title="Your workspace">
            <div className="setting-row">
              <div>
                <strong>Dark appearance</strong>
                <p>A different mood for your workspace.</p>
              </div>
              <Toggle
                checked={dark}
                onChange={(value) => {
                  setDark(value);
                    savePreferences({ theme: value ? "dark" : "light" });
                }}
                label="Dark appearance"
              />
            </div>
            <div className="setting-row">
              <div>
                <strong>Daily summary</strong>
                <p>A daily notification with your previous day’s activity.</p>
              </div>
              <Toggle
                checked={dailySummary}
                label="Daily summary"
                onChange={(value) => {
                  setDailySummary(value);
                  savePreferences({ daily_summary: value });
                }}
              />
            </div>
            <div className="setting-row">
              <div><strong>Match alerts</strong><p>Get notified when a role strongly matches your profile.</p></div>
              <Toggle checked={highMatchNotifications} label="Match alerts" onChange={(value) => { setHighMatchNotifications(value); savePreferences({ high_match_notifications: value }); }} />
            </div>
            <div className="setting-row">
              <div><strong>Email notifications</strong><p>Send eligible notifications to your account email when email delivery is configured.</p></div>
              <Toggle checked={emailNotifications} label="Email notifications" onChange={(value) => { setEmailNotifications(value); savePreferences({ email_notifications: value }); }} />
            </div>
            <div className="setting-row">
              <div><strong>Quiet hours</strong><p>Pause email delivery during this UTC window. In-app notifications remain available.</p></div>
              <div className="inline-actions"><input aria-label="Quiet hours start" type="time" value={quietHoursStart} onChange={(event) => setQuietHoursStart(event.target.value)} /><span>to</span><input aria-label="Quiet hours end" type="time" value={quietHoursEnd} onChange={(event) => setQuietHoursEnd(event.target.value)} /><Button variant="secondary" onClick={() => savePreferences({ quiet_hours_start: quietHoursStart || null, quiet_hours_end: quietHoursEnd || null })}>Save</Button></div>
            </div>
            <Link className="text-link" to="/notifications">
              Open notification center <ArrowRight size={14} />
            </Link>
          </Panel>
          <Panel title="Privacy & data">
            <div className="privacy-setting">
              <ShieldCheck size={22} />
              <p>
                Export your workspace records at any time. Connection secrets
                and active session tokens are excluded.
              </p>
            </div>
            <Button variant="secondary" busy={busy} onClick={exportData}>
              <ArrowDownToLine size={16} /> Export my data
            </Button>
            <div className="setting-row">
              <div><strong>Product analytics</strong><p>Allow anonymous product usage events to improve the workspace.</p></div>
              <Toggle checked={!analyticsOptOut} label="Product analytics" onChange={(value) => { setAnalyticsOptOut(!value); act(async () => { await send("/privacy", { analytics_opt_out: !value, retention_days: retentionDays }, "PUT"); await send(value ? "/privacy/consents" : "/privacy/consents/revoke", { purpose: "product_analytics", version: "2026-01", source: "settings" }, "POST"); privacy.reload(); consents.reload(); currentConsents.reload(); }, "Privacy preference saved"); }} />
            </div>
            <div className="setting-row">
              <div><strong>Active consent choices</strong><p>Current purpose and version decisions used by the workspace.</p></div>
              <span className="muted">{currentConsents.data?.items.filter((consent) => consent.action === "GRANTED").length ?? 0} active</span>
            </div>
            {currentConsents.data?.items.map((consent) => { const purpose = privacyPurposes.data?.items.find((item) => item.purpose === consent.purpose); return <div className="setting-row" key={consent.purpose}><div><strong>{purpose?.label ?? consent.purpose}</strong><p>{purpose?.description ?? "Recorded privacy purpose"} · {consent.action} · version {consent.version}</p></div></div>; })}
            <div className="setting-row">
              <div><strong>Consent history</strong><p>Review the purpose and version of your recorded privacy choices.</p></div>
              <span className="muted">{consents.data?.items.length ?? 0} events</span>
            </div>
            {consents.data?.items.slice(0, 4).map((consent) => { const purpose = privacyPurposes.data?.items.find((item) => item.purpose === consent.purpose); return <div className="setting-row" key={consent.id}><div><strong>{purpose?.label ?? consent.purpose}</strong><p>{consent.action} · version {consent.version} · {consent.source}</p></div><span className="muted">{date(consent.created_at)}</span></div>; })}
            <div className="setting-row"><div><strong>Retention intent</strong><p>Record how long you want account data retained for future lifecycle and deletion workflows.</p></div><div className="inline-actions"><input aria-label="Retention days" type="number" min={30} max={3650} value={retentionDays} onChange={(event) => setRetentionDays(Number(event.target.value))} /><Button variant="secondary" onClick={() => act(async () => { await send("/privacy", { analytics_opt_out: analyticsOptOut, retention_days: retentionDays }, "PUT"); privacy.reload(); }, "Retention preference saved")}>Save</Button></div></div>
            <div className="danger-zone">
              <strong>Delete your account</strong>
              <p>
                Permanently remove your profile, resumes, applications, and
                connections.
              </p>
              <Button
                variant="ghost"
                className="danger-text"
                onClick={() => setDeleting(true)}
              >
                <Trash2 size={15} /> Delete account
              </Button>
              <Button variant="ghost" onClick={() => setDeactivating(true)}>Deactivate account</Button>
            </div>
          </Panel>
          <Panel title="Two-step sign-in" subtitle="Protect your account with an authenticator app.">
            {mfaStatus.data?.enabled ? <div className="setting-row"><div><strong>MFA is enabled</strong><p>Authenticator verification is required when you sign in.</p></div><div className="inline-actions"><input aria-label="Disable MFA code" inputMode="numeric" pattern="[0-9]{6}" placeholder="6-digit code" value={mfaCode} onChange={(event) => setMfaCode(event.target.value)} /><Button variant="secondary" onClick={() => act(async () => { await send("/auth/mfa", { code: mfaCode }, "DELETE"); setMfaCode(""); mfaStatus.reload(); }, "MFA disabled")}>Disable</Button></div></div> : <>
              {!mfaSecret ? <Button variant="secondary" onClick={() => act(async () => { const result = await send("/auth/mfa/setup"); setMfaSecret(result.secret); setMfaBackupCodes(result.backup_codes || []); }, "MFA setup started")}>Set up authenticator</Button> : <div className="form-grid compact-grid"><p className="muted">Add this secret to your authenticator app: <strong>{mfaSecret}</strong></p>{mfaBackupCodes.length > 0 && <p className="muted">Save these one-time recovery codes securely: <strong>{mfaBackupCodes.join(", ")}</strong></p>}<Field label="Authenticator code"><input inputMode="numeric" pattern="[0-9]{6}" value={mfaCode} onChange={(event) => setMfaCode(event.target.value)} /></Field><Button onClick={() => act(async () => { await send("/auth/mfa/enable", { code: mfaCode }); setMfaSecret(""); setMfaBackupCodes([]); setMfaCode(""); mfaStatus.reload(); }, "MFA enabled")}>Confirm MFA</Button></div>}
            </>}
          </Panel>
          <Panel title="Email verification" subtitle="Verify the address used for account recovery and important account notices.">
            {emailVerification.data?.verified ? <div className="setting-row"><div><strong>Email verified</strong><p>Your account email has been confirmed.</p></div></div> : <div className="setting-row"><div><strong>Email not verified</strong><p>Request a confirmation link if email delivery is configured.</p></div><Button variant="secondary" onClick={() => act(async () => { await send("/auth/email-verification/request", {}, "POST"); emailVerification.reload(); }, "Verification link requested")}>Send verification link</Button></div>}
          </Panel>
          <Panel title="Change password" subtitle="Changing your password revokes other active sessions.">
            <div className="form-grid compact-grid"><Field label="Current password"><input type="password" autoComplete="current-password" value={currentPassword} onChange={(event) => setCurrentPassword(event.target.value)} /></Field><Field label="New password"><input type="password" autoComplete="new-password" minLength={10} value={newPassword} onChange={(event) => setNewPassword(event.target.value)} /></Field><Button disabled={!currentPassword || newPassword.length < 10} busy={busy} onClick={() => act(async () => { await send("/auth/password", { current_password: currentPassword, new_password: newPassword }); setCurrentPassword(""); setNewPassword(""); }, "Password changed")}>Change password</Button></div>
          </Panel>
          <Panel title="Active sessions">
            {sessions.data?.map((session) => (
              <div className="session-row" key={session.id}>
                <div>
                  <strong>Browser session</strong>
                  <small>Expires {date(session.expires_at, true)}</small>
                </div>
                <button
                  className="text-button"
                  onClick={() =>
                    act(async () => {
                      await send(
                        "/auth/sessions/" + session.id,
                        undefined,
                        "DELETE",
                      );
                      sessions.reload();
                      refreshUser();
                    }, "Session revoked")
                  }
                >
                  Revoke
                </button>
              </div>
            ))}
          </Panel>
          <Panel title="Recent sign-ins" subtitle="Review the last successful sign-ins to your account.">
            {loginHistory.data?.map((entry) => (
              <div className="session-row" key={entry.id}>
                <div>
                  <strong>{entry.ip || "Unknown location"}</strong>
                  <small>{date(entry.created_at, true)} · {String(entry.user_agent || "Browser").slice(0, 80)}</small>
                </div>
              </div>
            ))}
            {!loginHistory.data?.length && <Empty title="No sign-in history" text="Successful sign-ins will appear here." />}
          </Panel>
        </div>
      </div>
      {deleting && (
        <Modal
          title="Permanently delete your account"
          onClose={() => setDeleting(false)}
        >
          <form
            className="stack"
            onSubmit={(e) => {
              e.preventDefault();
              act(async () => {
                await send("/account", { password, confirmation }, "DELETE");
                refreshUser();
              }, "Account and stored resumes deleted");
            }}
          >
            <p className="warning-note">
              This removes your account and all associated data. Download an
              export first if you need a copy.
            </p>
            <Field label="Your password">
              <input
                required
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </Field>
            <Field label="Type DELETE MY ACCOUNT">
              <input
                required
                pattern="DELETE MY ACCOUNT"
                value={confirmation}
                onChange={(e) => setConfirmation(e.target.value)}
              />
            </Field>
            <Button type="submit" variant="danger" busy={busy}>
              Delete account permanently
            </Button>
          </form>
        </Modal>
      )}
      {deactivating && <Modal title="Deactivate your account" onClose={() => setDeactivating(false)}><form className="stack" onSubmit={(event) => { event.preventDefault(); act(async () => { await send("/auth/deactivate", { password, confirmation: "DEACTIVATE ACCOUNT" }, "POST"); setDeactivating(false); refreshUser(); }, "Account deactivated"); }}><p className="warning-note">Your account will be disabled and all sessions will be signed out. An administrator can reactivate it later.</p><Field label="Your password"><input required type="password" value={password} onChange={(event) => setPassword(event.target.value)} /></Field><Button type="submit" variant="danger" busy={busy}>Deactivate account</Button></form></Modal>}
    </>
  );
}
const MailIcon = Send;

export function Admin() {
  const { user } = useApp();
  const query = useQuery("/admin");
  const metrics = useQuery<Row>("/admin/dashboard");
  const workflows = useQuery<Row[]>("/admin/workflows");
  const agencies = useQuery<Row[]>("/admin/agencies");
  const marketplace = useQuery<{ items: Row[]; total: number }>("/admin/marketplace/jobs");
  const productEvents = useQuery<{ events: Row[] }>("/admin/analytics/events");
  const delivery = useQuery<{ statuses: Record<string, number>; oldest_pending_at: string | null; failed: number }>("/admin/analytics/notification-delivery");
  const funnel = useQuery<{ counts: Record<string, number>; conversion: Record<string, number> }>("/admin/analytics/funnel");
  const sources = useQuery<{ sources: Array<{ source: string; applications: number }> }>("/admin/analytics/sources");
  const retention = useQuery<{ active_users: number; returning_users: number; returning_rate: number; events: number }>("/admin/analytics/retention");
  const { act, busy } = useAction();
  const [tab, setTab] = useState("audit");
  if (!user.is_admin)
    return (
      <Empty
        title="Administrator access required"
        text="Your personal workspace is available from the sidebar."
      />
    );
  const rows = tab === "workflows" ? workflows.data || [] : tab === "agencies" ? agencies.data || [] : tab === "marketplace" ? marketplace.data?.items || [] : query.data?.[tab] || [];
  return (
    <>
      <PageHeader
        title="Your system, in view."
        description="Review accounts, worker tasks, and audit activity across the instance."
      >
        <Link className="button secondary" to="/system-health">
          <Activity size={16} /> System health
        </Link>
        <Button variant="secondary" onClick={query.reload}>
          <RefreshCw size={16} /> Refresh
        </Button>
      </PageHeader>
      <div className="tabs">
        {["audit", "users", "tasks", "runs", "workflows", "agencies", "marketplace"].map((v) => (
          <button
            key={v}
            className={tab === v ? "active capitalize" : "capitalize"}
            onClick={() => setTab(v)}
          >
            {v}
          </button>
        ))}
      </div>
      <div className="stats-grid">
        <Panel title="Platform"><strong className="stat-value">{metrics.data?.users ?? "—"}</strong><p className="muted">Users · Agencies: {metrics.data?.agencies ?? "—"}</p></Panel>
        <Panel title="Moderation"><strong className="stat-value">{metrics.data?.verification_requests ?? "—"}</strong><p className="muted">Verification requests · Jobs pending: {metrics.data?.jobs_pending_moderation ?? "—"}</p></Panel>
        <Panel title="Pipeline"><strong className="stat-value">{metrics.data?.applications ?? "—"}</strong><p className="muted">Applications · Interviews: {metrics.data?.interviews ?? "—"} · Hired: {metrics.data?.hired ?? "—"}</p></Panel>
        <Panel title="Offers"><strong className="stat-value">{metrics.data?.offers?.SENT ?? 0}</strong><p className="muted">Awaiting candidate response · Accepted: {metrics.data?.offers?.ACCEPTED ?? 0} · Declined: {metrics.data?.offers?.DECLINED ?? 0}</p></Panel>
        <Panel title="Operations"><strong className="stat-value">{metrics.data?.failed_workflows ?? "—"}</strong><p className="muted">Failed workflows · Notification failures: {metrics.data?.notification_failures ?? "—"}</p></Panel>
      </div>
      <Panel title="Product activity" subtitle="Allowlisted events from users who have not opted out of analytics.">
        {productEvents.data?.events?.length ? <div className="table-wrap"><table><thead><tr><th>Event</th><th>Count</th></tr></thead><tbody>{productEvents.data.events.slice(0, 8).map((event) => <tr key={event.event}><td>{event.event}</td><td>{event.count}</td></tr>)}</tbody></table></div> : <Empty title="No product events yet" text="Privacy-safe event activity will appear here." />}
      </Panel>
      <Panel title="Notification delivery" subtitle="Aggregate queue health without exposing message bodies or recipient addresses.">
        <div className="stats-grid compact-grid"><div><strong className="stat-value">{delivery.data?.statuses?.PENDING ?? 0}</strong><p className="muted">Pending</p></div><div><strong className="stat-value">{delivery.data?.failed ?? 0}</strong><p className="muted">Failed or dead</p></div><div><strong className="stat-value">{delivery.data?.statuses?.DELIVERED ?? 0}</strong><p className="muted">Delivered</p></div></div>
        {delivery.data?.oldest_pending_at && <p className="field-note">Oldest pending delivery: {date(delivery.data.oldest_pending_at, true)}</p>}
      </Panel>
      <Panel title="Recruitment funnel" subtitle="Current application outcomes for the last 90 days, aggregated across the platform.">
        <div className="stats-grid compact-grid"><div><strong className="stat-value">{funnel.data?.counts?.SUBMITTED ?? 0}</strong><p className="muted">Submitted</p></div><div><strong className="stat-value">{funnel.data?.counts?.INTERVIEW_APPROVED ?? 0}</strong><p className="muted">Interviews</p></div><div><strong className="stat-value">{funnel.data?.counts?.HIRED ?? 0}</strong><p className="muted">Hired</p></div></div>
        <p className="field-note">Hired from submitted: {funnel.data?.conversion?.hired_from_submitted ?? 0}% · Shortlisted: {funnel.data?.conversion?.shortlisted_from_submitted ?? 0}%</p>
      </Panel>
      <Panel title="Application sources" subtitle="Distinct applications attributed to configured job-source adapters.">
        {sources.data?.sources?.length ? <div className="table-wrap"><table><thead><tr><th>Source</th><th>Applications</th></tr></thead><tbody>{sources.data.sources.slice(0, 8).map((item) => <tr key={item.source}><td>{item.source}</td><td>{item.applications}</td></tr>)}</tbody></table></div> : <Empty title="No source attribution yet" text="Applications will be attributed when imported jobs have source mappings." />}
      </Panel>
      <Panel title="Product retention" subtitle="Aggregate activity over the last 30 days from privacy-safe product events.">
        <div className="stats-grid compact-grid"><div><strong className="stat-value">{retention.data?.active_users ?? 0}</strong><p className="muted">Active users</p></div><div><strong className="stat-value">{retention.data?.returning_users ?? 0}</strong><p className="muted">Returning users</p></div><div><strong className="stat-value">{retention.data?.returning_rate ?? 0}%</strong><p className="muted">Returning rate</p></div></div>
      </Panel>
      <Panel>
        <LoadState
          loading={tab === "agencies" ? agencies.loading : tab === "marketplace" ? marketplace.loading : tab === "workflows" ? workflows.loading : query.loading}
          error={tab === "agencies" ? agencies.error : tab === "marketplace" ? marketplace.error : tab === "workflows" ? workflows.error : query.error}
          retry={tab === "agencies" ? agencies.reload : tab === "marketplace" ? marketplace.reload : tab === "workflows" ? workflows.reload : query.reload}
        >
          {rows.length ? (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Record</th>
                    <th>Detail</th>
                    <th>Status / action</th>
                    <th>Created</th>
                    <th>Controls</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row: Row) => (
                    <tr key={row.id}>
                      <td>
                        {row.name ||
                          row.kind ||
                          row.action ||
                          row.id.slice(0, 8)}
                      </td>
                      <td>
                        {row.email ||
                          row.error ||
                          row.target_id ||
                          row.role_id ||
                          "—"}
                      </td>
                      <td>
                        <Badge>
                          {row.status || row.lifecycle_status || row.approval_status ||
                            (row.is_admin
                              ? "Administrator"
                              : row.active
                                ? "Active"
                                : row.action)}
                        </Badge>
                      </td>
                      <td>{date(row.created_at, true)}</td>
                      <td>
                        {tab === "agencies" && <div className="inline-actions">
                          {!(["APPROVED", "VERIFIED"].includes(row.status)) && <Button busy={busy} onClick={() => act(async () => { await send(`/admin/agencies/${row.id}/decision`, { decision: "VERIFIED", note: "Agency approved through admin review." }); agencies.reload(); }, "Agency approved")}>Approve</Button>}
                          {row.status !== "SUSPENDED" && <Button variant="secondary" busy={busy} onClick={() => act(async () => { await send(`/admin/agencies/${row.id}/decision`, { decision: "SUSPENDED", note: "Agency suspended through admin review." }); agencies.reload(); }, "Agency suspended")}>Suspend</Button>}
                        </div>}
                        {tab === "marketplace" && row.lifecycle_status === "PENDING_REVIEW" && <div className="inline-actions">
                          <Button busy={busy} onClick={() => act(async () => { await send(`/admin/marketplace/jobs/${row.id}/decision`, { decision: "PUBLISHED", note: "Job approved through admin moderation." }); marketplace.reload(); }, "Job published")}>Publish</Button>
                          <Button variant="secondary" busy={busy} onClick={() => act(async () => { await send(`/admin/marketplace/jobs/${row.id}/decision`, { decision: "REJECTED", note: "Job rejected through admin moderation." }); marketplace.reload(); }, "Job rejected")}>Reject</Button>
                        </div>}
                        {tab === "users" && row.active === false && <Button busy={busy} onClick={() => act(async () => { await send(`/admin/users/${row.id}/role`, { account_type: row.account_type || "candidate", active: true, note: "Account reactivated by platform administrator." }); query.reload(); }, "Account reactivated")}>Reactivate</Button>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Empty
              title="No records yet"
              text="New activity will appear here as your instance is used."
            />
          )}
        </LoadState>
      </Panel>
    </>
  );
}
