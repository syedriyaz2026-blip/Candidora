import { useState } from "react";
import { send } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";
import type { Row } from "../api";

export function FlexiAllocationPanel({ visible, employees }: { visible: boolean; employees: Row[] }) {
  const allocations = useQuery<{ items: Row[] }>(visible ? "/people/payroll/flexi/allocations" : "");
  const components = useQuery<{ items: Row[] }>(visible ? "/people/payroll/flexi/components" : "");
  const [form, setForm] = useState({ employee_id: "", component: "MEAL", amount: "", period_year: String(new Date().getFullYear()), period_month: String(new Date().getMonth() + 1), note: "" });
  const { act } = useAction();
  if (!visible) return null;
  return <Panel title="Flexi benefit allocations" subtitle="Allocate local flexi components for employee review and approval.">
    <form className="inline-actions" onSubmit={(event) => { event.preventDefault(); act(async () => { await send("/people/payroll/flexi/allocations", { ...form, amount: Number(form.amount), period_year: Number(form.period_year), period_month: Number(form.period_month) }); setForm({ ...form, employee_id: "", amount: "", note: "" }); allocations.reload(); }, "Flexi allocation created"); }}>
      <select required aria-label="Flexi employee" value={form.employee_id} onChange={(event) => setForm({ ...form, employee_id: event.target.value })}><option value="">Select employee</option>{employees.map((employee) => <option key={employee.id} value={employee.id}>{employee.employee_number}</option>)}</select>
      <select aria-label="Flexi component" value={form.component} onChange={(event) => setForm({ ...form, component: event.target.value })}>{(components.data?.items || []).map((component) => <option key={component.code} value={component.code}>{component.name}</option>)}</select>
      <input required type="number" min="0" step="0.01" aria-label="Flexi amount" placeholder="Amount" value={form.amount} onChange={(event) => setForm({ ...form, amount: event.target.value })} />
      <input required type="number" min="2000" max="2100" aria-label="Flexi year" value={form.period_year} onChange={(event) => setForm({ ...form, period_year: event.target.value })} />
      <input required type="number" min="1" max="12" aria-label="Flexi month" value={form.period_month} onChange={(event) => setForm({ ...form, period_month: event.target.value })} />
      <input aria-label="Flexi note" placeholder="Note" value={form.note} onChange={(event) => setForm({ ...form, note: event.target.value })} /><Button type="submit">Add allocation</Button>
    </form>
    {allocations.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Employee</th><th>Component</th><th>Period</th><th>Amount</th><th>Status</th><th /></tr></thead><tbody>{allocations.data.items.map((row) => <tr key={row.id}><td>{row.employee_id}</td><td>{row.component}</td><td>{row.period_year}-{String(row.period_month).padStart(2, "0")}</td><td>{row.amount}</td><td><Badge>{row.status}</Badge></td><td>{row.status === "PENDING" && <div className="inline-actions"><Button onClick={() => act(async () => { await send(`/people/payroll/flexi/allocations/${row.id}/decision`, { decision: "APPROVED", note: "Approved by HR" }); allocations.reload(); }, "Flexi allocation approved")}>Approve</Button><Button variant="ghost" onClick={() => act(async () => { await send(`/people/payroll/flexi/allocations/${row.id}/decision`, { decision: "REJECTED", note: "Rejected by HR" }); allocations.reload(); }, "Flexi allocation rejected")}>Reject</Button></div>}</td></tr>)}</tbody></table></div> : <Empty title="No flexi allocations" text="Create a component allocation for an employee and payroll period." />}
  </Panel>;
}
