import { Empty, Panel, useQuery } from "../ui";

type Summary = { total: number; verified: number; pending: number; rejected: number; expired: number };

export function ComplianceSummary({ visible }: { visible: boolean }) {
  const summary = useQuery<Summary>(visible ? "/people/compliance/summary" : "");
  if (!visible) return null;
  return <Panel title="Compliance readiness summary" subtitle="Organization-level document verification and expiry counts.">{summary.data ? <div className="metric-grid">{Object.entries(summary.data).map(([key, value]) => <div className="metric-card" key={key}><span>{key}</span><strong>{value}</strong><small>Organization scoped</small></div>)}</div> : <Empty title="No compliance data" text="Document summary will appear after employee documents are added." />}</Panel>;
}
