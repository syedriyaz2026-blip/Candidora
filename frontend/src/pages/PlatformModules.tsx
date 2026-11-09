import { useState, type ReactNode } from "react";
import { Activity, ArrowLeft, Gauge, HardDrive, RefreshCw, Scale, ShieldCheck, Workflow } from "lucide-react";
import { NavLink } from "react-router-dom";
import { adminApi, hasAnyPermission } from "../api";
import { Badge, Button, Empty, LoadState, PageHeader, Panel, useAction, useApp, useQuery } from "../ui";

function ModuleFrame({ title, description, icon: Icon, children }: { title: string; description: string; icon: typeof Activity; children: ReactNode }) {
  return <div className="page-stack"><PageHeader eyebrow="PLATFORM ADMINISTRATION" title={title} description={description}><NavLink className="button ghost" to="/admin/platform"><ArrowLeft size={16} /> Control center</NavLink></PageHeader><div className="panel-heading"><Icon size={20} /><span className="muted">Backend authorization is enforced for every operation.</span></div>{children}</div>;
}

export function PlatformSecurity() {
  const events = useQuery<{ items: any[] }>("/admin/security/events?page_size=50");
  return <ModuleFrame title="Security operations" description="Review structured security events and investigation status." icon={ShieldCheck}><Panel title="Recent security events" action={<Button variant="ghost" onClick={events.reload}><RefreshCw size={16} /> Refresh</Button>}><LoadState loading={events.loading} error={events.error} retry={events.reload}>{events.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Event</th><th>Severity</th><th>Status</th><th>Created</th></tr></thead><tbody>{events.data.items.map((event) => <tr key={event.id}><td>{event.event_type}</td><td><Badge>{event.severity}</Badge></td><td><Badge>{event.effective_status || event.resolution_status}</Badge></td><td>{event.created_at ? new Date(event.created_at).toLocaleString() : "—"}</td></tr>)}</tbody></table></div> : <Empty title="No security events" text="There are no events in the current scope." />}</LoadState></Panel></ModuleFrame>;
}

export function PlatformOperations() {
  const health = useQuery<any>("/admin/operations/health");
  const jobs = useQuery<{ items: any[] }>("/admin/operations/jobs?page_size=20");
  return <ModuleFrame title="Platform operations" description="Monitor service health, queue state, and operational jobs." icon={Activity}><div className="two-column"><Panel title="Service health" action={<Button variant="ghost" onClick={health.reload}><RefreshCw size={16} /> Refresh</Button>}><LoadState loading={health.loading} error={health.error} retry={health.reload}><div className="status-list">{Object.entries(health.data || {}).filter(([key]) => ["api", "database", "storage", "redis", "worker", "scheduler", "email", "payment_provider", "migrations", "backups"].includes(key)).map(([key, value]) => <div className="status-row" key={key}><span>{key.replaceAll("_", " ")}</span><Badge>{String(value)}</Badge></div>)}</div></LoadState></Panel><Panel title="Recent jobs" action={<Button variant="ghost" onClick={jobs.reload}><RefreshCw size={16} /> Refresh</Button>}><LoadState loading={jobs.loading} error={jobs.error} retry={jobs.reload}>{jobs.data?.items?.length ? <div className="status-list">{jobs.data.items.map((job) => <div className="status-row" key={job.id}><span>{job.kind || job.task_type || job.id}</span><Badge>{job.status}</Badge></div>)}</div> : <Empty title="No jobs" text="No operational jobs are visible in this scope." />}</LoadState></Panel></div></ModuleFrame>;
}

export function PlatformPrivacy() {
  const report = useQuery<any>("/admin/privacy/retention-report");
  const { act, busy } = useAction();
  const [preview, setPreview] = useState<any>(null);
  return <ModuleFrame title="Privacy and retention" description="Review eligible records and execute only governed retention operations." icon={Scale}><Panel title="Retention report" action={<Button variant="ghost" onClick={report.reload}><RefreshCw size={16} /> Refresh</Button>}><LoadState loading={report.loading} error={report.error} retry={report.reload}><pre className="code-block">{JSON.stringify(report.data, null, 2)}</pre></LoadState></Panel><Panel title="Controlled sweep" subtitle="Preview is safe; execution requires the retention.manage permission."><div className="inline-actions"><Button variant="secondary" busy={busy} onClick={() => void act(async () => setPreview(await adminApi.runRetentionSweep(true)), "Retention preview ready")}>Preview eligible records</Button><Button busy={busy} onClick={() => void act(async () => { await adminApi.runRetentionSweep(false); report.reload(); setPreview(null); }, "Retention sweep completed")}>Execute sweep</Button></div>{preview && <pre className="code-block">{JSON.stringify(preview, null, 2)}</pre>}</Panel></ModuleFrame>;
}

export function PlatformWorkflows() {
  const workflows = useQuery<any[]>("/admin/workflows");
  return <ModuleFrame title="Workflow governance" description="Inspect platform workflow versions and approval state." icon={Workflow}><Panel title="Platform workflows" action={<Button variant="ghost" onClick={workflows.reload}><RefreshCw size={16} /> Refresh</Button>}><LoadState loading={workflows.loading} error={workflows.error} retry={workflows.reload}>{workflows.data?.length ? <div className="table-wrap"><table><thead><tr><th>Name</th><th>Version</th><th>Status</th><th>Approval</th><th>Test mode</th></tr></thead><tbody>{workflows.data.map((workflow) => <tr key={workflow.id}><td>{workflow.name}</td><td>{workflow.version}</td><td><Badge>{workflow.status}</Badge></td><td><Badge>{workflow.approval_status}</Badge></td><td>{workflow.test_mode ? "Yes" : "No"}</td></tr>)}</tbody></table></div> : <Empty title="No workflows" text="No platform workflows are configured." />}</LoadState></Panel></ModuleFrame>;
}

export function PlatformUsage() {
  const { user } = useApp();
  const usage = useQuery<any>(user.id ? `/admin/usage/entitlements/user/${user.id}` : "");
  return <ModuleFrame title="Usage and entitlements" description="Inspect the current administrator subscriber entitlement state." icon={Gauge}><Panel title="Current user entitlement"><LoadState loading={usage.loading} error={usage.error} retry={usage.reload}><pre className="code-block">{JSON.stringify(usage.data, null, 2)}</pre></LoadState></Panel></ModuleFrame>;
}

export function PlatformStorage() {
  const storage = useQuery<any>("/admin/operations/storage");
  const { act, busy } = useAction();
  const { user } = useApp();
  const [reconciliation, setReconciliation] = useState<any>(null);
  const canManage = hasAnyPermission(user, ["storage.manage"]);
  return <ModuleFrame title="Storage operations" description="Review byte attribution, cleanup state, and safely reconcile historical manifests." icon={HardDrive}><Panel title="Storage inventory" action={<Button variant="ghost" onClick={storage.reload}><RefreshCw size={16} /> Refresh</Button>}><LoadState loading={storage.loading} error={storage.error} retry={storage.reload}><pre className="code-block">{JSON.stringify(storage.data, null, 2)}</pre></LoadState></Panel><Panel title="Manifest reconciliation" subtitle="Unknown or unreadable objects remain unclaimed for operator review.">{canManage ? <div className="inline-actions"><Button variant="secondary" busy={busy} onClick={() => void act(async () => setReconciliation(await adminApi.reconcileStorage(true)), "Storage preview ready")}>Preview reconciliation</Button><Button busy={busy} onClick={() => void act(async () => { setReconciliation(await adminApi.reconcileStorage(false)); storage.reload(); }, "Storage manifests reconciled")}>Apply referenced manifests</Button></div> : <p className="muted">Your role can view storage but cannot reconcile manifests.</p>}{reconciliation && <pre className="code-block">{JSON.stringify(reconciliation, null, 2)}</pre>}</Panel></ModuleFrame>;
}
