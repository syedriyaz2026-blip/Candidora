import { Empty, Panel, useQuery } from "../ui";
import type { Row } from "../api";

export function LeaveBalanceReport({ visible }: { visible: boolean }) {
  const report = useQuery<{ items: Row[] }>(visible ? "/people/leave/balances" : "");
  if (!visible) return null;
  return <Panel title="Organization leave balances" subtitle="HR view of allowance, pending/approved usage, and remaining leave by employee.">{report.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Employee</th><th>Policy</th><th>Allowance</th><th>Used</th><th>Remaining</th></tr></thead><tbody>{report.data.items.map((row) => <tr key={`${row.employee_id}-${row.policy_id}`}><td>{row.employee_number}</td><td>{row.policy_name}</td><td>{row.annual_days}</td><td>{row.used_days}</td><td>{row.remaining_days}</td></tr>)}</tbody></table></div> : <Empty title="No leave balances" text="Create employees and active leave policies to see balances." />}</Panel>;
}
