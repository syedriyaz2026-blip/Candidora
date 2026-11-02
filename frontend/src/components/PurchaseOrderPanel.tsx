import { useState } from "react";
import { send } from "../api";
import { Button, Empty, Panel, useAction, useQuery } from "../ui";
import type { Row } from "../api";

export function PurchaseOrderPanel({ visible }: { visible: boolean }) {
  const orders = useQuery<{ items: Row[] }>(visible ? "/people/purchase-orders" : "");
  const [form, setForm] = useState({ po_number: "", vendor: "", deputed_company: "" });
  const { act } = useAction();
  if (!visible) return null;
  return <Panel title="Purchase orders" subtitle="Manage locally stored HRMS purchase orders and their employee assignments.">
    <form className="inline-actions" onSubmit={(event) => { event.preventDefault(); act(async () => { await send("/people/purchase-orders", form); setForm({ po_number: "", vendor: "", deputed_company: "" }); orders.reload(); }, "Purchase order created"); }}><input required aria-label="PO number" placeholder="PO number" value={form.po_number} onChange={(e) => setForm({ ...form, po_number: e.target.value })} /><input required aria-label="PO vendor" placeholder="Vendor" value={form.vendor} onChange={(e) => setForm({ ...form, vendor: e.target.value })} /><input aria-label="PO deputed company" placeholder="Deputed company" value={form.deputed_company} onChange={(e) => setForm({ ...form, deputed_company: e.target.value })} /><Button type="submit">Create PO</Button></form>
    {orders.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>PO</th><th>Vendor</th><th>Deputed company</th><th>Status</th><th>Employees</th><th /></tr></thead><tbody>{orders.data.items.map((row: Row) => <tr key={row.id}><td>{row.po_number}</td><td>{row.vendor}</td><td>{row.deputed_company || "—"}</td><td>{row.status}</td><td>{row.employees?.length || 0}</td><td><Button variant="ghost" onClick={() => act(async () => { await send(`/people/purchase-orders/${row.id}`, {}, "DELETE"); orders.reload(); }, "Purchase order deleted")}>Delete</Button></td></tr>)}</tbody></table></div> : <Empty title="No purchase orders" text="Create a local purchase order to manage its HRMS assignments." />}
  </Panel>;
}
