import { useState } from "react";
import { send } from "../api";
import type { Row } from "../api";
import { Button, Field, useAction } from "../ui";

export function CompanyAgencyInvoiceActions({ invoice, company = false, onRefresh }: { invoice: Row; company?: boolean; onRefresh: () => void }) {
  const [action, setAction] = useState("");
  const [amount, setAmount] = useState("");
  const [note, setNote] = useState("");
  const { act, busy } = useAction();
  const actions: Array<[string, string]> = [];
  if (!company && ["DRAFT", "READY"].includes(invoice.status)) actions.push(["SEND", "Record as sent"]);
  if (company && ["SENT", "OVERDUE"].includes(invoice.status)) actions.push(["MARK_PAID", "Record payment"]);
  if (company && ["DRAFT", "READY", "SENT", "OVERDUE"].includes(invoice.status)) actions.push(["VOID", "Void invoice"]);
  if (["SENT", "OVERDUE", "PAID", "PARTIALLY_CREDITED"].includes(invoice.status)) actions.push(["CREDIT", "Record credit"]);
  if (company && (["PAID", "PARTIALLY_REFUNDED"].includes(invoice.status) || (["CREDITED", "PARTIALLY_CREDITED"].includes(invoice.status) && invoice.payment_events?.some((event: Row) => event.action === "MARK_PAID")))) actions.push(["REFUND", "Record refund"]);
  if (!actions.length) return <span>No actions available</span>;
  const monetary = ["CREDIT", "REFUND"].includes(action);
  const maxAmount = Number(invoice.total_amount) - Number((action === "REFUND" ? invoice.refund_amount : invoice.credit_amount) || 0);
  return <form className="review-controls" onSubmit={(event) => { event.preventDefault(); act(async () => {
    await send(`/${company ? "company/agency-invoices" : "agency/invoices"}/${invoice.id}/action`, { action, amount: monetary ? Number(amount) : null, note, provider: "local" });
    setAction(""); setAmount(""); setNote(""); onRefresh();
  }, "Invoice record updated"); }}>
    <select aria-label={`Invoice action ${invoice.invoice_number}`} required value={action} onChange={(event) => { setAction(event.target.value); setAmount(""); }}><option value="">Select action</option>{actions.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select>
    {monetary && <Field label={`Amount ${invoice.invoice_number}`}><input required type="number" min="0.01" max={maxAmount} step="0.01" value={amount} onChange={(event) => setAmount(event.target.value)} /></Field>}
    <Field label={`Finance note ${invoice.invoice_number}`}><input required value={note} onChange={(event) => setNote(event.target.value)} /></Field>
    <Button type="submit" busy={busy} disabled={!actions.some(([value]) => value === action) || !note.trim() || (monetary && (!amount || Number(amount) <= 0 || Number(amount) > maxAmount))}>Save invoice action</Button>
    <small>Records a local finance decision. No payment or email is sent.</small>
  </form>;
}
