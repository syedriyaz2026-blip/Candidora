import { useState } from "react";
import { send } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";
import type { Row } from "../api";

export function OneTimeStatutoryPanel({ visible }: { visible: boolean }) {
  const rows = useQuery<{ items: Row[] }>(visible ? "/statutory/one-time/projections" : "");
  const [name, setName] = useState("");
  const { act } = useAction();
  if (!visible) return null;
  return <Panel title="One-time statutory projections" subtitle="Track local statutory licenses, fees, approvals, and invoice reconciliation."><form className="inline-actions" onSubmit={(event) => { event.preventDefault(); act(async () => { await send("/statutory/one-time/projections", { name }); setName(""); rows.reload(); }, "Projection created"); }}><input required aria-label="Projection name" placeholder="Projection or license name" value={name} onChange={(e) => setName(e.target.value)} /><Button type="submit">Create projection</Button></form>{rows.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Name</th><th>Amount</th><th>State</th><th>Fees</th><th>Invoice</th><th /></tr></thead><tbody>{rows.data.items.map((row: Row) => <tr key={row.id}><td>{row.name}</td><td>{row.amount}</td><td><Badge>{row.state}</Badge></td><td>{row.fees?.length || 0}</td><td>{row.invoice?.reconciliation || "—"}</td><td>{row.state === "DRAFT" && <Button onClick={() => act(async () => { await send(`/statutory/one-time/projections/${row.id}/approval`, { decision: "APPROVED", note: "Approved in compliance center" }, "PUT"); rows.reload(); }, "Projection approved")}>Approve</Button>}</td></tr>)}</tbody></table></div> : <Empty title="No one-time projections" text="Create a statutory projection to begin tracking it locally." />}</Panel>;
}
