import { Badge, Button, Empty, Panel, useQuery } from "../ui";
import type { Row } from "../api";

export function AttendanceRegularizationPanel({ visible, employees, onReview }: { visible: boolean; employees: Row[]; onReview: () => void }) {
  const requests = useQuery<{ items: Row[] }>(visible ? "/people/attendance/regularizations" : "");
  if (!visible) return null;
  return <Panel title="Attendance correction requests" subtitle="Review requested changes here. Independent decisions are made in the Approval center.">
    {requests.error ? <p role="alert">{requests.error}</p> : requests.loading ? <p role="status">Loading corrections…</p> : requests.data?.items.length ?
      <div className="table-wrap"><table><thead><tr><th>Employee</th><th>Requested status</th><th>Hours</th><th>Reason</th><th>Status</th><th>Decision note</th></tr></thead><tbody>
        {requests.data.items.map(row => <tr key={row.id}><td>{employees.find(employee => employee.id === row.employee_id)?.employee_number || row.employee_id}</td><td>{row.requested_status}</td><td>{row.requested_hours}</td><td>{row.reason}</td><td><Badge>{row.status}</Badge></td><td>{row.decision_note || "—"}</td></tr>)}
      </tbody></table></div> : <Empty title="No attendance corrections" text="Employee correction requests appear here after submission." />}
    <div className="inline-actions"><Button onClick={onReview}>Open Approval center</Button><Button variant="ghost" onClick={requests.reload}>Refresh corrections</Button></div>
  </Panel>;
}
