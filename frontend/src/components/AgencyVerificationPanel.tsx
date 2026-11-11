import { useEffect, useState } from "react";
import { send } from "../api";
import type { Row } from "../api";
import { Badge, Button, Field, LoadState, Panel, useAction, useQuery } from "../ui";

export function AgencyVerificationPanel({ onRefresh }: { onRefresh: () => void }) {
  const verification = useQuery<Row>("/agency/verification");
  const { act, busy } = useAction();
  const [form, setForm] = useState({ legal_name: "", brand_name: "", registration_number: "", registered_address: "", contact_email: "", contact_phone: "", primary_owner: "" });
  const [documentName, setDocumentName] = useState("");
  const [documentUrl, setDocumentUrl] = useState("");
  const [documents, setDocuments] = useState<Array<Record<string, string>>>([]);
  useEffect(() => {
    const info = verification.data?.verification_info;
    if (info) { setForm({ legal_name: info.legal_name || "", brand_name: info.brand_name || "", registration_number: info.registration_number || "", registered_address: info.registered_address || "", contact_email: info.contact_email || "", contact_phone: info.contact_phone || "", primary_owner: info.primary_owner || "" }); setDocuments(info.compliance_documents || []); }
  }, [verification.data]);
  const labels = { legal_name: "Legal agency name", brand_name: "Agency brand name", registration_number: "Registration number", registered_address: "Registered address", contact_email: "Verification contact email", contact_phone: "Verification contact phone", primary_owner: "Primary owner" };
  return <Panel title="Agency verification" subtitle="Save your organization details and document references for administrator review.">
    <LoadState loading={verification.loading} error={verification.error} retry={verification.reload}>
      <Badge>{verification.data?.status || "PENDING"}</Badge>
      <form className="form-grid compact-grid" onSubmit={(event) => { event.preventDefault(); act(async () => {
        await send("/agency/verification", { ...(verification.data?.verification_info || {}), ...form, compliance_documents: documents }, "PUT"); verification.reload(); onRefresh();
      }, "Verification profile saved"); }}>
        {(Object.keys(labels) as Array<keyof typeof form>).map((key) => <Field key={key} label={labels[key]}><input required type={key === "contact_email" ? "email" : "text"} minLength={key === "registered_address" || key === "contact_phone" ? 5 : 2} value={form[key]} onChange={(event) => setForm({ ...form, [key]: event.target.value })} /></Field>)}
        <Field label="Compliance document name"><input value={documentName} onChange={(event) => setDocumentName(event.target.value)} /></Field>
        <Field label="Compliance document URL"><input type="url" value={documentUrl} onChange={(event) => setDocumentUrl(event.target.value)} /></Field>
        <Button variant="secondary" disabled={!documentName.trim() || !/^https?:\/\//i.test(documentUrl)} onClick={() => { setDocuments([...documents, { name: documentName, url: documentUrl }]); setDocumentName(""); setDocumentUrl(""); }}>Add document reference</Button>
        {documents.map((document, index) => <div className="list-row" key={index}><span>{document.name || document.url || `Document ${index + 1}`}</span><Button variant="ghost" onClick={() => setDocuments(documents.filter((_, i) => i !== index))}>Remove document {index + 1}</Button></div>)}
        <Button type="submit" busy={busy}>Save verification profile</Button>
      </form>
      <Button busy={busy} disabled={["ACTIVE", "APPROVED", "VERIFIED", "UNDER_REVIEW"].includes(verification.data?.status)} onClick={() => act(async () => {
        await send("/agency/verification/submit", undefined, "POST"); verification.reload(); onRefresh();
      }, "Verification submitted for review")}>Submit saved profile for review</Button>
    </LoadState>
  </Panel>;
}
