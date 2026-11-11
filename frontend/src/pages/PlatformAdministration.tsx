import { useEffect, useState } from "react";
import { Activity, AlertTriangle, BookOpen, CheckCircle2, Database, FileText, Gauge, HardDrive, RefreshCw, Scale, ShieldCheck, Workflow } from "lucide-react";
import { NavLink } from "react-router-dom";
import { adminApi, hasAnyPermission } from "../api";
import { Button, useApp } from "../ui";

type Dashboard = { users: number; organizations: number; agencies: number; security_events: number; audit_events: number; tasks: Record<string, number> };
type Health = { api: string; database: string; storage: string; redis: string; worker: string; scheduler: string; failed_jobs: number; webhook_failures: number; notification_failures: number; email: string; payment_provider: string; migrations: string; backups: string };

const modules = [
  { path: "/admin/platform/security", label: "Security", description: "Investigate events, sessions, and resolutions.", icon: ShieldCheck, permissions: ["security.read"] },
  { path: "/admin/platform/operations", label: "Operations", description: "Monitor queues, workers, storage, and failures.", icon: Activity, permissions: ["operations.read"] },
  { path: "/admin/platform/privacy", label: "Privacy & retention", description: "Review retention eligibility and governed sweeps.", icon: Scale, permissions: ["retention.read"] },
  { path: "/admin/platform/workflows", label: "Workflows", description: "Review governed workflow definitions and status.", icon: Workflow, permissions: ["workflows.read"] },
  { path: "/admin/platform/usage", label: "Usage & entitlements", description: "Inspect the current subscriber entitlement state.", icon: Gauge, permissions: ["usage.read"] },
  { path: "/admin/platform/storage", label: "Storage", description: "Review manifests and reconcile referenced objects.", icon: HardDrive, permissions: ["storage.read"] },
  { path: "/admin/platform/assessment", label: "Assessment content", description: "Review question-bank coverage, validation state, and rotation inventory.", icon: BookOpen, permissions: ["assessment.read"] },
  { path: "/admin/audit-logs", label: "Audit evidence", description: "Search append-only governance evidence.", icon: FileText, permissions: ["audit.read"] },
  { path: "/system-health", label: "System health", description: "View service and deployment readiness signals.", icon: Database, permissions: ["operations.read"] },
];

export function PlatformAdministration() {
  const { user, toast } = useApp();
  const [dashboard, setDashboard] = useState<Dashboard | null>(null);
  const [health, setHealth] = useState<Health | null>(null);
  const [events, setEvents] = useState<any[]>([]);
  const [busy, setBusy] = useState(false);
  const canSecurity = hasAnyPermission(user, ["security.read"]);
  const canDashboard = hasAnyPermission(user, ["operations.read", "security.read", "billing.read"]);
  const canOperations = hasAnyPermission(user, ["operations.read"]);

  const load = async () => {
    setBusy(true);
    try {
      const [nextDashboard, nextHealth, nextEvents] = await Promise.all([
        canDashboard ? adminApi.getPlatformDashboard() : Promise.resolve(null),
        canOperations ? adminApi.getOperationsHealth() : Promise.resolve(null),
        canSecurity ? adminApi.listSecurityEvents({ page_size: 8 }) : Promise.resolve({ items: [] }),
      ]);
      setDashboard(nextDashboard);
      setHealth(nextHealth);
      setEvents(nextEvents.items || []);
    } catch (error) {
      toast((error as Error).message, true);
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => { void load(); }, [canSecurity, canDashboard, canOperations]);

  return (
    <div className="page-stack">
      <div className="page-heading">
        <div><span className="eyebrow">ADMINISTRATION</span><h1>Platform control center</h1><p className="muted">Access, governance, security, billing, privacy, and reliability in one scoped view.</p></div>
        <Button className="ghost" onClick={() => void load()} busy={busy}><RefreshCw size={16} /> Refresh</Button>
      </div>
      <div className="stat-grid">
        {[["Users", dashboard?.users ?? "—"], ["Organizations", dashboard?.organizations ?? "—"], ["Agencies", dashboard?.agencies ?? "—"], ["Security events", dashboard?.security_events ?? "—"]].map(([label, value]) => <div className="stat-card" key={label}><span className="muted">{label}</span><strong>{value}</strong></div>)}
      </div>
      <section className="panel">
        <div className="panel-heading"><div><span className="eyebrow">GOVERNANCE MODULES</span><h2>Open a focused workspace</h2><p>Each module is independently authorized by its backend permission.</p></div><Gauge size={19} /></div>
        <div className="two-column">
          {modules.filter((item) => hasAnyPermission(user, item.permissions)).map(({ path, label, description, icon: Icon }) => <NavLink className="panel" key={path} to={path}><div className="panel-heading"><div><h2>{label}</h2><p>{description}</p></div><Icon size={18} /></div><span className="text-link">Open module →</span></NavLink>)}
        </div>
      </section>
      <div className="two-column">
        <section className="panel"><div className="panel-heading"><div><span className="eyebrow">OPERATIONS</span><h2>Production readiness</h2></div><Activity size={19} /></div>{health && <div className="status-list">{Object.entries(health).filter(([key]) => ["api", "database", "storage", "redis", "worker", "scheduler", "email", "payment_provider", "migrations", "backups"].includes(key)).map(([key, value]) => <div className="status-row" key={key}><span>{key.replaceAll("_", " ")}</span><span className={String(value).includes("UP") || value === "CONFIGURED" ? "status-good" : "status-warn"}>{String(value)} {String(value).includes("UP") || value === "CONFIGURED" ? <CheckCircle2 size={14} /> : <AlertTriangle size={14} />}</span></div>)}</div>}</section>
        <section className="panel"><div className="panel-heading"><div><span className="eyebrow">QUEUE</span><h2>Background jobs</h2></div><Activity size={19} /></div><div className="status-list">{Object.entries(dashboard?.tasks || {}).map(([key, value]) => <div className="status-row" key={key}><span>{key}</span><strong>{value}</strong></div>)}{health && <div className="status-row"><span>Failed / dead</span><strong className={health.failed_jobs ? "status-warn" : "status-good"}>{health.failed_jobs}</strong></div>}</div></section>
      </div>
      {canSecurity && <section className="panel"><div className="panel-heading"><div><span className="eyebrow">SECURITY CENTER</span><h2>Recent events</h2></div><ShieldCheck size={19} /></div>{events.length ? <div className="table-wrap"><table><thead><tr><th>Event</th><th>Severity</th><th>Status</th><th>Created</th></tr></thead><tbody>{events.map((event) => <tr key={event.id}><td>{event.event_type}</td><td>{event.severity}</td><td>{event.effective_status}</td><td>{new Date(event.created_at).toLocaleString()}</td></tr>)}</tbody></table></div> : <p className="muted">No security events in the current scope.</p>}</section>}
    </div>
  );
}
