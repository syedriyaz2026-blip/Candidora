import { useState } from "react";
import { send } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";
import type { Row } from "../api";

export function EmployeePfProfilePanel({ visible, employees }: { visible: boolean; employees: Row[] }) {
  const profiles = useQuery<{ items: Row[] }>(visible ? "/statutory/pf/employee-profiles" : "");
  const [form, setForm] = useState({ employee_id: "", uan: "", pf_number: "", esi_number: "", pf_eligible: true });
  const { act } = useAction();
  if (!visible) return null;
  return <Panel title="Employee PF master" subtitle="Maintain employee UAN, PF number, ESI number, and PF eligibility.">
    <form className="inline-actions" onSubmit={(event) => { event.preventDefault(); act(async () => { await send(`/statutory/pf/employee-profiles/${form.employee_id}`, { uan: form.uan, pf_number: form.pf_number, esi_number: form.esi_number, pf_eligible: form.pf_eligible }, "PUT"); setForm({ employee_id: "", uan: "", pf_number: "", esi_number: "", pf_eligible: true }); profiles.reload(); }, "PF profile saved"); }}>
      <select required aria-label="PF employee" value={form.employee_id} onChange={(event) => { const existing = profiles.data?.items.find((row) => row.employee_id === event.target.value); setForm({ employee_id: event.target.value, uan: existing?.uan || "", pf_number: existing?.pf_number || "", esi_number: existing?.esi_number || "", pf_eligible: existing?.pf_eligible ?? true }); }}><option value="">Select employee</option>{employees.map((employee) => <option key={employee.id} value={employee.id}>{employee.employee_number}</option>)}</select>
      <input aria-label="UAN" placeholder="UAN" value={form.uan} onChange={(event) => setForm({ ...form, uan: event.target.value })} />
      <input aria-label="PF number" placeholder="PF number" value={form.pf_number} onChange={(event) => setForm({ ...form, pf_number: event.target.value })} />
      <input aria-label="ESI number" placeholder="ESI number" value={form.esi_number} onChange={(event) => setForm({ ...form, esi_number: event.target.value })} />
      <label><input type="checkbox" checked={form.pf_eligible} onChange={(event) => setForm({ ...form, pf_eligible: event.target.checked })} /> PF eligible</label>
      <Button type="submit">Save PF profile</Button>
    </form>
    {profiles.error && <p role="alert">{profiles.error}</p>}
    {profiles.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Employee</th><th>UAN</th><th>PF number</th><th>ESI number</th><th>Eligibility</th></tr></thead><tbody>{profiles.data.items.map((row) => <tr key={row.id}><td>{row.employee_id}</td><td>{row.uan || "—"}</td><td>{row.pf_number || "—"}</td><td>{row.esi_number || "—"}</td><td><Badge>{row.pf_eligible ? "ELIGIBLE" : "EXEMPT"}</Badge></td></tr>)}</tbody></table></div> : <Empty title="No employee PF profiles" text="Add PF master data for an employee." />}
  </Panel>;
}
