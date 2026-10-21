import { send } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";
import type { Row } from "../api";

export function CompanyJobLifecycle() {
  const jobs = useQuery<{ items: Row[] }>("/company/jobs");
  const { act } = useAction();
  const controllable = (jobs.data?.items || []).filter((job) => ["PUBLISHED", "ACTIVE", "PAUSED"].includes(job.lifecycle_status));
  return <Panel title="Job lifecycle controls" subtitle="Pause a live posting temporarily or resume a paused posting. Every transition is audited.">{controllable.length ? controllable.map((job) => <div className="list-row" key={job.id}><span>{job.title} <Badge>{job.lifecycle_status}</Badge></span>{["PUBLISHED", "ACTIVE"].includes(job.lifecycle_status) ? <Button variant="ghost" onClick={() => act(async () => { await send(`/jobs/${job.id}/approval`, { action: "PAUSE", note: "Paused from company workspace" }); jobs.reload(); }, "Job paused")}>Pause</Button> : <Button onClick={() => act(async () => { await send(`/jobs/${job.id}/approval`, { action: "RESUME", note: "Resumed from company workspace" }); jobs.reload(); }, "Job resumed")}>Resume</Button>}</div>) : <Empty title="No controllable postings" text="Published and paused jobs will appear here." />}</Panel>;
}
