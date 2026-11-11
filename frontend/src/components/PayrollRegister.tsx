import { useState } from "react";
import { send } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";
import type { Row } from "../api";
import { hrPayrollApi, hrPayrollPaths } from "../hr/api";

export function PayrollRegister({ visible }: { visible: boolean }) {
  const runs = useQuery<{ items: Row[] }>(visible ? hrPayrollPaths.runs : "");
  const [selectedRunId, setSelectedRunId] = useState("");
  const [note, setNote] = useState("");
  const runId = selectedRunId || runs.data?.items?.[0]?.id || "";
  const register = useQuery<{ items: Row[] }>(visible && runId ? hrPayrollPaths.entries(runId) : "");
  const { act, busy } = useAction();
  const run = runs.data?.items?.find((item) => item.id === runId);
  if (!visible) return null;
  const refresh = () => { runs.reload(); register.reload(); };
  const decide = (decision: "APPROVED" | "REJECTED" | "PAID") => act(async () => {
    if ((decision === "REJECTED" || decision === "PAID") && !note.trim()) throw new Error(decision === "PAID" ? "Enter the payment evidence reference before recording payment" : "Enter a rejection reason");
    await hrPayrollApi.decide(runId, decision, note.trim()); refresh(); setNote("");
  }, decision === "PAID" ? "Payment status recorded locally" : `Payroll ${decision.toLowerCase()}`);
  return <>
    <Panel title="Payroll controls" subtitle="Calculate and review payroll, correct rejected runs, and record payment references. Payment recording is a local attestation; it does not execute or verify a bank transfer." action={<Button variant="ghost" onClick={refresh}>Refresh payroll</Button>}>
      {runs.error && <p role="alert">{runs.error}</p>}
      <div className="inline-actions">
        <select aria-label="Payroll period" value={runId} onChange={(event) => { setSelectedRunId(event.target.value); setNote(""); }}><option value="">Select payroll period</option>{(runs.data?.items || []).map((item) => <option key={item.id} value={item.id}>{new Date(item.period_start).toLocaleDateString()} – {new Date(item.period_end).toLocaleDateString()} · {item.status}</option>)}</select>
        <Badge>{run?.status || "NO RUN"}</Badge>
        {run && <Button variant="secondary" onClick={() => window.open(hrPayrollPaths.export(run.id), "_blank")}>Export CSV</Button>}
        {run && ["DRAFT", "REJECTED", "REOPENED", "CALCULATED"].includes(run.status) && <Button busy={busy} onClick={() => act(async () => { await hrPayrollApi.calculate(run.id); refresh(); }, "Payroll calculated")}>{run.status === "DRAFT" ? "Calculate" : "Recalculate"}</Button>}
      </div>
      {run && ["CALCULATED", "APPROVED", "REJECTED"].includes(run.status) && <div className="inline-actions">
        <input aria-label="Payroll decision note or payment reference" placeholder="Review note, rejection reason, or payment evidence reference" value={note} onChange={(e) => setNote(e.target.value)} />
        {run.status === "CALCULATED" && <><Button busy={busy} onClick={() => decide("APPROVED")}>Approve</Button><Button busy={busy} variant="ghost" onClick={() => decide("REJECTED")}>Reject</Button></>}
        {run.status === "APPROVED" && <Button busy={busy} onClick={() => decide("PAID")}>Record payment</Button>}
        {["APPROVED", "REJECTED"].includes(run.status) && <Button variant="ghost" busy={busy} onClick={() => act(async () => { if (note.trim().length < 5) throw new Error("Enter a reopen reason of at least five characters"); await send(`/people/payroll/runs/${run.id}/reopen`, { note: note.trim() }); refresh(); setNote(""); }, "Payroll reopened")}>Reopen for correction</Button>}
      </div>}
    </Panel>
    <Panel title="Employee payroll register" subtitle="Earnings, deductions, gross and net for the selected run. The run status is shown separately from each entry status.">
      {register.error && <p role="alert">{register.error}</p>}
      {register.loading ? <p role="status">Loading payroll entries…</p> : register.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Employee</th><th>Earnings</th><th>Deductions</th><th>Gross</th><th>Net</th><th>Entry status</th></tr></thead><tbody>{register.data.items.map((row) => <tr key={row.id}><td>{row.employee_number}</td><td>{Object.entries(row.earnings || {}).map(([key, value]) => `${key}: ${value}`).join(" · ") || "—"}</td><td>{Object.entries(row.deductions || {}).map(([key, value]) => `${key}: ${value}`).join(" · ") || "—"}</td><td>{row.gross}</td><td>{row.net}</td><td><Badge>{row.status}</Badge></td></tr>)}</tbody></table></div> : !register.error && <Empty title="No payroll register yet" text="Calculate a payroll run to see employee-level entries here." />}
    </Panel>
  </>;
}
