import { useState } from "react";
import { send } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";
import type { Row } from "../api";
export function EmployeeTransferPanel({ visible, employees }: { visible: boolean; employees: Row[] }) {
  const [employeeId, setEmployeeId] = useState("");
  const [form, setForm] = useState({ effective_at: "", reason: "", unit_id: "", position_id: "" });
  const transfers = useQuery<{ items: Row[] }>(visible && employeeId ? `/people/employees/${employeeId}/transfers` : "");
  const { act } = useAction();
  if (!visible) return null;
  return <Panel title="Employee transfers" subtitle="Move employees between units or positions while retaining career history."><div className="inline-actions"><select aria-label="Transfer employee" value={employeeId} onChange={(e) => setEmployeeId(e.target.value)}><option value="">Select employee</option>{employees.map((x) => <option key={x.id} value={x.id}>{x.employee_number}</option>)}</select></div>{employeeId && <><form className="inline-actions" onSubmit={(event) => { event.preventDefault(); act(async () => { await send(`/people/employees/${employeeId}/transfers`, { ...form, unit_id: form.unit_id || null, position_id: form.position_id || null, effective_at: new Date(form.effective_at).toISOString() }); setForm({ effective_at: "", reason: "", unit_id: "", position_id: "" }); transfers.reload(); }, "Employee transfer recorded"); }}><input required type="date" aria-label="Transfer effective date" value={form.effective_at} onChange={(e) => setForm({ ...form, effective_at: e.target.value })} /><input required placeholder="Reason" aria-label="Transfer reason" value={form.reason} onChange={(e) => setForm({ ...form, reason: e.target.value })} /><Button type="submit">Record transfer</Button></form>{transfers.data?.items?.length ? transfers.data.items.map((row, index) => <div className="list-row" key={`${row.effective_at}-${index}`}><span>{new Date(row.effective_at).toLocaleDateString()} · {row.reason}</span><Badge>{row.to_position_id || row.to_unit_id || "Assignment"}</Badge></div>) : <Empty title="No transfer history" text="Recorded transfers will appear here." />}</>}</Panel>;
}
