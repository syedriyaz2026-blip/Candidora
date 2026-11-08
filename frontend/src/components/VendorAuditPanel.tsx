import { useState } from "react";
import { send } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";

export function VendorAuditPanel({ visible }: { visible: boolean }) {
  const vendors = useQuery<{ items: any[] }>(visible ? "/vendor-audits/vendors" : "");
  const dashboard = useQuery<any>(visible ? "/vendor-audits/dashboard" : "");
  const [name, setName] = useState("");
  const [selected, setSelected] = useState<any | null>(null);
  const [activity, setActivity] = useState("");
  const [comment, setComment] = useState("");
  const activities = useQuery<{ items: any[] }>(visible && selected ? `/vendor-audits/vendors/${selected.id}/activities` : "");
  const { act } = useAction();
  if (!visible) return null;
  return <Panel title="Vendor audit register" subtitle="Manage organization-scoped vendor records, reviews, compliance, and finalization locally.">
    <div className="metric-grid"><div className="metric-card"><span>Vendors</span><strong>{dashboard.data?.vendors ?? 0}</strong></div><div className="metric-card"><span>In review</span><strong>{dashboard.data?.in_review ?? 0}</strong></div><div className="metric-card"><span>Finalized</span><strong>{dashboard.data?.finalized ?? 0}</strong></div></div>
    <form className="inline-actions" onSubmit={(event) => { event.preventDefault(); act(async () => { await send("/vendor-audits/vendors", { name }); setName(""); vendors.reload(); dashboard.reload(); }, "Vendor created"); }}><input required aria-label="Vendor name" placeholder="Vendor name" value={name} onChange={(e) => setName(e.target.value)} /><Button type="submit">Add vendor</Button></form>
    {vendors.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Vendor</th><th>Code</th><th>Status</th><th>Review</th><th /></tr></thead><tbody>{vendors.data.items.map((row) => <tr key={row.id}><td><Button variant="ghost" onClick={() => setSelected(row)}>{row.name}</Button></td><td>{row.code || "—"}</td><td><Badge>{row.status}</Badge></td><td>{row.status === "DRAFT" ? <Button onClick={() => act(async () => { await send(`/vendor-audits/vendors/${row.id}/review`, { decision: "APPROVED" }); vendors.reload(); dashboard.reload(); }, "Vendor approved")}>Approve</Button> : "—"}</td><td>{row.status === "APPROVED" && <Button variant="ghost" onClick={() => act(async () => { await send(`/vendor-audits/vendors/${row.id}/finalize`); vendors.reload(); dashboard.reload(); }, "Vendor finalized")}>Finalize</Button>}</td></tr>)}</tbody></table></div> : <Empty title="No vendors" text="Add a vendor to begin a local audit register." />}
    {selected && <div className="panel-section"><h3>{selected.name} audit activity</h3><form className="inline-actions" onSubmit={(event) => { event.preventDefault(); act(async () => { await send(`/vendor-audits/vendors/${selected.id}/activities`, { name: activity }); setActivity(""); activities.reload(); }, "Activity added"); }}><input required aria-label="Audit activity" placeholder="Audit activity" value={activity} onChange={(e) => setActivity(e.target.value)} /><Button type="submit">Add activity</Button></form>{activities.data?.items?.map((item) => <div className="list-row" key={item.id}><span>{item.name} <Badge>{item.status}</Badge></span>{item.status === "PENDING" && <Button variant="ghost" onClick={() => act(async () => { await send(`/vendor-audits/vendors/${selected.id}/activities/${item.id}/decision`, { decision: "COMPLETED" }); activities.reload(); }, "Activity completed")}>Complete</Button>}</div>)}<form className="inline-actions" onSubmit={(event) => { event.preventDefault(); act(async () => { await send(`/vendor-audits/vendors/${selected.id}/comments`, { text: comment }); setComment(""); }, "Comment added"); }}><input required aria-label="Audit comment" placeholder="Add audit comment" value={comment} onChange={(e) => setComment(e.target.value)} /><Button type="submit">Comment</Button></form></div>}
  </Panel>;
}
