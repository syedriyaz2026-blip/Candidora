import { useState } from "react";
import { send } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";

type Summary = { total: number; verified: number; pending: number; rejected: number; expired: number };

export function ComplianceSummary({ visible }: { visible: boolean }) {
  const summary = useQuery<Summary>(visible ? "/people/compliance/summary" : "");
  const todo = useQuery<{ items: { id: string; type: string; employee_id: string | null; label: string }[] }>(visible ? "/people/compliance/todo" : "");
  const [jobId, setJobId] = useState("");
  const job = useQuery<{ status: string }>(jobId ? `/people/compliance/todo/jobs/${jobId}` : "");
  const { act } = useAction();
  if (!visible) return null;
  return <><Panel title="Compliance readiness summary" subtitle="Organization-level document verification and expiry counts.">{summary.data ? <div className="metric-grid">{Object.entries(summary.data).map(([key, value]) => <div className="metric-card" key={key}><span>{key}</span><strong>{value}</strong><small>Organization scoped</small></div>)}</div> : <Empty title="No compliance data" text="Document summary will appear after employee documents are added." />}</Panel><Panel title="Compliance ToDo" subtitle="Pending local document, IT proof, expiry, and approval work."><div className="inline-actions"><Button onClick={() => act(async () => { const result = await send<{ job_id: string }>("/people/compliance/todo/jobs", {}, "POST"); setJobId(result.job_id); }, "Compliance scan queued")}>Run local scan</Button>{job.data && <Badge>{job.data.status}</Badge>}</div>{todo.data?.items.length ? todo.data.items.map((item) => <div className="list-row" key={`${item.type}-${item.id}`}><span>{item.label}{item.employee_id ? ` · ${item.employee_id}` : ""}</span><Badge>{item.type}</Badge></div>) : <Empty title="No compliance tasks" text="The local compliance queue is clear." />}</Panel></>;
}
