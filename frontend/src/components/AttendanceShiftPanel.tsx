import { useState } from "react";
import { send } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";
import type { Row } from "../api";

export function AttendanceShiftPanel({ visible, employees }: { visible: boolean; employees: Row[] }) {
  const shifts = useQuery<{ items: Row[] }>(visible ? "/people/attendance/shifts" : "");
  const plans = useQuery<{ items: Row[] }>(visible ? "/people/attendance/production-plans" : "");
  const [shift, setShift] = useState({ code: "", name: "", start_time: "09:00", end_time: "18:00" });
  const [assignment, setAssignment] = useState({ employee_id: "", shift_id: "", effective_from: "" });
  const assignments = useQuery<{ items: Row[] }>(visible && assignment.employee_id ? `/people/attendance/employees/${assignment.employee_id}/shifts` : "");
  const { act } = useAction();
  if (!visible) return null;
  return <Panel title="Attendance shifts" subtitle="Create shifts and assign employees with effective dates.">
    <form className="inline-actions" onSubmit={(event) => { event.preventDefault(); act(async () => { await send("/people/attendance/shifts", shift); setShift({ code: "", name: "", start_time: "09:00", end_time: "18:00" }); shifts.reload(); plans.reload(); }, "Shift created"); }}>
      <input required aria-label="Shift code" placeholder="Code" value={shift.code} onChange={(event) => setShift({ ...shift, code: event.target.value })} />
      <input required aria-label="Shift name" placeholder="Shift name" value={shift.name} onChange={(event) => setShift({ ...shift, name: event.target.value })} />
      <input required type="time" aria-label="Shift start" value={shift.start_time} onChange={(event) => setShift({ ...shift, start_time: event.target.value })} />
      <input required type="time" aria-label="Shift end" value={shift.end_time} onChange={(event) => setShift({ ...shift, end_time: event.target.value })} />
      <Button type="submit">Create shift</Button>
    </form>
    <form className="inline-actions" onSubmit={(event) => { event.preventDefault(); act(async () => { await send("/people/attendance/shifts/assign", { ...assignment, effective_from: new Date(assignment.effective_from).toISOString() }); assignments.reload(); }, "Shift assigned"); }}>
      <select required aria-label="Shift employee" value={assignment.employee_id} onChange={(event) => setAssignment({ ...assignment, employee_id: event.target.value })}><option value="">Select employee</option>{employees.map((employee) => <option key={employee.id} value={employee.id}>{employee.employee_number}</option>)}</select>
      <select required aria-label="Shift assignment" value={assignment.shift_id} onChange={(event) => setAssignment({ ...assignment, shift_id: event.target.value })}><option value="">Select shift</option>{(shifts.data?.items || []).map((row) => <option key={row.id} value={row.id}>{row.name}</option>)}</select>
      <input required type="date" aria-label="Shift effective date" value={assignment.effective_from} onChange={(event) => setAssignment({ ...assignment, effective_from: event.target.value })} />
      <Button type="submit">Assign shift</Button>
    </form>
    {assignment.employee_id && <div aria-label="Employee shift history">
      {assignments.error ? <p role="alert">{assignments.error}</p> : assignments.loading ? <p role="status">Loading shift history…</p> : assignments.data?.items.length ? assignments.data.items.map(row => <div className="list-row" key={row.id}><span>{shifts.data?.items.find(shift => shift.id === row.shift_id)?.name || row.shift_id}</span><span>{new Date(row.effective_from).toLocaleDateString()} – {row.effective_to ? new Date(row.effective_to).toLocaleDateString() : "Ongoing"}</span></div>) : <p>No shifts assigned to this employee.</p>}
    </div>}
    {shifts.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Code</th><th>Name</th><th>Hours</th><th>Status</th><th /></tr></thead><tbody>{shifts.data.items.map((row) => <tr key={row.id}><td>{row.code}</td><td>{row.name}</td><td>{row.start_time} – {row.end_time}</td><td><Badge>{row.active ? "ACTIVE" : "INACTIVE"}</Badge></td><td><Button variant="ghost" onClick={() => act(async () => { await send(`/people/attendance/shifts/${row.id}`, undefined, "DELETE"); shifts.reload(); plans.reload(); }, "Shift archived")}>Archive</Button></td></tr>)}</tbody></table></div> : <Empty title="No shifts" text="Create a shift before assigning employees." />}
    {plans.data?.items?.length ? <div className="list-row"><span>Production plans</span><Badge>{plans.data.items.length}</Badge></div> : null}
  </Panel>;
}
