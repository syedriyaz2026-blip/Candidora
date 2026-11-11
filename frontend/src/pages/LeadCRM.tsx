import { useState } from "react";
import { date, dateTimeLocalToIso, hasAnyPermission, send, toDateTimeLocal, withQuery } from "../api";
import type { Row } from "../api";
import { Badge, Button, Empty, Field, LoadState, Modal, PageHeader, Panel, useAction, useApp, useQuery } from "../ui";

const statuses = ["NEW", "CONTACTED", "QUALIFIED", "PROPOSAL", "WON", "LOST", "NURTURE"];

function LeadDetails({ lead, close, refresh }: { lead: Row; close: () => void; refresh: () => void }) {
  const { user } = useApp();
  const canManage = hasAnyPermission(user, ["leads.manage"]);
  const detail = useQuery<Row>(`/admin/leads/${lead.id}`);
  const { act, busy } = useAction();
  const [status, setStatus] = useState(lead.status);
  const [assignee, setAssignee] = useState(lead.assigned_to_user_id || "");
  const [followUp, setFollowUp] = useState(toDateTimeLocal(lead.next_follow_up_at));
  const [entityType, setEntityType] = useState(lead.converted_entity_type || "ORGANIZATION");
  const [entityId, setEntityId] = useState(lead.converted_entity_id || "");
  const [note, setNote] = useState("");
  const [activityType, setActivityType] = useState("NOTE");
  const [activityNote, setActivityNote] = useState("");
  return <Modal title={`Enquiry: ${lead.name || lead.email}`} onClose={close} wide>
    <p>{lead.email} · {lead.company_name || lead.lead_type}</p>
    <p>{lead.message || "No message supplied."}</p>
    <p className="muted">Source: {lead.source || "Website"} · Interest: {lead.interested_in || "Not specified"}</p>
    <form onSubmit={event => { event.preventDefault(); void act(async () => {
      await send(`/admin/leads/${lead.id}`, {
        status, assigned_to_user_id: assignee.trim() || null, next_follow_up_at: dateTimeLocalToIso(followUp), note,
        ...(status === "WON" ? { converted_entity_type: entityType, converted_entity_id: entityId.trim() } : {}),
      }, "PATCH");
      setNote(""); detail.reload(); refresh();
    }, "Lead updated"); }}>
      <fieldset disabled={!canManage || busy} className="form-grid">
        <Field label="Pipeline status"><select value={status} onChange={event => setStatus(event.target.value)}>{statuses.map(value => <option key={value}>{value}</option>)}</select></Field>
        <Field label="Follow-up time"><input type="datetime-local" value={followUp} onChange={event => setFollowUp(event.target.value)} /></Field>
        <Field label="Assigned user ID"><input value={assignee} onChange={event => setAssignee(event.target.value)} placeholder="Leave blank to unassign" /></Field>
        <Button type="button" variant="secondary" onClick={() => setAssignee(user.id)}>Assign to me</Button>
        {status === "WON" && <><Field label="Converted record type"><select value={entityType} onChange={event => setEntityType(event.target.value)}>{["ORGANIZATION", "AGENCY", "USER"].map(value => <option key={value}>{value}</option>)}</select></Field><Field label="Existing converted record ID"><input required value={entityId} onChange={event => setEntityId(event.target.value)} /></Field></>}
        <Field label="Update note" full><textarea maxLength={3000} value={note} onChange={event => setNote(event.target.value)} /></Field>
      </fieldset>
      {canManage && <Button type="submit" busy={busy}>Save lead</Button>}
    </form>
    <Panel title="Communication history">
      <LoadState loading={detail.loading} error={detail.error} retry={detail.reload}>
        {(detail.data?.activities || []).map((activity: Row) => <article className="panel" key={activity.id}><Badge>{activity.activity_type}</Badge><p>{activity.note}</p><small>{date(activity.occurred_at, true)}</small></article>)}
        {!detail.data?.activities?.length && <p className="muted">No activity recorded.</p>}
      </LoadState>
      {canManage && <form onSubmit={event => { event.preventDefault(); void act(async () => {
        await send(`/admin/leads/${lead.id}/activities`, { activity_type: activityType, note: activityNote });
        setActivityNote(""); detail.reload(); refresh();
      }, "Activity recorded"); }}>
        <Field label="Activity type"><select value={activityType} onChange={event => setActivityType(event.target.value)}>{["NOTE", "CALL", "EMAIL", "MEETING", "FOLLOW_UP"].map(value => <option key={value}>{value}</option>)}</select></Field>
        <Field label="Activity details"><textarea required maxLength={3000} value={activityNote} onChange={event => setActivityNote(event.target.value)} /></Field>
        <Button type="submit" busy={busy}>Record activity</Button>
      </form>}
    </Panel>
  </Modal>;
}

export function LeadCRM() {
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const [leadType, setLeadType] = useState("");
  const [page, setPage] = useState(1);
  const [selected, setSelected] = useState<Row | null>(null);
  const leads = useQuery<{ items: Row[]; total: number }>(withQuery("/admin/leads", { search, status, lead_type: leadType, page, page_size: 25 }));
  const summary = useQuery<Row>("/admin/leads/summary");
  const refresh = () => { leads.reload(); summary.reload(); };
  return <>
    <PageHeader title="Business enquiries" description="Follow each website enquiry through assignment, conversations, follow-up, and customer conversion."><Button variant="secondary" onClick={refresh}>Refresh</Button></PageHeader>
    <LoadState loading={summary.loading} error={summary.error} retry={summary.reload}>
      <div className="stat-grid">{[["Total enquiries", summary.data?.total], ["Unassigned", summary.data?.unassigned], ["Follow-ups due", summary.data?.follow_ups_due]].map(([label, count]) => <div className="stat-card" key={String(label)}><span>{label}</span><strong>{count ?? 0}</strong></div>)}</div>
    </LoadState>
    <Panel title="Lead pipeline">
      <div className="form-grid">
        <Field label="Search leads"><input value={search} onChange={event => { setSearch(event.target.value); setPage(1); }} /></Field>
        <Field label="Status filter"><select value={status} onChange={event => { setStatus(event.target.value); setPage(1); }}><option value="">All statuses</option>{statuses.map(value => <option key={value}>{value}</option>)}</select></Field>
        <Field label="Customer type"><select value={leadType} onChange={event => { setLeadType(event.target.value); setPage(1); }}><option value="">All types</option>{["CANDIDATE", "COMPANY", "AGENCY", "HR", "PAYROLL", "COMPLIANCE", "GENERAL"].map(value => <option key={value}>{value}</option>)}</select></Field>
      </div>
      <LoadState loading={leads.loading} error={leads.error} retry={leads.reload}>
        {leads.data?.items.length ? <div className="table-wrap"><table><thead><tr><th>Contact</th><th>Type</th><th>Interest</th><th>Status</th><th>Follow-up</th><th>Actions</th></tr></thead><tbody>{leads.data.items.map(lead => <tr key={lead.id}><td>{lead.name || lead.email}<small className="muted"> {lead.company_name}</small></td><td>{lead.lead_type}</td><td>{lead.interested_in}</td><td><Badge>{lead.status}</Badge></td><td>{date(lead.next_follow_up_at, true)}</td><td><Button variant="ghost" onClick={() => setSelected(lead)}>Open enquiry</Button></td></tr>)}</tbody></table></div> : <Empty title="No enquiries found" text="Change your filters or wait for a new website enquiry." />}
        <div className="inline-actions"><Button variant="secondary" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</Button><span>Page {page} · {leads.data?.total || 0} enquiries</span><Button variant="secondary" disabled={page * 25 >= (leads.data?.total || 0)} onClick={() => setPage(page + 1)}>Next</Button></div>
      </LoadState>
    </Panel>
    {selected && <LeadDetails key={selected.id} lead={selected} close={() => setSelected(null)} refresh={refresh} />}
  </>;
}
