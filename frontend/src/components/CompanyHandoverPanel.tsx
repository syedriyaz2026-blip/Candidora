import { useState } from "react";
import { dateTimeLocalToIso, send } from "../api";
import type { Row } from "../api";
import { Badge, Button, Empty, Field, Panel, useAction, useApp } from "../ui";

export function CompanyHandoverPanel({ applications, onRefresh }: { applications: Row[]; onRefresh: () => void }) {
  const [applicationId, setApplicationId] = useState("");
  const [joining, setJoining] = useState("");
  const [note, setNote] = useState("");
  const [employeeNumber, setEmployeeNumber] = useState("");
  const [score, setScore] = useState("");
  const { user } = useApp();
  const { act, busy } = useAction();
  const row = applications.find((item) => item.id === applicationId);
  const placement = row?.placement;
  const record = (action: string) => act(async () => {
    await send(`/company/applications/${row!.id}/placement`, { action, joining_date: dateTimeLocalToIso(joining), note }); onRefresh();
  }, "Placement record updated");
  return <Panel title="Placement and employee handover" subtitle="Record agency placement milestones and start employee onboarding from an accepted offer.">
    <Field label="Handover application"><select value={applicationId} onChange={(event) => { setApplicationId(event.target.value); setJoining(""); setNote(""); setEmployeeNumber(""); setScore(""); }}>
      <option value="">Select application</option>{applications.map((item) => <option key={item.id} value={item.id}>{item.candidate_name || item.candidate_user_id} · {item.job_title || item.job_id}</option>)}
    </select></Field>
    {row ? <div className="form-grid compact-grid">
      <p><Badge>{row.status}</Badge> {placement && <Badge>{placement.status}</Badge>} {row.submission && <Badge>{row.submission.handover_state}</Badge>}</p>
      <Field label="Joining date and time"><input type="datetime-local" value={joining} onChange={(event) => setJoining(event.target.value)} /></Field>
      <Field label="Handover note"><textarea value={note} onChange={(event) => setNote(event.target.value)} /></Field>
      {row.submission && <>
        <div className="inline-actions">
          {!placement && <Button busy={busy} disabled={!dateTimeLocalToIso(joining)} onClick={() => record("JOINING_CONFIRMED")}>Confirm joining</Button>}
          {(!placement || placement.status === "JOINING_CONFIRMED") && <Button busy={busy} disabled={!placement && !dateTimeLocalToIso(joining)} onClick={() => record("PLACEMENT_CONFIRMED")}>Confirm placement</Button>}
          {placement?.placement_confirmed_at && !placement.handover_checklist?.company_handover_confirmed && <Button busy={busy} onClick={() => record("HANDOVER_COMPLETE")}>Complete company handover</Button>}
          {placement && placement.dispute_status !== "OPEN" && <Button busy={busy} variant="ghost" disabled={!note.trim()} onClick={() => record("DISPUTE")}>Record placement dispute</Button>}
        </div>
        <p>Placement fee: {placement?.fee_amount == null ? "Pending calculation" : `${placement.fee_currency} ${placement.fee_amount}`} · Invoice: {placement?.invoice_status || "Not invoiced"}</p>
        <Field label="Agency submission quality score"><input type="number" min="0" max="100" value={score} onChange={(event) => setScore(event.target.value)} /></Field>
        <Button busy={busy} disabled={score === "" || Number(score) < 0 || Number(score) > 100} onClick={() => act(async () => {
          await send(`/company/applications/${row.id}/agency-scorecard`, { score: Number(score), feedback: note }); setScore("");
        }, "Agency scorecard recorded")}>Save agency scorecard</Button>
      </>}
      {row.employee_id ? <p>Employee record created. <a href="/people">Open employee HR</a></p> : row.offer?.status === "ACCEPTED" && row.status === "OFFER_ACCEPTED" && user.permissions?.includes("employees.manage") ? <>
        <Field label="Employee number"><input maxLength={40} value={employeeNumber} onChange={(event) => setEmployeeNumber(event.target.value)} /></Field>
        <Button busy={busy} disabled={!employeeNumber.trim()} onClick={() => act(async () => {
          await send(`/people/offers/${row.offer.id}/convert-to-employee`, { user_id: row.candidate_user_id, employee_number: employeeNumber, joined_at: dateTimeLocalToIso(joining) }); onRefresh();
        }, "Employee onboarding started")}>Start employee onboarding</Button>
      </> : <p>Employee onboarding requires an accepted offer and employee management permission.</p>}
    </div> : <Empty title="Select an application" text="Review its offer, placement and handover status before recording a milestone." />}
  </Panel>;
}
