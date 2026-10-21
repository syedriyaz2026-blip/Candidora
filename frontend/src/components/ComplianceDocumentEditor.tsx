import { useEffect, useState } from "react";
import { send } from "../api";
import { Button, Empty, Panel, useAction, useQuery } from "../ui";
import type { Row } from "../api";

export function ComplianceDocumentEditor({ visible }: { visible: boolean }) {
  const docs = useQuery<{ items: Row[] }>(visible ? "/people/compliance" : "");
  const [selected, setSelected] = useState("");
  const [storageKey, setStorageKey] = useState("");
  const [expiresAt, setExpiresAt] = useState("");
  const { act } = useAction();
  const document = docs.data?.items?.find((row) => row.id === selected);
  useEffect(() => { setStorageKey(""); setExpiresAt(document?.expires_at ? document.expires_at.slice(0, 10) : ""); }, [document]);
  if (!visible) return null;
  return <Panel title="Replace employee document" subtitle="Replacing a document resets it to pending review and records an audit trail.">{docs.data?.items?.length ? <form className="inline-actions" onSubmit={(event) => { event.preventDefault(); act(async () => { await send(`/people/documents/${selected}`, { storage_key: storageKey, expires_at: expiresAt ? new Date(expiresAt).toISOString() : null }, "PATCH"); docs.reload(); }, "Document replacement submitted"); }}><select required aria-label="Document to replace" value={selected} onChange={(event) => setSelected(event.target.value)}><option value="">Select document</option>{docs.data.items.map((row) => <option key={row.id} value={row.id}>{row.employee_id} · {row.document_type} · {row.status}</option>)}</select><input required aria-label="Replacement storage key" placeholder="New private storage key" value={storageKey} onChange={(event) => setStorageKey(event.target.value)} /><input type="date" aria-label="Replacement expiry" value={expiresAt} onChange={(event) => setExpiresAt(event.target.value)} /><Button type="submit" disabled={!document}>Submit replacement</Button></form> : <Empty title="No documents" text="Register an employee document before replacing it." />}</Panel>;
}
