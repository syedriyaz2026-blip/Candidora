import { Empty, Panel, useQuery } from "../ui";
import type { Row } from "../api";

export function SelfServicePayslipHistory({ visible }: { visible: boolean }) {
  const self = useQuery<{ payroll_entries: Row[] }>(visible ? "/people/self-service" : "");
  if (!visible) return null;
  const entries = self.data?.payroll_entries || [];
  return <Panel title="Payslip periods" subtitle="Each payroll entry is linked to its payroll period and run status.">{entries.length ? <div className="table-wrap"><table><thead><tr><th>Period</th><th>Gross</th><th>Net</th><th>Run status</th></tr></thead><tbody>{entries.map((row) => <tr key={row.id}><td>{new Date(row.period_start).toLocaleDateString()} – {new Date(row.period_end).toLocaleDateString()}</td><td>{row.gross}</td><td>{row.net}</td><td>{row.run_status}</td></tr>)}</tbody></table></div> : <Empty title="No payslip periods" text="Payroll history will appear after a payroll run is processed." />}</Panel>;
}
