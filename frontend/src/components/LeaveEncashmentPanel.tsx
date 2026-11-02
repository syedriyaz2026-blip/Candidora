import { useState } from "react";
import { send } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";
import type { Row } from "../api";

export function LeaveEncashmentPanel({ visible, employees, policies }: { visible: boolean; employees: Row[]; policies: Row[] }) {
  const rows = useQuery<{ items: Row[] }>(visible ? "/people/leave/encashments" : "");
  const [form, setForm] = useState({ employee_id: "", policy_id: "", leave_year: "2026", days: "", daily_rate: "" });
  const { act } = useAction();
  if (!visible) return null;
  return <Panel title="Leave encashment" subtitle="Request and approve locally calculated leave encashment amounts.">
    <form className="inline-actions" onSubmit={(event) => { event.preventDefault(); act(async () => { await send("/people/leave/encashments", { employee_id: form.employee_id, policy_id: form.policy_id, leave_year: Number(form.leave_year), days: Number(form.days), daily_rate: Number(form.daily_rate) }); rows.reload(); }, "Encashment requested"); }}>
      <select required aria-label="Encashment employee" value={form.employee_id} onChange={(e) => setForm({ ...form, employee_id: e.target.value })}><option value="">Employee</option>{employees.map((row) => <option key={row.id} value={row.id}>{row.employee_number}</option>)}</select>
      <select required aria-label="Encashment policy" value={form.policy_id} onChange={(e) => setForm({ ...form, policy_id: e.target.value })}><option value="">Policy</option>{policies.map((row) => <option key={row.id} value={row.id}>{row.name}</option>)}</select>
      <input required type="number" aria-label="Encashment days" placeholder="Days" value={form.days} onChange={(e) => setForm({ ...form, days: e.target.value })} />
      <input required type="number" aria-label="Encashment daily rate" placeholder="Daily rate" value={form.daily_rate} onChange={(e) => setForm({ ...form, daily_rate: e.target.value })} />
      <Button type="submit">Request</Button>
    </form>
    {rows.data?.items?.length ? rows.data.items.map((row) => <div className="list-row" key={row.id}><span>{row.employee_id} · {row.days} days · {row.amount}</span>{row.status === "PENDING" ? <Button onClick={() => act(async () => { await send(`/people/leave/encashments/${row.id}/decision`, { decision: "APPROVED", note: "Approved by HR" }); rows.reload(); }, "Encashment approved")}>Approve</Button> : <Badge>{row.status}</Badge>}</div>) : <Empty title="No encashment requests" text="Create a leave encashment request for an employee." />}
  </Panel>;
}
