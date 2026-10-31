import { useState } from "react";
import { send } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";
import type { Row } from "../api";

export function ItProofReviewPanel({ visible }: { visible: boolean }) {
  const declarations = useQuery<{ items: Row[] }>(visible ? "/people/it-declarations" : "");
  const [selected, setSelected] = useState<Row | null>(null);
  const [note, setNote] = useState("Proof reviewed by HR");
  const { act } = useAction();
  if (!visible) return null;
  return <Panel title="IT proof validation" subtitle="Review declaration evidence and record the vouched amount locally.">
    {declarations.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Employee</th><th>Year</th><th>Declaration</th><th>Proofs</th></tr></thead><tbody>{declarations.data.items.map((row) => <ProofRow key={row.id} row={row} selected={selected} onSelect={setSelected} note={note} setNote={setNote} reload={declarations.reload} act={act} />)}</tbody></table></div> : <Empty title="No declarations" text="Submitted tax declarations will appear here for proof review." />}
  </Panel>;
}

function ProofRow({ row, selected, onSelect, note, setNote, reload, act }: { row: Row; selected: Row | null; onSelect: (row: Row | null) => void; note: string; setNote: (value: string) => void; reload: () => void; act: (work: () => Promise<void>, message: string) => void }) {
  const proofs = useQuery<{ items: Row[] }>(selected?.id === row.id ? `/people/it-declarations/${row.id}/proofs` : "");
  return <><tr><td>{row.employee_id}</td><td>{row.financial_year}</td><td><Badge>{row.status}</Badge></td><td><Button variant="ghost" onClick={() => onSelect(selected?.id === row.id ? null : row)}>View proofs</Button></td></tr>{selected?.id === row.id && <tr><td colSpan={4}>{proofs.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Component</th><th>File</th><th>Amount</th><th>Status</th><th>Decision</th></tr></thead><tbody>{proofs.data.items.map((proof) => <tr key={proof.id}><td>{proof.component}</td><td>{proof.file_name}</td><td>{proof.vouched_amount}</td><td><Badge>{proof.status}</Badge></td><td>{proof.status === "SUBMITTED" ? <div className="inline-actions"><input aria-label={`Proof review note ${proof.id}`} value={note} onChange={(event) => setNote(event.target.value)} /><Button onClick={() => act(async () => { await send(`/people/it-declarations/proofs/${proof.id}/decision`, { decision: "APPROVED", note }); proofs.reload(); reload(); }, "Proof approved")}>Approve</Button><Button variant="ghost" onClick={() => act(async () => { await send(`/people/it-declarations/proofs/${proof.id}/decision`, { decision: "REJECTED", note }); proofs.reload(); reload(); }, "Proof rejected")}>Reject</Button></div> : proof.review_note || "—"}</td></tr>)}</tbody></table></div> : <Empty title="No proof documents" text="This declaration has no uploaded evidence yet." />}</td></tr>}</>;
}
