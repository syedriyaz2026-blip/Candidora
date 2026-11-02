import { Empty, Panel, Button, useQuery } from "../ui";
import type { Row } from "../api";

export function SelfServicePayslipHistory({ visible }: { visible: boolean }) {
  const self = useQuery<{ payroll_entries: Row[] }>(visible ? "/people/self-service" : "");
  const years = useQuery<{ items: number[] }>(visible ? "/people/self-service/payslips/financial-years" : "");
  if (!visible) return null;
  const entries = self.data?.payroll_entries || [];
  return <Panel title="Payslip periods" subtitle="Each payroll entry is linked to its payroll period and run status."><div className="inline-actions"><Button onClick={() => window.open("/api/people/self-service/payslips/export", "_blank")}>Export payslips CSV</Button>{years.data?.items.length ? <span className="muted">Years: {years.data.items.join(", ")}</span> : null}</div>{entries.length ? <div className="table-wrap"><table><thead><tr><th>Period</th><th>Gross</th><th>Net</th><th>Run status</th></tr></thead><tbody>{entries.map((row) => <tr key={row.id}><td>{new Date(row.period_start).toLocaleDateString()} – {new Date(row.period_end).toLocaleDateString()}</td><td>{row.gross}</td><td>{row.net}</td><td>{row.run_status}</td></tr>)}</tbody></table></div> : <Empty title="No payslip periods" text="Payroll history will appear after a payroll run is processed." />}</Panel>;
}
