import { useState } from "react";
import { send } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";
import type { Row } from "../api";

export function EmployeeConfirmationPanel({ visible }: { visible: boolean }) {
  const employees = useQuery<{ items: Row[] }>(visible ? "/people/employees" : "");
  const [employeeId, setEmployeeId] = useState("");
  const [rating, setRating] = useState("4");
  const [recommendation, setRecommendation] = useState("CONFIRM");
  const [note, setNote] = useState("");
  const { act } = useAction();
  const report = useQuery<{ total_employees: number; decisions: Record<string, number>; letters_released: number }>(visible ? "/people/confirmation/report" : "");
  if (!visible) return null;
  const onboarding = (employees.data?.items || []).filter((row) => row.status === "ONBOARDING");
  return <Panel title="Employee confirmation" subtitle="Submit an onboarding evaluation for independent HR approval.">
    {onboarding.length ? <>
      <form className="inline-actions" onSubmit={(event) => { event.preventDefault(); act(async () => { await send(`/people/employees/${employeeId}/confirmation/submit`, { recommendation, rating: recommendation === "CONFIRM" ? Number(rating) : null, note, strengths: "", improvement_areas: "" }); setNote(""); employees.reload(); }, "Confirmation submitted for approval"); }}>
        <select required aria-label="Employee confirmation employee" value={employeeId} onChange={(event) => setEmployeeId(event.target.value)}><option value="">Select onboarding employee</option>{onboarding.map((row) => <option key={row.id} value={row.id}>{row.employee_number}</option>)}</select>
        <select aria-label="Confirmation recommendation" value={recommendation} onChange={(event) => setRecommendation(event.target.value)}><option value="CONFIRM">Confirm</option><option value="EXTEND">Extend probation</option><option value="DO_NOT_CONFIRM">Do not confirm</option></select>
        <input aria-label="Confirmation rating" type="number" min="0" max="5" step="0.1" value={rating} onChange={(event) => setRating(event.target.value)} disabled={recommendation !== "CONFIRM"} />
        <input aria-label="Confirmation note" placeholder="Evaluation note" value={note} onChange={(event) => setNote(event.target.value)} />
        <Button type="submit">Submit for approval</Button>
      </form>
      <div className="list-row"><span>Employees awaiting confirmation</span><Badge>{onboarding.length}</Badge></div>{report.data && <div className="list-row"><span>Decision summary</span><Badge>{Object.entries(report.data.decisions).map(([key, value]) => `${key}: ${value}`).join(" · ")} · Letters: {report.data.letters_released}</Badge></div>}{employees.data?.items?.filter((row) => row.confirmation_decision === "CONFIRM").map((row) => <div className="list-row" key={`letter-${row.id}`}><span>{row.employee_number} · Confirmation letter</span><Button onClick={() => act(async () => { await send(`/people/employees/${row.id}/confirmation/letters/release`, { letter_type: "CONFIRMATION", note: "Released from HR command center" }); employees.reload(); report.reload(); }, "Confirmation letter released")}>Release letter</Button></div>)}
    </> : <Empty title="No onboarding employees" text="Employees will appear here after onboarding records are created." />}
  </Panel>;
}
