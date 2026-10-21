import { useState } from "react";
import { Badge, Empty, Panel, useQuery } from "../ui";
import type { Row } from "../api";

type Employees = { items: Row[] };
type Detail = { employee: Row; documents: Row[]; salary: Row[] };

export function EmployeeDirectory({ visible }: { visible: boolean }) {
  const employees = useQuery<Employees>(visible ? "/people/employees" : "");
  const [selected, setSelected] = useState("");
  const detail = useQuery<Detail>(selected ? `/people/employees/${selected}` : "");
  if (!visible) return null;
  return <Panel title="Employee master profile" subtitle="Open a complete organization-scoped employee record with reporting line, documents, and salary history.">{employees.data?.items?.length ? <><select aria-label="Employee profile" value={selected} onChange={(event) => setSelected(event.target.value)}><option value="">Select employee</option>{employees.data.items.map((row) => <option key={row.id} value={row.id}>{row.employee_number}</option>)}</select>{detail.data ? <div className="list-row"><span><strong>{detail.data.employee.employee_number}</strong> · {detail.data.employee.employment_type} · {detail.data.employee.status}<br />{detail.data.employee.unit?.name || "No unit"} · {detail.data.employee.position?.title || "No position"} · Manager: {detail.data.employee.manager?.employee_number || "None"}</span><span className="inline-actions"><Badge>{detail.data.documents.length} documents</Badge><Badge>{detail.data.salary.length} salary records</Badge></span></div> : <Empty title="Select an employee" text="Choose an employee to view the master profile." />}</> : <Empty title="No employees" text="Employee profiles will appear after onboarding records are created." />}</Panel>;
}
