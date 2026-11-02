import { useState } from "react";
import { send } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";
import type { Row } from "../api";

export function PayrollServicePanel({ visible, employees }: { visible: boolean; employees: Row[] }) {
  const services = useQuery<{ items: Row[] }>(visible ? "/people/payroll/services" : "");
  const [regime, setRegime] = useState<Record<string, string>>({});
  const { act } = useAction();
  if (!visible) return null;
  return <Panel title="Payroll service enablement" subtitle="Manage FBP, investment, and income-tax regime settings per employee.">
    {services.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Employee</th><th>FBP</th><th>Investment</th><th>Tax regime</th><th>Actions</th></tr></thead><tbody>{services.data.items.map((row) => <tr key={row.employee_id}><td>{row.employee_number}</td><td><Badge>{row.fbp_enabled ? "ENABLED" : "DISABLED"}</Badge></td><td><Badge>{row.investment_enabled ? "ENABLED" : "DISABLED"}</Badge></td><td><select aria-label={`Tax regime ${row.employee_id}`} value={regime[row.employee_id] || row.tax_regime} onChange={(e) => setRegime({ ...regime, [row.employee_id]: e.target.value })}><option value="OLD">Old regime</option><option value="NEW">New regime</option></select></td><td><div className="inline-actions"><Button onClick={() => act(async () => { await send(`/people/payroll/services/enable/fbp/${row.employee_id}`, { employee_id: row.employee_id, enabled: !row.fbp_enabled }, "PATCH"); services.reload(); }, "FBP setting updated")}>{row.fbp_enabled ? "Disable FBP" : "Enable FBP"}</Button><Button variant="ghost" onClick={() => act(async () => { await send(`/people/payroll/services/tax-regime/${row.employee_id}`, { financial_year: "2026-27", tax_regime: regime[row.employee_id] || row.tax_regime, components: {} }, "PATCH"); services.reload(); }, "Tax regime updated")}>Save regime</Button></div></td></tr>)}</tbody></table></div> : <Empty title="No payroll services" text="Employee payroll service settings will appear here." />}
    {!employees.length && <Empty title="No employees" text="Create employees before enabling payroll services." />}
  </Panel>;
}
