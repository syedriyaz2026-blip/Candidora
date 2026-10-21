import { Badge, Empty, Panel, useQuery } from "../ui";
import type { Row } from "../api";

type Payroll = { items: Row[] };

export function PayrollRegister({ visible }: { visible: boolean }) {
  const runs = useQuery<Payroll>(visible ? "/people/payroll/runs" : "");
  const runId = runs.data?.items?.[0]?.id || "";
  const register = useQuery<{ items: Row[] }>(runId ? `/people/payroll/runs/${runId}/entries` : "");
  if (!visible) return null;
  return <Panel title="Employee payroll register" subtitle="The latest payroll run is shown employee by employee with gross, deductions, net, and payment status.">
    {register.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Employee</th><th>Gross</th><th>Deductions</th><th>Net</th><th>Status</th></tr></thead><tbody>{register.data.items.map((row) => <tr key={row.id}><td>{row.employee_number}</td><td>{row.gross}</td><td>{Object.values(row.deductions || {}).reduce((sum: number, value: unknown) => sum + Number(value || 0), 0)}</td><td>{row.net}</td><td><Badge>{row.status}</Badge></td></tr>)}</tbody></table></div> : <Empty title="No payroll register yet" text="Calculate a payroll run to see employee-level entries here." />}
  </Panel>;
}
