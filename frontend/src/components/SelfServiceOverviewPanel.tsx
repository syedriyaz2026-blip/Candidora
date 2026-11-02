import { Empty, Panel, useQuery } from "../ui";

type Duty = { clocked_in: boolean; total_hours: number; records: { work_date: string; status: string; hours: number }[] };
type Finance = { gross_total: number; net_total: number; items: { period_end: string; gross: number; net: number; run_status: string }[] };

export function SelfServiceOverviewPanel({ visible }: { visible: boolean }) {
  const duty = useQuery<Duty>(visible ? "/people/self-service/duty-overview" : "");
  const finance = useQuery<Finance>(visible ? "/people/self-service/finance-overview" : "");
  if (!visible) return null;
  return <><Panel title="Duty overview" subtitle="Your recent local attendance and current clock status.">{duty.data ? <div className="metric-grid"><div className="metric-card"><span>Clock</span><strong>{duty.data.clocked_in ? "In" : "Out"}</strong></div><div className="metric-card"><span>Recent hours</span><strong>{duty.data.total_hours}</strong></div></div> : <Empty title="No duty data" text="Attendance data will appear here." />}</Panel><Panel title="Finance overview" subtitle="Your local payroll totals and recent payroll periods.">{finance.data ? <div className="metric-grid"><div className="metric-card"><span>Gross total</span><strong>{finance.data.gross_total}</strong></div><div className="metric-card"><span>Net total</span><strong>{finance.data.net_total}</strong></div></div> : <Empty title="No finance data" text="Payroll data will appear here after processing." />}</Panel></>;
}
