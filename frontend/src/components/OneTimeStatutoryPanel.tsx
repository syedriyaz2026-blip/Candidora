import { useState } from "react";
import { send } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";
import type { Row } from "../api";

export function OneTimeStatutoryPanel({ visible }: { visible: boolean }) {
  const rows = useQuery<{ items: Row[] }>(visible ? "/statutory/one-time/projections" : "");
  const [name, setName] = useState("");
  const [amount, setAmount] = useState("");
  const [selectedId, setSelectedId] = useState("");
  const [note, setNote] = useState("");
  const [fee, setFee] = useState({ fee_type: "GOVERNMENT", amount: "", reference: "" });
  const [invoice, setInvoice] = useState({ number: "", date: "", amount: "", reconciliation: "PENDING", remarks: "" });
  const { act, busy } = useAction();
  if (!visible) return null;
  const selected = rows.data?.items.find((row) => row.id === selectedId);
  const select = (row: Row) => {
    setSelectedId(row.id); setNote("");
    setInvoice({ number: row.invoice?.number || "", date: row.invoice?.date || "", amount: String(row.invoice?.amount ?? row.amount ?? 0), reconciliation: row.invoice?.reconciliation || "PENDING", remarks: row.invoice?.remarks || "" });
  };
  return <Panel title="One-time statutory projections" subtitle="Track local licenses, fees, approval decisions, and invoice reconciliation. These records do not execute payments or confirm government filing.">
    <form className="inline-actions" onSubmit={(event) => { event.preventDefault(); act(async () => { await send("/statutory/one-time/projections", { name, amount: Number(amount) }); setName(""); setAmount(""); rows.reload(); }, "Projection created"); }}>
      <input required aria-label="Projection name" placeholder="Projection or license name" value={name} onChange={(e) => setName(e.target.value)} />
      <input required type="number" min="0" step="0.01" aria-label="Projection amount" placeholder="Projected amount" value={amount} onChange={(e) => setAmount(e.target.value)} />
      <Button busy={busy} type="submit">Create projection</Button>
    </form>
    {rows.error && <p role="alert">{rows.error}</p>}
    {rows.loading ? <p role="status">Loading projections…</p> : rows.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Name</th><th>Amount</th><th>State</th><th>Fees</th><th>Invoice</th><th>Actions</th></tr></thead><tbody>{rows.data.items.map((row) => <tr key={row.id}><td>{row.name}</td><td>{row.amount}</td><td><Badge>{row.state}</Badge></td><td>{row.fees?.length || 0}</td><td>{row.invoice?.reconciliation || "—"}</td><td><Button variant="secondary" onClick={() => select(row)}>Manage {row.name}</Button></td></tr>)}</tbody></table></div> : !rows.error && <Empty title="No one-time projections" text="Create a statutory projection to begin tracking it locally." />}
    {selected && <section aria-label={`Manage ${selected.name}`}>
      <h3>{selected.name}</h3>
      {selected.state === "DRAFT" && <div className="inline-actions">
        <input aria-label="Projection decision note" placeholder="Review note / rejection reason" value={note} onChange={(event) => setNote(event.target.value)} />
        {(["APPROVED", "REJECTED"] as const).map((decision) => <Button key={decision} busy={busy} variant={decision === "APPROVED" ? "primary" : "ghost"} onClick={() => act(async () => { if (decision === "REJECTED" && !note.trim()) throw new Error("A rejection reason is required"); await send(`/statutory/one-time/projections/${selected.id}/approval`, { decision, note }, "PUT"); rows.reload(); }, `Projection ${decision.toLowerCase()}`)}>{decision === "APPROVED" ? "Approve projection" : "Reject projection"}</Button>)}
      </div>}
      {selected.approval_note && <p>Review note: {selected.approval_note}</p>}
      <h4>Fees</h4>
      {(selected.fees || []).map((item: Row) => <p key={item.id}>{item.fee_type}: {item.amount} · {item.reference || "No reference"}</p>)}
      <form className="inline-actions" onSubmit={(event) => { event.preventDefault(); act(async () => { await send(`/statutory/one-time/projections/${selected.id}/fees`, { ...fee, amount: Number(fee.amount) }); setFee({ fee_type: "GOVERNMENT", amount: "", reference: "" }); rows.reload(); }, "Fee recorded locally"); }}>
        <input required aria-label="Fee type" value={fee.fee_type} onChange={(e) => setFee({ ...fee, fee_type: e.target.value })} />
        <input required type="number" min="0" step="0.01" aria-label="Fee amount" value={fee.amount} onChange={(e) => setFee({ ...fee, amount: e.target.value })} />
        <input aria-label="Fee reference" placeholder="Fee reference" value={fee.reference} onChange={(e) => setFee({ ...fee, reference: e.target.value })} />
        <Button busy={busy} type="submit">Record fee</Button>
      </form>
      <h4>Invoice reconciliation</h4>
      <form className="inline-actions" onSubmit={(event) => { event.preventDefault(); act(async () => { await send(`/statutory/one-time/projections/${selected.id}/invoice`, { ...invoice, date: invoice.date || null, amount: Number(invoice.amount) }, "PUT"); rows.reload(); }, "Invoice reconciliation recorded locally"); }}>
        <input required={invoice.reconciliation === "RECONCILED"} aria-label="Invoice number" placeholder="Invoice number" value={invoice.number} onChange={(e) => setInvoice({ ...invoice, number: e.target.value })} />
        <input type="date" aria-label="Invoice date" value={invoice.date} onChange={(e) => setInvoice({ ...invoice, date: e.target.value })} />
        <input required type="number" min="0" step="0.01" aria-label="Invoice amount" value={invoice.amount} onChange={(e) => setInvoice({ ...invoice, amount: e.target.value })} />
        <select aria-label="Invoice reconciliation" value={invoice.reconciliation} onChange={(e) => setInvoice({ ...invoice, reconciliation: e.target.value })}><option value="PENDING">Pending</option><option value="RECONCILED">Reconciled</option><option value="DISPUTED">Disputed</option></select>
        <input aria-label="Invoice remarks" placeholder="Supporting reference / remarks" value={invoice.remarks} onChange={(e) => setInvoice({ ...invoice, remarks: e.target.value })} />
        <Button busy={busy} type="submit">Save invoice</Button>
      </form>
    </section>}
  </Panel>;
}
