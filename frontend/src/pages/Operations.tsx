import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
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
  GripVertical,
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
import { adminApi, api, date, hasAnyPermission, send, workflowDefinitionPayload } from "../api";
import { canOpenWorkspacePath } from "../access";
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

import {
  DndContext,
  closestCenter,
  KeyboardSensor,
  PointerSensor,
  useSensor,
  useSensors,
  type DragEndEvent,
} from "@dnd-kit/core";
import {
  arrayMove,
  SortableContext,
  sortableKeyboardCoordinates,
  verticalListSortingStrategy,
  useSortable,
} from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { BrowserNotificationControl } from "../components/BrowserNotificationControl";

// ============================================
// Workflow Builder Components
// ============================================

interface WorkflowStep {
  id: string;
  conditions: WorkflowCondition[];
  actions: WorkflowAction[];
}

interface WorkflowCondition {
  type: string;
  value?: any;
}

interface WorkflowAction {
  type: string;
  [key: string]: any;
}

interface SortableItemProps {
  step: WorkflowStep;
  index: number;
  onRemove: (index: number) => void;
  onUpdate: (index: number, updates: Partial<WorkflowStep>) => void;
}

function SortableStep({ step, index, onRemove, onUpdate }: SortableItemProps) {
  const {
    attributes,
    listeners,
    setNodeRef,
    transform,
    transition,
    isDragging,
  } = useSortable({ id: step.id });

  const style = {
    transform: CSS.Transform.toString(transform),
    transition,
    opacity: isDragging ? 0.5 : 1,
  };

  const addCondition = () => {
    onUpdate(index, {
      conditions: [...step.conditions, { type: "application_status", value: "SHORTLISTED" }],
    });
  };

  const removeCondition = (condIndex: number) => {
    onUpdate(index, {
      conditions: step.conditions.filter((_, i) => i !== condIndex),
    });
  };

  const addAction = () => {
    onUpdate(index, {
      actions: [...step.actions, { type: "notify_user", title: "New Action", body: "Workflow action executed", category: "workflow" }],
    });
  };

  const removeAction = (actionIndex: number) => {
    onUpdate(index, {
      actions: step.actions.filter((_, i) => i !== actionIndex),
    });
  };

  const updateCondition = (condIndex: number, updates: Partial<WorkflowCondition>) => {
    onUpdate(index, {
      conditions: step.conditions.map((c, i) => (i === condIndex ? { ...c, ...updates } : c)),
    });
  };

  const updateAction = (actionIndex: number, updates: Partial<WorkflowAction>) => {
    onUpdate(index, {
      actions: step.actions.map((a, i) => (i === actionIndex ? { ...a, ...updates } : a)),
    });
  };

  return (
    <div ref={setNodeRef} style={style} className="workflow-step" {...attributes}>
      <div className="step-header">
        <button className="drag-handle" {...listeners} aria-label="Drag to reorder">
          <GripVertical size={18} />
        </button>
        <span className="step-number">Step {index + 1}</span>
        <button className="icon-button danger" onClick={() => onRemove(index)} aria-label="Remove step">
          <Trash2 size={16} />
        </button>
      </div>

      <div className="step-section">
        <h4>Conditions (all must pass)</h4>
        {step.conditions.length === 0 && <p className="muted small">No conditions - step always runs</p>}
        {step.conditions.map((condition, cIndex) => (
          <div key={cIndex} className="condition-row">
            <select
              value={condition.type}
              onChange={(e) => updateCondition(cIndex, { type: e.target.value })}
            >
              <option value="agency_approved">Agency Approved</option>
              <option value="job_published">Job Published</option>
              <option value="application_status">Application Status</option>
              <option value="interview_status">Interview Status</option>
              <option value="match_score_at_least">Match Score At Least</option>
              <option value="preference_enabled">Preference Enabled</option>
            </select>
            {condition.type === "application_status" && (
              <select
                value={condition.value || "SHORTLISTED"}
                onChange={(e) => updateCondition(cIndex, { value: e.target.value })}
              >
                <option value="SHORTLISTED">SHORTLISTED</option>
                <option value="SUBMITTED">SUBMITTED</option>
                <option value="INFO_REQUESTED">INFO_REQUESTED</option>
                <option value="ON_HOLD">ON_HOLD</option>
                <option value="INTERVIEW_APPROVED">INTERVIEW_APPROVED</option>
                <option value="OFFER">OFFER</option>
                <option value="OFFER_ACCEPTED">OFFER_ACCEPTED</option>
                <option value="OFFER_DECLINED">OFFER_DECLINED</option>
                <option value="HIRED">HIRED</option>
                <option value="REJECTED">REJECTED</option>
                <option value="WITHDRAWN">WITHDRAWN</option>
              </select>
            )}
            {condition.type === "interview_status" && (
              <select
                value={condition.value || "COMPLETED"}
                onChange={(e) => updateCondition(cIndex, { value: e.target.value })}
              >
                <option value="AUTHORIZED">AUTHORIZED</option>
                <option value="SCHEDULED">SCHEDULED</option>
                <option value="IN_PROGRESS">IN_PROGRESS</option>
                <option value="COMPLETED">COMPLETED</option>
                <option value="AWAITING_REVIEW">AWAITING_REVIEW</option>
                <option value="EXPIRED">EXPIRED</option>
                <option value="FAILED">FAILED</option>
                <option value="CANCELLED">CANCELLED</option>
              </select>
            )}
            {condition.type === "match_score_at_least" && (
              <input
                type="number"
                min="0"
                max="100"
                value={condition.value || 70}
                onChange={(e) => updateCondition(cIndex, { value: parseInt(e.target.value) })}
              />
            )}
            {condition.type === "preference_enabled" && (
              <input
                type="text"
                placeholder="Preference key"
                value={condition.value || ""}
                onChange={(e) => updateCondition(cIndex, { value: e.target.value })}
              />
            )}
            <button className="icon-button danger" onClick={() => removeCondition(cIndex)}>
              <X size={14} />
            </button>
          </div>
        ))}
        <button className="button secondary small" onClick={addCondition}>
          <Plus size={14} /> Add Condition
        </button>
      </div>

      <div className="step-section">
        <h4>Actions (executed in order)</h4>
        {step.actions.length === 0 && <p className="muted small">No actions defined</p>}
        {step.actions.map((action, aIndex) => (
          <div key={aIndex} className="action-row">
            <select
              value={action.type}
              onChange={(e) => updateAction(aIndex, { type: e.target.value, ...(e.target.value === "notify_user" ? { title: "New Notification", body: "Workflow action", category: "workflow" } : e.target.value === "mark_application_status" ? { status: "SHORTLISTED" } : {}) })}
            >
              <option value="notify_user">Notify User</option>
              <option value="mark_application_status">Mark Application Status</option>
              <option value="create_interview_session">Create Interview Session</option>
              <option value="audit">Audit Log</option>
            </select>
            {action.type === "notify_user" && (
              <>
                <input
                  placeholder="Title"
                  value={action.title || ""}
                  onChange={(e) => updateAction(aIndex, { title: e.target.value })}
                />
                <input
                  placeholder="Message"
                  value={action.body || ""}
                  onChange={(e) => updateAction(aIndex, { body: e.target.value })}
                />
                <select
                  value={action.category || "workflow"}
                  onChange={(e) => updateAction(aIndex, { category: e.target.value })}
                >
                  <option value="info">Info</option>
                  <option value="action">Action Required</option>
                  <option value="workflow">Workflow</option>
                  <option value="application">Application</option>
                  <option value="interview">Interview</option>
                  <option value="error">Error</option>
                </select>
              </>
            )}
            {action.type === "mark_application_status" && (
              <select
                value={action.status || "SHORTLISTED"}
                onChange={(e) => updateAction(aIndex, { status: e.target.value })}
              >
                <option value="SHORTLISTED">SHORTLISTED</option>
                <option value="REJECTED">REJECTED</option>
                <option value="INFO_REQUESTED">INFO_REQUESTED</option>
                <option value="ON_HOLD">ON_HOLD</option>
                <option value="INTERVIEW_APPROVED">INTERVIEW_APPROVED</option>
              </select>
            )}
            <button className="icon-button danger" onClick={() => removeAction(aIndex)}>
              <X size={14} />
            </button>
          </div>
        ))}
        <button className="button secondary small" onClick={addAction}>
          <Plus size={14} /> Add Action
        </button>
      </div>
    </div>
  );
}

function WorkflowBuilder({
  workflow,
  onSave,
  onClose,
}: {
  workflow: { name: string; trigger: string; steps: WorkflowStep[]; policy: any };
  onSave: (workflow: { name: string; trigger: string; steps: WorkflowStep[]; policy: any }) => Promise<boolean>;
  onClose: () => void;
}) {
  const [name, setName] = useState(workflow.name);
  const [trigger, setTrigger] = useState(workflow.trigger);
  const [steps, setSteps] = useState(workflow.steps);
  const policy = workflow.policy;
  const [busy, setBusy] = useState(false);

  const sensors = useSensors(
    useSensor(PointerSensor),
    useSensor(KeyboardSensor, {
      coordinateGetter: sortableKeyboardCoordinates,
    })
  );

  const handleDragEnd = (event: DragEndEvent) => {
    const { active, over } = event;
    if (active.id !== over?.id) {
      setSteps((items) => {
        const oldIndex = items.findIndex((item) => item.id === active.id);
        const newIndex = items.findIndex((item) => item.id === over?.id);
        return arrayMove(items, oldIndex, newIndex);
      });
    }
  };

  const addStep = () => {
    setSteps([...steps, { id: crypto.randomUUID(), conditions: [], actions: [] }]);
  };

  const removeStep = (index: number) => {
    setSteps(steps.filter((_, i) => i !== index));
  };

  const updateStep = (index: number, updates: Partial<WorkflowStep>) => {
    setSteps(steps.map((s, i) => (i === index ? { ...s, ...updates } : s)));
  };

  const handleSave = async () => {
    const workflowData = {
      name,
      trigger,
      steps,
      policy,
    };
    setBusy(true);
    try {
      if (await onSave(workflowData)) onClose();
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal title="Workflow Builder" onClose={onClose} wide>
      <div className="workflow-builder">
        <div className="builder-header">
          <div className="field-row">
            <Field label="Workflow Name">
              <input
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Enter workflow name"
              />
            </Field>
            <Field label="Trigger">
              <select value={trigger} onChange={(e) => setTrigger(e.target.value)}>
                <option value="agency_verified">Agency Verified</option>
                <option value="job_published">Job Published</option>
                <option value="application_created">Application Created</option>
                <option value="application_submitted">Application Submitted</option>
                <option value="interview_completed">Interview Completed</option>
                <option value="interview_reviewed">Interview Reviewed</option>
                <option value="notification_delivery_failed">Notification Delivery Failed</option>
              </select>
            </Field>
          </div>
        </div>

        <DndContext
          sensors={sensors}
          collisionDetection={closestCenter}
          onDragEnd={handleDragEnd}
        >
          <SortableContext items={steps.map((s) => s.id)} strategy={verticalListSortingStrategy}>
            <div className="steps-list">
              {steps.map((step, index) => (
                <SortableStep
                  key={step.id}
                  step={step}
                  index={index}
                  onRemove={removeStep}
                  onUpdate={updateStep}
                />
              ))}
            </div>
          </SortableContext>
        </DndContext>

        <div className="builder-footer">
          <button className="button secondary" onClick={addStep}>
            <Plus size={16} /> Add Step
          </button>
          <div className="spacer" />
          <Button variant="secondary" onClick={onClose}>Cancel</Button>
          <Button busy={busy} onClick={handleSave}>Save Workflow</Button>
        </div>
      </div>
    </Modal>
  );
}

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
    }, next.daily_summary !== undefined ? "Summary preference saved" : "Notification preferences saved");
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
            <BrowserNotificationControl />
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
            {emailVerification.data?.verified ? <div className="setting-row"><div><strong>Email verified</strong><p>Your account email has been confirmed.</p></div></div> : <div className="setting-row"><div><strong>Email not verified</strong><p>Request a confirmation link if email delivery is configured.</p></div><Button variant="secondary" onClick={() => act(async () => { await send("/auth/email-verification/request", {}, "POST"); emailVerification.reload(); }, "Check your email for the verification link")}>Send verification link</Button></div>}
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
  const navigate = useNavigate();
  const location = useLocation();
  const { user } = useApp();
  const { act, busy } = useAction();
  const routeTab = location.pathname.split("/")[2];
  const [tab, setTab] = useState(routeTab || "users");
  useEffect(() => {
    if (["users", "organizations", "agencies", "audit-logs", "workflows", "leads"].includes(routeTab)) {
      setTab(routeTab);
    }
  }, [routeTab]);
  const usersQuery = useQuery(tab === "users" ? "/admin/users" : "");
  const organizationsQuery = useQuery(tab === "organizations" ? "/admin/organizations" : "");
  const agenciesQuery = useQuery(tab === "agencies" ? "/admin/agencies" : "");
  const auditLogsQuery = useQuery(tab === "audit-logs" ? "/admin/audit-logs" : "");
  const workflowsQuery = useQuery(tab === "workflows" ? "/admin/workflows" : "");
  const leadsQuery = useQuery(tab === "leads" ? "/admin/leads?page_size=50" : "");
  const leadsSummaryQuery = useQuery(tab === "leads" ? "/admin/leads/summary" : "");

  const queries: Record<string, any> = {
    users: usersQuery,
    organizations: organizationsQuery,
    agencies: agenciesQuery,
    "audit-logs": auditLogsQuery,
    workflows: workflowsQuery,
    leads: leadsQuery,
  };

  const activeQuery = queries[tab];
  const rows = activeQuery.data?.items || activeQuery.data || [];

  const [editingWorkflow, setEditingWorkflow] = useState<{ id: string; name: string; trigger: string; steps: any[]; policy: any } | null>(null);

  const handleEditWorkflow = (wf: any) => {
    setEditingWorkflow({ ...wf, steps: wf.definition?.steps || [] });
  };

  const handleCloseWorkflowBuilder = () => {
    setEditingWorkflow(null);
  };

  const handleSaveWorkflow = (workflowData: any) => act(async () => {
    const payload = workflowDefinitionPayload(workflowData);
    if (editingWorkflow?.id) {
      await adminApi.updateWorkflow(editingWorkflow.id, payload);
    } else {
      await adminApi.createWorkflow(payload);
    }
    workflowsQuery.reload();
    setEditingWorkflow(null);
  }, editingWorkflow?.id ? "Workflow updated" : "Workflow created");

  return (
    <>
      <PageHeader
        title="Platform Administration"
        description="Manage users, organizations, agencies, CRM leads, workflows, and view audit logs."
      >
        {tab === "workflows" && hasAnyPermission(user, ["workflows.manage"]) && (
          <Button onClick={() => setEditingWorkflow({ id: "", name: "", trigger: "application_created", steps: [], policy: {} })}>
            <Plus size={16} /> Create Workflow
          </Button>
        )}
        <Button variant="secondary" onClick={activeQuery.reload}>
          <RefreshCw size={16} /> Refresh
        </Button>
      </PageHeader>
      <div className="tabs">
        {["users", "organizations", "agencies", "leads", "audit-logs", "workflows"].filter(v => canOpenWorkspacePath(user, `/admin/${v}`)).map((v) => (
          <button
            key={v}
            className={tab === v ? "active capitalize" : "capitalize"}
            onClick={() => {
              setTab(v);
              navigate(`/admin/${v}`);
            }}
          >
            {v}
          </button>
        ))}
      </div>
      <Panel>
        <LoadState
          loading={activeQuery.loading}
          error={activeQuery.error}
          retry={activeQuery.reload}
        >
          {rows.length ? (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    {tab === "users" && <><th>Name</th><th>Email</th><th>Role</th><th>Organization</th><th>Status</th><th>Created</th><th>Actions</th></>}
                    {tab === "organizations" && <><th>Name</th><th>Industry</th><th>Location</th><th>Status</th><th>Created</th><th>Actions</th></>}
                    {tab === "agencies" && <><th>Name</th><th>Owner</th><th>Status</th><th>Created</th><th>Actions</th></>}
                    {tab === "audit-logs" && <><th>Action</th><th>Actor</th><th>Target</th><th>Details</th><th>Created</th></>}
                    {tab === "workflows" && <><th>Name</th><th>Trigger</th><th>Version</th><th>Status</th><th>Steps</th><th>Created</th><th>Actions</th></>}
                    {tab === "leads" && <><th>Lead</th><th>Type</th><th>Interest</th><th>Source</th><th>Status</th><th>Follow-up</th><th>Actions</th></>}
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row: Row) => (
                    <tr key={row.id}>
                      {tab === "users" && (
                        <>
                          <td>{row.name}</td>
                          <td>{row.email}</td>
                          <td>{row.primary_role || "—"}</td>
                          <td>{row.organization_id ? row.organization_id.slice(0, 8) : "—"}</td>
                          <td><Badge>{row.active ? "Active" : "Inactive"}</Badge></td>
                          <td>{date(row.created_at, true)}</td>
                          <td>
                            <div className="inline-actions">
                              <Button variant="ghost" onClick={() => navigate(`/admin/users/${row.id}`)}>View</Button>
                              {!row.active && hasAnyPermission(user, ["users.update"]) && <Button variant="secondary" busy={busy} onClick={() => act(async () => { await adminApi.updateUser(row.id, { active: true }); usersQuery.reload(); }, "User reactivated")}>Activate</Button>}
                            </div>
                          </td>
                        </>
                      )}
                      {tab === "organizations" && (
                        <>
                          <td>{row.name}</td>
                          <td>{row.industry || "—"}</td>
                          <td>{row.location || "—"}</td>
                          <td><Badge>{row.status}</Badge></td>
                          <td>{date(row.created_at, true)}</td>
                          <td>
                            <div className="inline-actions">
                              <Button variant="ghost" onClick={() => navigate(`/admin/organizations/${row.id}`)}>View</Button>
                            </div>
                          </td>
                        </>
                      )}
                      {tab === "agencies" && (
                        <>
                          <td>{row.name}</td>
                          <td>{row.owner_user_id ? row.owner_user_id.slice(0, 8) : "—"}</td>
                          <td><Badge>{row.status}</Badge></td>
                          <td>{date(row.created_at, true)}</td>
                          <td>
                            <div className="inline-actions">
                              <Button variant="ghost" onClick={() => navigate(`/admin/agencies/${row.id}`)}>View</Button>
                              {hasAnyPermission(user, ["agencies.verify"]) && !(["APPROVED", "VERIFIED"].includes(row.status)) && <Button busy={busy} onClick={() => act(async () => { await adminApi.verifyAgency(row.id, { status: "VERIFIED", verification_info: row.verification_info || {} }); agenciesQuery.reload(); }, "Agency approved")}>Approve</Button>}
                              {hasAnyPermission(user, ["agencies.verify"]) && row.status !== "SUSPENDED" && <Button variant="secondary" busy={busy} onClick={() => act(async () => { await adminApi.verifyAgency(row.id, { status: "SUSPENDED", verification_info: row.verification_info || {} }); agenciesQuery.reload(); }, "Agency suspended")}>Suspend</Button>}
                            </div>
                          </td>
                        </>
                      )}
                      {tab === "audit-logs" && (
                        <>
                          <td>{row.action}</td>
                          <td>{row.actor?.name || row.user_id?.slice(0, 8) || "—"}</td>
                          <td>{row.target_id?.slice(0, 8) || "—"}</td>
                          <td>{JSON.stringify(row.detail).slice(0, 100)}</td>
                          <td>{date(row.created_at, true)}</td>
                        </>
                      )}
                      {tab === "workflows" && (
                        <>
                          <td>{row.name}</td>
                          <td>{row.trigger}</td>
                          <td>{row.version}</td>
                          <td><Badge>{row.status}</Badge></td>
                          <td>{row.definition?.steps?.length || 0}</td>
                          <td>{date(row.created_at, true)}</td>
                          <td>
                            <div className="inline-actions">
                              {hasAnyPermission(user, ["workflows.manage"]) && <Button variant="ghost" onClick={() => handleEditWorkflow(row)}>Edit</Button>}
                              {hasAnyPermission(user, ["workflows.manage"]) && <Button variant="secondary" busy={busy} onClick={() => act(async () => { await adminApi.decideWorkflow(row.id, row.status === "ACTIVE" ? "PAUSE" : "ACTIVATE"); workflowsQuery.reload(); }, row.status === "ACTIVE" ? "Workflow paused" : "Workflow activated")}>
                                {row.status === "ACTIVE" ? "Pause" : "Activate"}
                              </Button>}
                            </div>
                          </td>
                        </>
                      )}
                      {tab === "leads" && (
                        <>
                          <td><strong>{row.name || "Unnamed"}</strong><br /><span className="muted">{row.email}{row.company_name ? ` · ${row.company_name}` : ""}</span></td>
                          <td><Badge>{row.lead_type}</Badge></td>
                          <td>{row.interested_in || "—"}</td>
                          <td>{row.source || "—"}</td>
                          <td><select aria-label={`Status for ${row.email}`} value={row.status} onChange={(event) => void act(async () => { await adminApi.updateLead(row.id, { status: event.target.value, note: `CRM status set to ${event.target.value}` }); leadsQuery.reload(); leadsSummaryQuery.reload(); }, "Lead status updated")}><option value="NEW">New</option><option value="CONTACTED">Contacted</option><option value="QUALIFIED">Qualified</option><option value="PROPOSAL">Proposal</option><option value="NURTURE">Nurture</option><option value="LOST">Lost</option></select></td>
                          <td>{row.next_follow_up_at ? date(row.next_follow_up_at, true) : "—"}</td>
                          <td><Button variant="ghost" busy={busy} onClick={() => void act(async () => { await adminApi.addLeadActivity(row.id, { activity_type: "NOTE", note: "Reviewed from CRM lead board" }); leadsQuery.reload(); }, "Lead activity recorded")}>Log note</Button></td>
                        </>
                      )}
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
      {tab === "leads" && <Panel title="Lead pipeline summary" subtitle="Consent-scoped website enquiries are stored here without resumes or application data."><div className="stat-grid">{Object.entries(leadsSummaryQuery.data?.by_status || {}).map(([status, count]) => <div className="stat-card" key={status}><span className="muted">{status.replaceAll("_", " ")}</span><strong>{String(count)}</strong></div>)}{leadsSummaryQuery.data && <div className="stat-card"><span className="muted">Unassigned</span><strong>{leadsSummaryQuery.data.unassigned}</strong></div>}</div></Panel>}
      {editingWorkflow && (
        <WorkflowBuilder
          workflow={editingWorkflow}
          onSave={handleSaveWorkflow}
          onClose={handleCloseWorkflowBuilder}
        />
      )}
    </>
  );
 }
