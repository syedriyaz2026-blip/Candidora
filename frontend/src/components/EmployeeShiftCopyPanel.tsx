import { useState } from "react";
import { send } from "../api";
import type { Row } from "../api";
import { Button, Panel, useAction } from "../ui";

export function EmployeeShiftCopyPanel({ visible, employees }: { visible: boolean; employees: Row[] }) {
  const [form, setForm] = useState({ source_employee_id: "", target_employee_id: "", effective_from: "" });
  const { act } = useAction();
  if (!visible) return null;
  return <Panel title="Copy employee shifts" subtitle="Copy the source employee's active shift assignments to another employee."><form className="inline-actions" onSubmit={(event) => { event.preventDefault(); act(async () => { await send("/people/attendance/shifts/copy", { ...form, effective_from: new Date(form.effective_from).toISOString() }); setForm({ source_employee_id: "", target_employee_id: "", effective_from: "" }); }, "Shift assignments copied"); }}><select required aria-label="Source employee" value={form.source_employee_id} onChange={(e) => setForm({ ...form, source_employee_id: e.target.value })}><option value="">Source employee</option>{employees.map((row) => <option key={row.id} value={row.id}>{row.employee_number}</option>)}</select><select required aria-label="Target employee" value={form.target_employee_id} onChange={(e) => setForm({ ...form, target_employee_id: e.target.value })}><option value="">Target employee</option>{employees.filter((row) => row.id !== form.source_employee_id).map((row) => <option key={row.id} value={row.id}>{row.employee_number}</option>)}</select><input required type="date" aria-label="Copy effective date" value={form.effective_from} onChange={(e) => setForm({ ...form, effective_from: e.target.value })} /><Button type="submit">Copy shifts</Button></form></Panel>;
}
