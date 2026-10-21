import { Empty, Panel, useQuery } from "../ui";
import type { Row } from "../api";

export function SelfServiceLeaveBalances({ visible }: { visible: boolean }) {
  const self = useQuery<{ leave_policies: Row[] }>(visible ? "/people/self-service" : "");
  if (!visible) return null;
  const policies = self.data?.leave_policies || [];
  return <Panel title="My leave balances" subtitle="Pending and approved leave are included in the used balance.">{policies.length ? <div className="table-wrap"><table><thead><tr><th>Policy</th><th>Allowance</th><th>Used</th><th>Remaining</th></tr></thead><tbody>{policies.map((row) => <tr key={row.id}><td>{row.name}</td><td>{row.annual_days}</td><td>{row.used_days}</td><td>{row.remaining_days}</td></tr>)}</tbody></table></div> : <Empty title="No leave policies" text="Your organization has not configured an active leave policy." />}</Panel>;
}
