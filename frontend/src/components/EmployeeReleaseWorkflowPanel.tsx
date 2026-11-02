import { useState } from "react";
import { send } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";

type Row = { id: string; employee_number: string; name?: string; manager_id?: string | null; status: string };

export function EmployeeReleaseWorkflowPanel({ visible }: { visible: boolean }) {
  const employees = useQuery<{ items: Row[] }>(visible ? "/people/release-workflow/employees" : "");
  const { act } = useAction();
  const [selected, setSelected] = useState("");
  const [manager, setManager] = useState("");
  if (!visible) return null;
  const row = employees.data?.items.find((item) => item.id === selected);
  return <Panel title="Manager release workflow" subtitle="Release an employee from a reporting line or assign them to another local manager.">
    {employees.data?.items?.length ? <>
      <div className="inline-actions">
        <select aria-label="Release workflow employee" value={selected} onChange={(event) => setSelected(event.target.value)}><option value="">Select employee</option>{employees.data.items.map((item) => <option key={item.id} value={item.id}>{item.employee_number} · {item.status}</option>)}</select>
        {row && <Badge>{row.manager_id ? "Assigned" : "Unassigned"}</Badge>}
        <Button disabled={!selected} onClick={() => act(async () => { await send("/people/release-workflow/release", { employee_ids: [selected] }); employees.reload(); setManager(""); }, "Employee released")}>Release</Button>
      </div>
      <div className="inline-actions"><select aria-label="Replacement manager" value={manager} onChange={(event) => setManager(event.target.value)}><option value="">Select manager</option>{employees.data.items.filter((item) => item.id !== selected).map((item) => <option key={item.id} value={item.id}>{item.employee_number}</option>)}</select><Button disabled={!selected || !manager} onClick={() => act(async () => { await send("/people/release-workflow/assign", { employee_ids: [selected], manager_id: manager }); employees.reload(); }, "Manager assigned")}>Assign manager</Button></div>
    </> : <Empty title="No employees" text="Employee records will appear here after onboarding." />}
  </Panel>;
}
