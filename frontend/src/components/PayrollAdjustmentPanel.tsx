import { useState } from "react";
import { send } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";
import type { Row } from "../api";

export function PayrollAdjustmentPanel({ visible, employees }: { visible: boolean; employees: Row[] }) {
  const adjustments = useQuery<{ items: Row[] }>(visible ? "/people/payroll/adjustments" : "");
  const [form, setForm] = useState({ employee_id: "", adjustment_type: "ARREAR", amount: "", period_year: String(new Date().getFullYear()), period_month: String(new Date().getMonth() + 1), note: "" });
  const { act } = useAction();
  const [editingId, setEditingId] = useState("");
  if (!visible) return null;
  return <Panel title="Payroll adjustments" subtitle="Record arrears, reimbursements, loss-of-pay, and overrides before payroll calculation.">
    <form className="inline-actions" onSubmit={(event) => { event.preventDefault(); act(async () => { await send(editingId ? `/people/payroll/adjustments/${editingId}` : "/people/payroll/adjustments", { ...form, amount: Number(form.amount), period_year: Number(form.period_year), period_month: Number(form.period_month) }, editingId ? "PUT" : "POST"); setForm({ ...form, employee_id: "", amount: "", note: "" }); setEditingId(""); adjustments.reload(); }, "Payroll adjustment saved"); }}>
      <select required aria-label="Adjustment employee" value={form.employee_id} onChange={(event) => setForm({ ...form, employee_id: event.target.value })}><option value="">Select employee</option>{employees.map((employee) => <option key={employee.id} value={employee.id}>{employee.employee_number}</option>)}</select>
      <select aria-label="Adjustment type" value={form.adjustment_type} onChange={(event) => setForm({ ...form, adjustment_type: event.target.value })}><option value="ARREAR">Arrear</option><option value="REIMBURSEMENT">Reimbursement</option><option value="LOP">Loss of pay</option><option value="OVERRIDE">Override</option></select>
      <input required type="number" min="0" step="0.01" aria-label="Adjustment amount" placeholder="Amount" value={form.amount} onChange={(event) => setForm({ ...form, amount: event.target.value })} />
      <input required type="number" min="2000" max="2100" aria-label="Adjustment year" value={form.period_year} onChange={(event) => setForm({ ...form, period_year: event.target.value })} />
      <input required type="number" min="1" max="12" aria-label="Adjustment month" value={form.period_month} onChange={(event) => setForm({ ...form, period_month: event.target.value })} />
      <input aria-label="Adjustment note" placeholder="Note" value={form.note} onChange={(event) => setForm({ ...form, note: event.target.value })} />
      <Button type="submit">{editingId ? "Save adjustment" : "Add adjustment"}</Button>
      {editingId && <Button variant="ghost" onClick={() => { setEditingId(""); setForm({ ...form, employee_id: "", amount: "", note: "" }); }}>Cancel adjustment edit</Button>}
    </form>
    {adjustments.error && <p role="alert">{adjustments.error}</p>}
    {(adjustments.data?.items || []).filter((row) => row.status === "PENDING").map((row) => <div key={row.id} className="inline-actions"><span>{employees.find((employee) => employee.id === row.employee_id)?.employee_number || row.employee_id} · {row.adjustment_type} · {row.amount}</span><Button variant="secondary" onClick={() => { setEditingId(row.id); setForm({ employee_id: row.employee_id, adjustment_type: row.adjustment_type, amount: String(row.amount), period_year: String(row.period_year), period_month: String(row.period_month), note: row.note || "" }); }}>Edit adjustment</Button><Button variant="ghost" onClick={() => act(async () => { await send(`/people/payroll/adjustments/${row.id}`, undefined, "DELETE"); if (editingId === row.id) { setEditingId(""); setForm({ ...form, employee_id: "", amount: "", note: "" }); } adjustments.reload(); }, "Pending adjustment deleted")}>Delete adjustment</Button></div>)}
    {adjustments.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Employee</th><th>Type</th><th>Period</th><th>Amount</th><th>Status</th><th /></tr></thead><tbody>{adjustments.data.items.map((row) => <tr key={row.id}><td>{row.employee_id}</td><td>{row.adjustment_type}</td><td>{row.period_year}-{String(row.period_month).padStart(2, "0")}</td><td>{row.amount}</td><td><Badge>{row.status}</Badge></td><td>{row.status === "PENDING" && <Button onClick={() => act(async () => { await send(`/people/payroll/adjustments/${row.id}/approve`, {}); adjustments.reload(); }, "Adjustment approved")}>Approve</Button>}</td></tr>)}</tbody></table></div> : <Empty title="No payroll adjustments" text="Add a payroll adjustment for a selected employee and period." />}
  </Panel>;
}
