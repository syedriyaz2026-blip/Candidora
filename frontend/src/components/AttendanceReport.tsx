import { useState } from "react";
import { Empty, Panel, useQuery } from "../ui";

type Report = { items: { id: string; employee_number: string; work_date: string; status: string; hours: number; source: string }[] };

export function AttendanceReport({ visible }: { visible: boolean }) {
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const report = useQuery<Report>(visible ? `/people/reports/attendance${from || to ? `?${from ? `from_date=${from}` : ""}${from && to ? "&" : ""}${to ? `to_date=${to}` : ""}` : ""}` : "");
  if (!visible) return null;
  const query = `${from ? `from_date=${from}` : ""}${from && to ? "&" : ""}${to ? `to_date=${to}` : ""}`;
  return <Panel title="Attendance report" subtitle="Filter organization-scoped attendance records by reporting period."><div className="inline-actions"><label>From <input type="date" value={from} onChange={(e) => setFrom(e.target.value)} /></label><label>To <input type="date" value={to} onChange={(e) => setTo(e.target.value)} /></label><a className="button ghost" href={`/api/people/reports/attendance/export${query ? `?${query}` : ""}`}>Export CSV</a></div>{report.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Employee</th><th>Date</th><th>Status</th><th>Hours</th><th>Source</th></tr></thead><tbody>{report.data.items.map((row) => <tr key={row.id}><td>{row.employee_number}</td><td>{new Date(row.work_date).toLocaleDateString()}</td><td>{row.status}</td><td>{row.hours}</td><td>{row.source}</td></tr>)}</tbody></table></div> : <Empty title="No attendance records" text="Attendance records will appear here after they are recorded." />}</Panel>;
}
