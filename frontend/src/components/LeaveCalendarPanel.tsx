import { useQuery, Panel, Badge, Empty } from "../ui";

type LeaveCalendar = { leave: { id: string; employee_number: string; start_date: string; end_date: string; days: number }[]; holidays: { id: string; date: string; name: string; state: string }[] };

export function LeaveCalendarPanel({ visible }: { visible: boolean }) {
  const year = new Date().getFullYear();
  const calendar = useQuery<LeaveCalendar>(visible ? `/people/leave/calendar?year=${year}` : "");
  if (!visible) return null;
  return <Panel title={`${year} leave calendar`} subtitle="Approved organization leave and active statutory holidays from the local database.">
    {calendar.data && (calendar.data.leave.length || calendar.data.holidays.length) ? <div className="table-wrap"><table><thead><tr><th>Date</th><th>Event</th><th>Type</th><th>Details</th></tr></thead><tbody>
      {calendar.data.holidays.map((row) => <tr key={`holiday-${row.id}`}><td>{new Date(row.date).toLocaleDateString()}</td><td>{row.name}</td><td><Badge>HOLIDAY</Badge></td><td>{row.state}</td></tr>)}
      {calendar.data.leave.map((row) => <tr key={`leave-${row.id}`}><td>{new Date(row.start_date).toLocaleDateString()} – {new Date(row.end_date).toLocaleDateString()}</td><td>{row.employee_number}</td><td><Badge>APPROVED LEAVE</Badge></td><td>{row.days} days</td></tr>)}
    </tbody></table></div> : <Empty title="No calendar events" text="Approved leave and active statutory holidays will appear here." />}
  </Panel>;
}
