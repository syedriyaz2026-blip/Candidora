import { send } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";

type Entry = { id: string; employee_id: string; employee_number: string; work_date: string; description: string; hours: number; status: string };

export function TimeTrackerPanel({ visible }: { visible: boolean }) {
  const entries = useQuery<{ items: Entry[] }>(visible ? "/people/attendance/time-tracker" : "");
  const { act } = useAction();
  if (!visible) return null;
  return <Panel title="Time tracker review" subtitle="Review employee-submitted local timesheets.">{entries.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Employee</th><th>Date</th><th>Hours</th><th>Status</th><th>Decision</th></tr></thead><tbody>{entries.data.items.map((row) => <tr key={row.id}><td>{row.employee_number}</td><td>{new Date(row.work_date).toLocaleDateString()}</td><td>{row.hours}</td><td><Badge>{row.status}</Badge></td><td>{row.status === "SUBMITTED" && <div className="inline-actions"><Button onClick={() => act(async () => { await send(`/people/attendance/time-tracker/${row.id}/decision`, { decision: "APPROVED", note: "Approved by HR" }); entries.reload(); }, "Timesheet approved")}>Approve</Button><Button variant="ghost" onClick={() => act(async () => { await send(`/people/attendance/time-tracker/${row.id}/decision`, { decision: "REJECTED", note: "Rejected by HR" }); entries.reload(); }, "Timesheet rejected")}>Reject</Button></div>}</td></tr>)}</tbody></table></div> : <Empty title="No time tracker entries" text="Employee-submitted timesheets will appear here." />}</Panel>;
}
