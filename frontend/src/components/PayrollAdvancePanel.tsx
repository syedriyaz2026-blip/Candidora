import { useState } from "react";
import { send } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";
import type { Row } from "../api";

export function PayrollAdvancePanel({ visible, employees }: { visible: boolean; employees: Row[] }) {
  const advances = useQuery<{ items: Row[] }>(visible ? "/people/payroll/advances" : "");
  const [form, setForm] = useState({ employee_id: "", amount: "", installments: "1", note: "" });
  const { act } = useAction();
  if (!visible) return null;
  return <Panel title="Salary advances" subtitle="Create and manage unreleased employee salary advances.">
    <form className="inline-actions" onSubmit={(event) => { event.preventDefault(); act(async () => { await send("/people/payroll/advances", { ...form, amount: Number(form.amount), installments: Number(form.installments) }); setForm({ ...form, amount: "", note: "" }); advances.reload(); }, "Salary advance created"); }}><select required aria-label="Advance employee" value={form.employee_id} onChange={(e) => setForm({ ...form, employee_id: e.target.value })}><option value="">Select employee</option>{employees.map((x) => <option key={x.id} value={x.id}>{x.employee_number}</option>)}</select><input required type="number" min="0.01" step="0.01" aria-label="Advance amount" placeholder="Amount" value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} /><input required type="number" min="1" max="120" aria-label="Advance installments" value={form.installments} onChange={(e) => setForm({ ...form, installments: e.target.value })} /><input aria-label="Advance note" placeholder="Note" value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} /><Button type="submit">Add advance</Button></form>
    {advances.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Employee</th><th>Amount</th><th>Installments</th><th>Outstanding</th><th>Status</th><th /></tr></thead><tbody>{advances.data.items.map((row) => <tr key={row.id}><td>{row.employee_id}</td><td>{row.amount}</td><td>{row.installments}</td><td>{row.outstanding}</td><td><Badge>{row.status}</Badge></td><td>{row.status === "ACTIVE" ? <div className="inline-actions"><Button onClick={() => act(async () => { await send(`/people/payroll/advances/${row.id}/release`, {}); advances.reload(); }, "Advance released")}>Release</Button><Button variant="ghost" onClick={() => act(async () => { await send(`/people/payroll/advances/${row.id}`, undefined, "DELETE"); advances.reload(); }, "Advance deleted")}>Delete</Button></div> : "—"}</td></tr>)}</tbody></table></div> : <Empty title="No salary advances" text="Create an advance for an employee when required." />}
  </Panel>;
}
