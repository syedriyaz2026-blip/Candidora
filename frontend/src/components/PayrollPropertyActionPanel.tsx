import { useState } from "react";
import { send } from "../api";
import { Button, Panel, useAction, useQuery } from "../ui";

type Run = { id: string; period_start: string; period_end: string; status: string };
const actions = ["LOCK_PAYROLL", "RELEASE_INCOME_TAX", "RELEASE_PAYROLL", "LOCK_HR_INPUTS", "LOCK_CLAIM", "LOCK_REIMBURSEMENT_PAYROLL"];

export function PayrollPropertyActionPanel({ visible }: { visible: boolean }) {
  const runs = useQuery<{ items: Run[] }>(visible ? "/people/payroll/runs" : "");
  const { act } = useAction();
  const [runId, setRunId] = useState("");
  const [action, setAction] = useState(actions[0]);
  if (!visible) return null;
  return <Panel title="Payroll property controls" subtitle="Apply local payroll locks and release markers to a payroll run."><div className="inline-actions"><select aria-label="Payroll property run" value={runId} onChange={(event) => setRunId(event.target.value)}><option value="">Select payroll run</option>{(runs.data?.items || []).map((run) => <option key={run.id} value={run.id}>{new Date(run.period_start).toLocaleDateString()} – {run.status}</option>)}</select><select aria-label="Payroll property action" value={action} onChange={(event) => setAction(event.target.value)}>{actions.map((item) => <option key={item}>{item}</option>)}</select><Button disabled={!runId} onClick={() => act(async () => { await send(`/people/payroll/runs/${runId}/property-action`, { action_type: action }); }, "Payroll property updated")}>Apply</Button></div></Panel>;
}
