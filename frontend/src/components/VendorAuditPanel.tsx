import { useState } from "react";
import { send } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";

export function VendorAuditPanel({ visible }: { visible: boolean }) {
  const vendors = useQuery<{ items: any[] }>(visible ? "/vendor-audits/vendors" : "");
  const dashboard = useQuery<any>(visible ? "/vendor-audits/dashboard" : "");
  const [name, setName] = useState("");
  const { act } = useAction();
  if (!visible) return null;
  return <Panel title="Vendor audit register" subtitle="Manage organization-scoped vendor records, reviews, compliance, and finalization locally.">
    <div className="metric-grid"><div className="metric-card"><span>Vendors</span><strong>{dashboard.data?.vendors ?? 0}</strong></div><div className="metric-card"><span>In review</span><strong>{dashboard.data?.in_review ?? 0}</strong></div><div className="metric-card"><span>Finalized</span><strong>{dashboard.data?.finalized ?? 0}</strong></div></div>
    <form className="inline-actions" onSubmit={(event) => { event.preventDefault(); act(async () => { await send("/vendor-audits/vendors", { name }); setName(""); vendors.reload(); dashboard.reload(); }, "Vendor created"); }}><input required aria-label="Vendor name" placeholder="Vendor name" value={name} onChange={(e) => setName(e.target.value)} /><Button type="submit">Add vendor</Button></form>
    {vendors.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Vendor</th><th>Code</th><th>Status</th><th>Review</th><th /></tr></thead><tbody>{vendors.data.items.map((row) => <tr key={row.id}><td>{row.name}</td><td>{row.code || "—"}</td><td><Badge>{row.status}</Badge></td><td>{row.status === "DRAFT" ? <Button onClick={() => act(async () => { await send(`/vendor-audits/vendors/${row.id}/review`, { decision: "APPROVED" }); vendors.reload(); dashboard.reload(); }, "Vendor approved")}>Approve</Button> : "—"}</td><td>{row.status === "APPROVED" && <Button variant="ghost" onClick={() => act(async () => { await send(`/vendor-audits/vendors/${row.id}/finalize`); vendors.reload(); dashboard.reload(); }, "Vendor finalized")}>Finalize</Button>}</td></tr>)}</tbody></table></div> : <Empty title="No vendors" text="Add a vendor to begin a local audit register." />}
  </Panel>;
}
