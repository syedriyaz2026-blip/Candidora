import { useEffect, useState } from "react";
import { dateTimeLocalToIso, send } from "../api";
import type { Row } from "../api";
import { Badge, Button, Field, Panel, useAction } from "../ui";

const split = (value: string) => value.split(",").map((item) => item.trim()).filter(Boolean);

export function AgencyContractCreate({ onRefresh }: { onRefresh: () => void }) {
  const initial = { client_organization_id: "", title: "", contract_type: "contingency", start_date: "", end_date: "", contract_number: "", fee_type: "PERCENTAGE", fee_percentage: "", fixed_placement_fee: "", currency: "INR", value: "", payment_terms: "30 days", replacement_period_days: "90", candidate_ownership_days: "180", submission_limit: "", terms: "", confidentiality_terms: "", data_processing_terms: "", covered_industries: "", covered_locations: "", covered_job_types: "" };
  const [form, setForm] = useState(initial);
  const { act, busy } = useAction();
  const edit = (key: keyof typeof form, value: string) => setForm((current) => ({ ...current, [key]: value }));
  return <Panel title="Create client contract" subtitle="Create an agency draft for company approval. Use the organization identifier supplied by your client.">
    <form className="form-grid compact-grid" onSubmit={(event) => { event.preventDefault(); act(async () => {
      const start = dateTimeLocalToIso(form.start_date), end = dateTimeLocalToIso(form.end_date);
      if (!start || (end && end <= start)) throw new Error("The contract end must be after its start.");
      await send("/agency/client-contracts", {
        ...form, start_date: start, end_date: end,
        value: form.value === "" ? null : Number(form.value),
        fee_percentage: form.fee_type === "PERCENTAGE" ? Number(form.fee_percentage) : null,
        fixed_placement_fee: ["FIXED", "RETAINER"].includes(form.fee_type) ? Number(form.fixed_placement_fee) : null,
        replacement_period_days: Number(form.replacement_period_days), candidate_ownership_days: Number(form.candidate_ownership_days),
        submission_limit: form.submission_limit === "" ? null : Number(form.submission_limit),
        covered_industries: split(form.covered_industries), covered_locations: split(form.covered_locations), covered_job_types: split(form.covered_job_types),
      }); setForm(initial); onRefresh();
    }, "Client contract draft created"); }}>
      <Field label="Client organization ID"><input required value={form.client_organization_id} onChange={(e) => edit("client_organization_id", e.target.value)} /></Field>
      <Field label="New contract title"><input required minLength={2} maxLength={200} value={form.title} onChange={(e) => edit("title", e.target.value)} /></Field>
      <Field label="Contract number"><input maxLength={80} value={form.contract_number} onChange={(e) => edit("contract_number", e.target.value)} /></Field>
      <Field label="Contract type"><select value={form.contract_type} onChange={(e) => edit("contract_type", e.target.value)}>{["contingency", "retainer", "exclusive", "non_exclusive"].map((value) => <option key={value} value={value}>{value.replaceAll("_", " ")}</option>)}</select></Field>
      <Field label="Contract starts"><input required type="datetime-local" value={form.start_date} onChange={(e) => edit("start_date", e.target.value)} /></Field>
      <Field label="Contract ends"><input type="datetime-local" min={form.start_date} value={form.end_date} onChange={(e) => edit("end_date", e.target.value)} /></Field>
      <Field label="Contract fee type"><select value={form.fee_type} onChange={(e) => edit("fee_type", e.target.value)}>{["PERCENTAGE", "FIXED", "RETAINER", "NONE"].map((value) => <option key={value}>{value}</option>)}</select></Field>
      {form.fee_type === "PERCENTAGE" && <Field label="Placement fee percentage"><input required type="number" min="0" max="100" step="0.01" value={form.fee_percentage} onChange={(e) => edit("fee_percentage", e.target.value)} /></Field>}
      {["FIXED", "RETAINER"].includes(form.fee_type) && <Field label="Fixed placement fee"><input required type="number" min="0" step="0.01" value={form.fixed_placement_fee} onChange={(e) => edit("fixed_placement_fee", e.target.value)} /></Field>}
      <Field label="Contract currency"><input required pattern="[A-Z]{3}" maxLength={3} value={form.currency} onChange={(e) => edit("currency", e.target.value.toUpperCase())} /></Field>
      <Field label="Contract value"><input type="number" min="0" step="0.01" value={form.value} onChange={(e) => edit("value", e.target.value)} /></Field>
      <Field label="Contract payment terms"><input required maxLength={120} value={form.payment_terms} onChange={(e) => edit("payment_terms", e.target.value)} /></Field>
      <Field label="Replacement period days"><input required type="number" min="0" max="3650" value={form.replacement_period_days} onChange={(e) => edit("replacement_period_days", e.target.value)} /></Field>
      <Field label="Candidate ownership days"><input required type="number" min="0" max="3650" value={form.candidate_ownership_days} onChange={(e) => edit("candidate_ownership_days", e.target.value)} /></Field>
      <Field label="Contract submission limit"><input type="number" min="1" max="100000" value={form.submission_limit} onChange={(e) => edit("submission_limit", e.target.value)} /></Field>
      {(["covered_industries", "covered_locations", "covered_job_types"] as const).map((key) => <Field key={key} label={key.replaceAll("_", " ")} hint="Comma-separated"><input value={form[key]} onChange={(e) => edit(key, e.target.value)} /></Field>)}
      {(["terms", "confidentiality_terms", "data_processing_terms"] as const).map((key) => <Field key={key} label={`Contract ${key.replaceAll("_", " ")}`}><textarea maxLength={20000} value={form[key]} onChange={(e) => edit(key, e.target.value)} /></Field>)}
      <Button type="submit" busy={busy}>Create contract draft</Button>
    </form>
  </Panel>;
}

export function AgencyMemberEditor({ member, ownerUserId, onRefresh }: { member: Row; ownerUserId: string; onRefresh: () => void }) {
  const [role, setRole] = useState(member.role);
  const [active, setActive] = useState(Boolean(member.active));
  const [scope, setScope] = useState(member.scope_type || "AGENCY");
  const [ids, setIds] = useState((member.scope_ids || []).join(", "));
  const { act, busy } = useAction();
  const owner = member.user_id === ownerUserId;
  useEffect(() => { setRole(member.role); setActive(Boolean(member.active)); setScope(member.scope_type || "AGENCY"); setIds((member.scope_ids || []).join(", ")); }, [member]);
  return <form className="form-grid compact-grid" onSubmit={(event) => { event.preventDefault(); act(async () => {
    await send(`/agency/members/${member.id}`, { role, active, scope_type: scope, scope_ids: scope === "AGENCY" ? [] : split(ids) }, "PUT"); onRefresh();
  }, "Agency member updated"); }}>
    <Field label={`Member role ${member.id}`}><select disabled={owner} value={role} onChange={(e) => setRole(e.target.value)}>{["OWNER", "MANAGER", "RECRUITER", "SOURCER", "FINANCE"].map((value) => <option key={value}>{value}</option>)}</select></Field>
    <label className="check-field"><input aria-label={`Member active ${member.id}`} type="checkbox" disabled={owner} checked={active} onChange={(e) => setActive(e.target.checked)} />Active member</label>
    <Field label={`Member scope ${member.id}`}><select value={scope} onChange={(e) => setScope(e.target.value)}>{["AGENCY", "CLIENT", "JOB", "ASSIGNED"].map((value) => <option key={value}>{value}</option>)}</select></Field>
    {scope !== "AGENCY" && <Field label={`Member scope IDs ${member.id}`} hint="Comma-separated client, job, or assignment identifiers"><input required value={ids} onChange={(e) => setIds(e.target.value)} /></Field>}
    {owner && <small>The agency owner must remain an active owner.</small>}
    <Button type="submit" busy={busy}>Save member {member.user?.name || member.id}</Button>
  </form>;
}

export function AgencyAssignmentDecision({ assignment, onRefresh }: { assignment: Row; onRefresh: () => void }) {
  const [note, setNote] = useState("");
  const { act, busy } = useAction();
  const decide = (decision: string) => act(async () => {
    await send(`/agency/assignments/${assignment.id}/decision`, { decision, note }); setNote(""); onRefresh();
  }, "Recruiter assignment updated");
  if (!["PENDING", "APPROVED"].includes(assignment.status)) return <Badge>{assignment.status}</Badge>;
  return <div className="review-controls">
    <input aria-label={`Assignment decision note ${assignment.id}`} placeholder="Decision reason" value={note} onChange={(e) => setNote(e.target.value)} />
    {assignment.status === "PENDING" && <div className="inline-actions"><Button busy={busy} disabled={!note.trim()} onClick={() => decide("APPROVE")}>Approve assignment</Button><Button busy={busy} variant="secondary" disabled={!note.trim()} onClick={() => decide("REJECT")}>Reject assignment</Button></div>}
    {assignment.status === "APPROVED" && <Button busy={busy} variant="ghost" disabled={!note.trim()} onClick={() => decide("REVOKE")}>Revoke assignment</Button>}
  </div>;
}
