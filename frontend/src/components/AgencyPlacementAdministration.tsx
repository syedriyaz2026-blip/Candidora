import { useState } from "react";
import { dateTimeLocalToIso, send, toDateTimeLocal } from "../api";
import type { Row } from "../api";
import { Badge, Button, Empty, Field, Panel, useAction } from "../ui";

export function AgencyPlacementAdministration({ placements, membershipRole, onRefresh }: { placements: Row[]; membershipRole: string; onRefresh: () => void }) {
  const [id, setId] = useState("");
  const [note, setNote] = useState("");
  const [tax, setTax] = useState("0");
  const [due, setDue] = useState("");
  const [invoiceNotes, setInvoiceNotes] = useState("");
  const { act, busy } = useAction();
  const placement = placements.find((row) => row.id === id);
  const finance = ["OWNER", "MANAGER", "FINANCE"].includes(membershipRole);
  const canManage = finance || membershipRole === "RECRUITER";
  const terminal = placement && ["PLACEMENT_CLOSED", "CREDITED"].includes(placement.status);
  const action = (value: string) => act(async () => {
    await send(`/agency/placements/${id}/update`, { action: value, note }); setNote(""); onRefresh();
  }, "Placement decision recorded");
  if (!canManage) return null;
  return <Panel title="Placement administration" subtitle="Manage agency handover and replacement obligations, then prepare a local invoice for the agreed fee.">
    {finance && <Button variant="secondary" busy={busy} onClick={() => act(async () => { await send("/agency/placements/reconcile-replacements", undefined, "POST"); onRefresh(); }, "Replacement periods reconciled")}>Reconcile expired replacements</Button>}
    <Field label="Placement to manage"><select value={id} onChange={(e) => { setId(e.target.value); setNote(""); setTax("0"); setDue(""); setInvoiceNotes(""); }}><option value="">Select placement</option>{placements.map((row) => <option key={row.id} value={row.id}>{row.submission?.candidate?.name || row.candidate_user_id} · {row.submission?.job?.title || row.job_id}</option>)}</select></Field>
    {placement ? <>
      <p><Badge>{placement.status}</Badge> Fee: {placement.fee_currency} {placement.fee_amount ?? "Pending"} · <Badge>{placement.fee_status}</Badge> · Invoice: <Badge>{placement.invoice_status}</Badge></p>
      <Field label="Placement administration note"><textarea value={note} maxLength={4000} onChange={(e) => setNote(e.target.value)} /></Field>
      <div className="inline-actions">
        {!terminal && !placement.handover_checklist?.agency_ready && <Button busy={busy} disabled={!note.trim()} onClick={() => action("MARK_HANDOVER_READY")}>Mark handover ready</Button>}
        {!terminal && placement.handover_checklist?.agency_ready && !placement.handover_checklist?.agency_confirmed && <Button busy={busy} disabled={!note.trim()} onClick={() => action("CONFIRM_HANDOVER")}>Confirm agency handover</Button>}
        {finance && !terminal && <Button variant="secondary" busy={busy} disabled={!note.trim() || !placement.replacement_period_end || new Date(toDateTimeLocal(placement.replacement_period_end)).getTime() > Date.now()} onClick={() => action("CLOSE_REPLACEMENT")}>Close replacement period</Button>}
        {finance && !terminal && placement.fee_amount != null && placement.fee_status !== "CREDITED" && <Button variant="secondary" busy={busy} disabled={!note.trim()} onClick={() => action("CREDIT")}>Credit placement fee</Button>}
        {!terminal && placement.dispute_status !== "OPEN" && <Button variant="ghost" busy={busy} disabled={!note.trim()} onClick={() => action("DISPUTE")}>Open placement dispute</Button>}
        {finance && !terminal && ["DRAFT", "READY"].includes(placement.invoice_status) && ["ELIGIBLE", "CALCULATED"].includes(placement.fee_status) && <Button busy={busy} disabled={!note.trim()} onClick={() => action("MARK_INVOICE_READY")}>Mark invoice ready</Button>}
      </div>
      <small>A placement credit records the fee decision. Use the invoice's credit action to record any corresponding invoice credit.</small>
      {placement.replacement_period_end && <p>Replacement period ends: {new Date(toDateTimeLocal(placement.replacement_period_end)).toLocaleString()}</p>}
      {finance && placement.invoice_status === "NOT_INVOICED" && placement.fee_amount != null && ["ELIGIBLE", "CALCULATED"].includes(placement.fee_status) && <form className="form-grid compact-grid" onSubmit={(event) => { event.preventDefault(); act(async () => {
        await send(`/agency/placements/${id}/invoice`, { tax_rate: Number(tax), due_date: dateTimeLocalToIso(due), notes: invoiceNotes }); setTax("0"); setDue(""); setInvoiceNotes(""); onRefresh();
      }, "Invoice draft created"); }}>
        <Field label="Invoice tax percentage"><input required type="number" min="0" max="100" step="0.01" value={tax} onChange={(e) => setTax(e.target.value)} /></Field>
        <Field label="Invoice due date" hint="Leave blank to use the contract's payment terms"><input type="datetime-local" value={due} onChange={(e) => setDue(e.target.value)} /></Field>
        <Field label="Invoice preparation notes"><textarea maxLength={4000} value={invoiceNotes} onChange={(e) => setInvoiceNotes(e.target.value)} /></Field>
        <p>Total: {placement.fee_currency} {(Number(placement.fee_amount) * (1 + Number(tax || 0) / 100)).toFixed(2)}</p>
        <Button type="submit" busy={busy}>Create placement invoice</Button>
      </form>}
    </> : <Empty title="Select a placement" text="Company-confirmed placements appear here with their contract-derived fees." />}
  </Panel>;
}
