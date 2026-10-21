import { Empty, Panel, useQuery } from "../ui";

type Report = { attendance_status: Record<string, { records: number; hours: number }> };

export function AttendanceReport({ visible }: { visible: boolean }) {
  const report = useQuery<Report>(visible ? "/people/reports/workforce" : "");
  if (!visible) return null;
  const entries = Object.entries(report.data?.attendance_status || {});
  return <Panel title="Attendance analytics" subtitle="Recorded attendance volume and hours by status for this organization.">{entries.length ? <div className="table-wrap"><table><thead><tr><th>Status</th><th>Records</th><th>Hours</th></tr></thead><tbody>{entries.map(([status, value]) => <tr key={status}><td>{status}</td><td>{value.records}</td><td>{value.hours}</td></tr>)}</tbody></table></div> : <Empty title="No attendance analytics" text="Attendance records will appear here after they are recorded." />}</Panel>;
}
