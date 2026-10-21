import { useState } from "react";
import { send } from "../api";
import { Button, Empty, Panel, useAction, useQuery } from "../ui";
import type { Row } from "../api";

export function ComplianceReviewQueue({ visible }: { visible: boolean }) {
  const docs = useQuery<{ items: Row[] }>(visible ? "/people/compliance" : "");
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const { act } = useAction();
  if (!visible) return null;
  const reviewable = (docs.data?.items || []).filter((doc) => !["VERIFIED", "REJECTED"].includes(doc.status));
  return <Panel title="Document review queue" subtitle="Verify employee documents or reject them with an auditable reason.">{reviewable.length ? <div className="table-wrap"><table><thead><tr><th>Employee</th><th>Document</th><th>Expires</th><th>Decision</th></tr></thead><tbody>{reviewable.map((doc) => <tr key={doc.id}><td>{doc.employee_id}</td><td>{doc.document_type}</td><td>{doc.expires_at ? new Date(doc.expires_at).toLocaleDateString() : "No expiry"}</td><td><div className="inline-actions"><Button onClick={() => act(async () => { await send(`/people/documents/${doc.id}/verify`, { decision: "APPROVED", note: "Verified by HR" }); docs.reload(); }, "Document verified")}>Verify</Button><input aria-label={`Rejection reason ${doc.id}`} placeholder="Rejection reason" value={reasons[doc.id] || ""} onChange={(event) => setReasons({ ...reasons, [doc.id]: event.target.value })} /><Button variant="ghost" onClick={() => act(async () => { const reason = reasons[doc.id] || ""; if (!reason.trim()) throw new Error("A rejection reason is required"); await send(`/people/documents/${doc.id}/verify`, { decision: "REJECTED", note: reason }); docs.reload(); }, "Document rejected")}>Reject</Button></div></td></tr>)}</tbody></table></div> : <Empty title="No documents awaiting review" text="New employee documents will appear here." />}</Panel>;
}
