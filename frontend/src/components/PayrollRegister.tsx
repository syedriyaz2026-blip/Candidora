import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";
import { send } from "../api";
import type { Row } from "../api";

type Payroll = { items: Row[] };

export function PayrollRegister({ visible }: { visible: boolean }) {
  const runs = useQuery<Payroll>(visible ? "/people/payroll/runs" : "");
  const runId = runs.data?.items?.[0]?.id || "";
  const register = useQuery<{ items: Row[] }>(runId ? `/people/payroll/runs/${runId}/entries` : "");
  const { act } = useAction();
  const run = runs.data?.items?.[0];
  if (!visible) return null;
  return <><Panel title="Payroll controls" subtitle="Payroll follows the controlled lifecycle: calculate, approve or reject, then mark approved runs as paid."><div className="inline-actions"><Badge>{run?.status || "NO RUN"}</Badge>{run?.status === "DRAFT" && <Button onClick={() => act(async () => { await send(`/people/payroll/runs/${run.id}/calculate`); runs.reload(); register.reload(); }, "Payroll calculated")}>Calculate</Button>}{run?.status === "CALCULATED" && <><Button onClick={() => act(async () => { await send(`/people/payroll/runs/${run.id}/decision`, { decision: "APPROVED", note: "Approved from payroll controls" }); runs.reload(); register.reload(); }, "Payroll approved")}>Approve</Button><Button variant="ghost" onClick={() => act(async () => { await send(`/people/payroll/runs/${run.id}/decision`, { decision: "REJECTED", note: "Rejected from payroll controls" }); runs.reload(); register.reload(); }, "Payroll rejected")}>Reject</Button></>}{run?.status === "APPROVED" && <Button onClick={() => act(async () => { await send(`/people/payroll/runs/${run.id}/decision`, { decision: "PAID", note: "Payment confirmed from payroll controls" }); runs.reload(); register.reload(); }, "Payroll marked paid")}>Mark paid</Button>}</div></Panel><Panel title="Employee payroll register" subtitle="The latest payroll run is shown employee by employee with gross, earnings, deductions, net, and payment status.">
    {register.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Employee</th><th>Earnings</th><th>Deductions</th><th>Gross</th><th>Net</th><th>Status</th></tr></thead><tbody>{register.data.items.map((row) => <tr key={row.id}><td>{row.employee_number}</td><td>{Object.entries(row.earnings || {}).map(([key, value]) => `${key}: ${value}`).join(" · ") || "—"}</td><td>{Object.entries(row.deductions || {}).map(([key, value]) => `${key}: ${value}`).join(" · ") || "—"}</td><td>{row.gross}</td><td>{row.net}</td><td><Badge>{row.status}</Badge></td></tr>)}</tbody></table></div> : <Empty title="No payroll register yet" text="Calculate a payroll run to see employee-level entries here." />}
  </Panel></>;
}
