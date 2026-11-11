import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { date, hasAnyPermission, isSuperAdmin, send } from "../api";
import type { Row } from "../api";
import { Badge, Button, Field, LoadState, PageHeader, Panel, useAction, useApp, useQuery } from "../ui";

type RecordKind = "users" | "organizations" | "agencies";

export function AdminRecordDetails({ kind }: { kind: RecordKind }) {
  const { id } = useParams();
  const { user } = useApp();
  const query = useQuery<Row>(id ? `/admin/${kind}/${encodeURIComponent(id)}` : "");
  const [form, setForm] = useState<Record<string, any>>({});
  const { act, busy } = useAction();
  const canUpdate = hasAnyPermission(user, [kind === "agencies" ? "agencies.verify" : `${kind}.update`]);
  useEffect(() => { if (query.data) setForm({ ...query.data }); }, [query.data]);
  const field = (key: string, label: string, type = "text", required = false) => <Field label={label}><input type={type} required={required} maxLength={key === "name" ? 160 : undefined} value={form[key] || ""} onChange={event => setForm(previous => ({ ...previous, [key]: event.target.value }))} /></Field>;
  const title = kind === "users" ? "User account" : kind === "organizations" ? "Company record" : "Agency record";
  const save = async () => {
    const payload = kind === "users"
      ? { name: form.name, email: form.email, active: form.active }
      : kind === "organizations"
        ? { name: form.name, industry: form.industry, location: form.location, contact_phone: form.contact_phone, ...(form.contact_email ? { contact_email: form.contact_email } : {}), ...(form.website ? { website: form.website } : {}), ...(isSuperAdmin(user) ? { status: form.status } : {}) }
        : { status: form.status, verification_info: { ...(query.data?.verification_info || {}), review_note: form.review_note || "" } };
    await send(`/admin/${kind}/${id}${kind === "agencies" ? "/verify" : ""}`, payload, "PUT");
    query.reload();
  };
  return <div className="page-stack">
    <Link className="text-link" to={`/admin/${kind}`}>← Back to {kind}</Link>
    <PageHeader title={title} description="Review the account and its connected organization, roles, and current status."><Button variant="secondary" onClick={query.reload}>Refresh</Button></PageHeader>
    <LoadState loading={query.loading} error={query.error} retry={query.reload}>
      {query.data && <>
        <Panel title={query.data.name} subtitle={`Record ID: ${query.data.id}`}><Badge>{kind === "users" ? query.data.active ? "ACTIVE" : "INACTIVE" : query.data.status}</Badge><p>Created {date(query.data.created_at, true)}</p>
          {kind === "agencies" && <><p>{query.data.description}</p><p>{query.data.contact_email} · {query.data.contact_phone}</p></>}
          <form onSubmit={event => { event.preventDefault(); void act(save, "Record updated"); }}>
            <fieldset className="form-grid" disabled={!canUpdate || busy}>
              {kind !== "agencies" && field("name", "Name", "text", true)}
              {kind === "users" && <>{field("email", "Email address", "email", true)}<Field label="Account status"><select value={form.active ? "ACTIVE" : "INACTIVE"} onChange={event => setForm(previous => ({ ...previous, active: event.target.value === "ACTIVE" }))}><option>ACTIVE</option><option>INACTIVE</option></select></Field></>}
              {kind === "organizations" && <>{field("industry", "Industry")}{field("location", "Location")}{field("contact_email", "Contact email", "email")}{field("contact_phone", "Contact phone")}{field("website", "Website", "url")}{isSuperAdmin(user) && <Field label="Company status"><select value={form.status || "PENDING"} onChange={event => setForm(previous => ({ ...previous, status: event.target.value }))}>{["PENDING", "ACTIVE", "APPROVED", "VERIFIED", "REJECTED", "INACTIVE"].map(value => <option key={value}>{value}</option>)}</select></Field>}</>}
              {kind === "agencies" && <><Field label="Agency review decision"><select required value={form.status || ""} onChange={event => setForm(previous => ({ ...previous, status: event.target.value }))}><option value="">Choose a decision</option>{!["VERIFIED", "APPROVED", "SUSPENDED", "REJECTED", "REACTIVATION_PENDING"].includes(form.status) && <option disabled value={form.status}>{form.status}</option>}{["VERIFIED", "APPROVED", "SUSPENDED", "REJECTED", "REACTIVATION_PENDING"].map(value => <option key={value}>{value}</option>)}</select></Field><Field label="Review note"><textarea value={form.review_note || ""} onChange={event => setForm(previous => ({ ...previous, review_note: event.target.value }))} maxLength={2000} /></Field></>}
            </fieldset>
            {canUpdate && <Button type="submit" busy={busy}>Save changes</Button>}
          </form>
        </Panel>
        {kind === "users" && <Panel title="Role and organization connections"><p>Primary role: <strong>{query.data.primary_role || "Unassigned"}</strong></p>{query.data.organization && <p>Company: <Link to={`/admin/organizations/${query.data.organization.id}`}>{query.data.organization.name}</Link></p>}<div className="table-wrap"><table><thead><tr><th>Role</th><th>Scope</th><th>Primary</th></tr></thead><tbody>{(query.data.roles || []).map((role: any, index: number) => <tr key={index}><td>{role.role}</td><td>{role.scope_type ? `${role.scope_type}: ${role.scope_id}` : "Account"}</td><td>{role.is_primary ? "Yes" : "No"}</td></tr>)}</tbody></table></div>{(query.data.agencies || []).map((agency: Row) => <p key={agency.id}>Agency: <Link to={`/admin/agencies/${agency.id}`}>{agency.name}</Link></p>)}</Panel>}
      </>}
    </LoadState>
  </div>;
}
