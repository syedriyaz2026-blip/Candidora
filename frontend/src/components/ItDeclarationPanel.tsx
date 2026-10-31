import { useState } from "react";
import { send } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";
import type { Row } from "../api";

export function ItDeclarationPanel({ visible }: { visible: boolean }) {
  const declarations = useQuery<{ items: Row[] }>(visible ? "/people/it-declarations" : "");
  const [note, setNote] = useState("Proofs reviewed");
  const { act } = useAction();
  if (!visible) return null;
  return <Panel title="IT declarations" subtitle="Review employee tax declarations submitted for the financial year.">
    {declarations.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Employee</th><th>Year</th><th>Regime</th><th>Declared</th><th>Status</th><th>Review</th></tr></thead><tbody>{declarations.data.items.map((row) => <tr key={row.id}><td>{row.employee_id}</td><td>{row.financial_year}</td><td>{row.tax_regime}</td><td>{row.total_declared}</td><td><Badge>{row.status}</Badge></td><td>{row.status === "SUBMITTED" ? <div className="inline-actions"><input aria-label={`Review note ${row.id}`} value={note} onChange={(event) => setNote(event.target.value)} /><Button onClick={() => act(async () => { await send(`/people/it-declarations/${row.id}/decision`, { decision: "APPROVED", note }); declarations.reload(); }, "Declaration approved")}>Approve</Button><Button variant="ghost" onClick={() => act(async () => { await send(`/people/it-declarations/${row.id}/decision`, { decision: "REJECTED", note }); declarations.reload(); }, "Declaration rejected")}>Reject</Button></div> : row.review_note || "—"}</td></tr>)}</tbody></table></div> : <Empty title="No IT declarations" text="Employee declarations will appear here after submission." />}
  </Panel>;
}
