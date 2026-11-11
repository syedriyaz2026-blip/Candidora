import { Badge, Button, Empty, Panel, useQuery } from "../ui";
import type { Row } from "../api";

export function PfBatchDownloadsPanel({ visible }: { visible: boolean }) {
  const batches = useQuery<{ items: Row[] }>(visible ? "/statutory/pf/monthly-batches" : "");
  if (!visible) return null;
  const ready = (batches.data?.items || []).filter((row) => ["WORKING_GENERATED", "CHALLAN_READY", "PORTAL_SUBMISSION_READY"].includes(row.status));
  return <Panel title="PF activity files" subtitle="Download locally generated PF activity, ECR, and challan artifacts for operator review." action={<Button variant="ghost" onClick={batches.reload}>Refresh PF files</Button>}>
    {batches.error && <p role="alert">{batches.error}</p>}
    {ready.length ? ready.map((row) => <div className="list-row" key={row.id}><span>{row.period_year}-{String(row.period_month).padStart(2, "0")} <Badge>{row.status}</Badge></span><div className="inline-actions">{["CHALLAN_READY", "PORTAL_SUBMISSION_READY"].includes(row.status) && <Button variant="ghost" onClick={() => window.open(`/api/statutory/pf/monthly-batches/${row.id}/activity-files`, "_blank")}>Activity ZIP</Button>}<Button variant="ghost" onClick={() => window.open(`/api/statutory/pf/monthly-batches/${row.id}/ecr`, "_blank")}>ECR</Button>{["CHALLAN_READY", "PORTAL_SUBMISSION_READY"].includes(row.status) && <Button variant="ghost" onClick={() => window.open(`/api/statutory/pf/monthly-batches/${row.id}/challan`, "_blank")}>Challan</Button>}</div></div>) : !batches.error && <Empty title="No generated PF files" text="Generate PF working and challan data before downloading artifacts." />}
  </Panel>;
}
