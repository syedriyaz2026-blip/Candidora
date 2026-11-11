import { useEffect, useRef, useState } from "react";
import { Download, Upload } from "lucide-react";
import { date, send } from "../api";
import { Badge, Button, Empty, Field, LoadState, PageHeader, Panel, useAction, useQuery } from "../ui";

export function CandidateOnboarding({ onboarding, busy, act, onSaved }: {
  onboarding: ReturnType<typeof useQuery<{ items: any[] }>>;
  busy: boolean;
  act: ReturnType<typeof useAction>["act"];
  onSaved: () => void;
}) {
  const [caseId, setCaseId] = useState("");
  const selected = onboarding.data?.items?.find((item) => item.id === caseId) || onboarding.data?.items?.[0];
  const review = useQuery<any>(selected ? `/candidate/onboarding/${selected.id}` : "");
  const [details, setDetails] = useState<Record<string, any>>({});
  const [documentType, setDocumentType] = useState("IDENTITY");
  const [documentFile, setDocumentFile] = useState<File | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);
  useEffect(() => {
    setDetails(selected?.candidate_data || {});
    setDocumentFile(null);
    if (fileInput.current) fileInput.current.value = "";
  }, [selected?.id]);
  const editable = selected && ["INVITED", "IN_PROGRESS", "RESUBMISSION_REQUIRED"].includes(selected.status);
  const set = (key: string, value: any) => setDetails((old) => ({ ...old, [key]: value }));
  const field = (key: string, label: string, type = "text") => <Field label={label}><input type={type} value={details[key] || ""} onChange={(event) => set(key, event.target.value)} /></Field>;
  const nestedField = (group: string, key: string, label: string) => <Field label={label}><input value={details[group]?.[key] || ""} onChange={(event) => setDetails((old) => ({ ...old, [group]: { ...old[group], [key]: event.target.value } }))} /></Field>;
  const refresh = () => { onSaved(); review.reload(); };
  const save = async () => {
    const keys = ["legal_name", "first_name", "last_name", "email", "phone", "present_address", "permanent_address", "same_as_permanent_address", "emergency_contact", "bank_details", "tax_information", "nominee", "declarations"];
    const payload = Object.fromEntries(keys.filter((key) => key in details).map((key) => [key, key === "email" ? details[key] || null : details[key]]));
    await send(`/candidate/onboarding/${selected.id}/details`, payload, "PUT");
  };

  return <><PageHeader eyebrow="ONBOARDING" title="Prepare your first day." description="Your employer controls review and approval; you control what you submit." />
    <LoadState loading={onboarding.loading} error={onboarding.error} retry={onboarding.reload}>
      {!selected ? <Empty title="No onboarding case" text="An onboarding checklist appears here after you accept an offer." /> : <>
        <Field label="Onboarding case"><select value={selected.id} onChange={(event) => setCaseId(event.target.value)}>{onboarding.data?.items.map((item) => <option key={item.id} value={item.id}>{item.job_title || "Onboarding"} · {item.company || item.organization_id} · {item.status}</option>)}</select></Field>
        <Panel title="Onboarding checklist" subtitle={`${selected.status} · ${selected.progress.completed}/${selected.progress.total} items complete`}>
          <div className="progress-bar"><span style={{ width: `${selected.progress.score}%` }} /></div>
          {!editable && <p role="status">This case is {selected.status.replaceAll("_", " ").toLowerCase()}. Details and documents are read-only while HR reviews them or after the case is closed.</p>}
          <form onSubmit={(event) => { event.preventDefault(); act(async () => { await save(); refresh(); }, "Onboarding details saved"); }}>
            <fieldset disabled={!editable || busy}>
              <legend>Your onboarding details</legend>
              <div className="form-grid">
                {field("legal_name", "Legal name")}{field("email", "Email", "email")}{field("phone", "Phone")}
                <Field label="Present address" full><textarea rows={3} value={details.present_address || ""} onChange={(event) => set("present_address", event.target.value)} /></Field>
                <Field label="Permanent address" full><textarea rows={3} value={details.permanent_address || ""} onChange={(event) => set("permanent_address", event.target.value)} /></Field>
                {nestedField("emergency_contact", "name", "Emergency contact name")}
                {nestedField("emergency_contact", "phone", "Emergency contact phone")}
                {nestedField("emergency_contact", "relationship", "Relationship to emergency contact")}
                {nestedField("bank_details", "bank_name", "Bank name")}
                {nestedField("bank_details", "account_last4", "Bank account last four digits")}
                {nestedField("bank_details", "ifsc", "Bank branch / IFSC")}
                {nestedField("tax_information", "pan_last4", "Tax identifier last four characters")}
                {nestedField("tax_information", "country", "Tax country")}
              </div>
              <label className="check-row"><input type="checkbox" checked={details.declarations?.accepted === true} onChange={(event) => set("declarations", { ...details.declarations, accepted: event.target.checked })} /><span>I declare that the information and documents I submit are accurate.</span></label>
              <div className="form-actions">
                <Button type="submit" busy={busy}>Save details</Button>
                <Button variant="secondary" busy={busy} onClick={(event) => {
                  if (!event.currentTarget.form?.reportValidity()) return;
                  act(async () => { await save(); await send(`/candidate/onboarding/${selected.id}/submit`, { note: "Candidate submitted onboarding for HR review." }); refresh(); }, "Onboarding submitted for HR review");
                }}>Save and submit for HR review</Button>
              </div>
            </fieldset>
          </form>
          <div className="table-wrap"><table><thead><tr><th>Item</th><th>Review status</th></tr></thead><tbody>{selected.required_items.map((item: string) => <tr key={item}><td>{item.replaceAll("_", " ")}</td><td><Badge>{selected.item_status[item] || "NOT_STARTED"}</Badge></td></tr>)}</tbody></table></div>
          {selected.progress.missing.length > 0 && <p>Required before submission: {selected.progress.missing.map((item: string) => item.replaceAll("_", " ").toLowerCase()).join(", ")}. Save your changes to refresh progress.</p>}
        </Panel>
        <Panel title="Secure document submission" subtitle="Upload a new version when HR requests a correction.">
          {!selected.employee_id && <p role="status">HR must start onboarding before document uploads become available. You can save your details now.</p>}
          <fieldset disabled={!editable || !selected.employee_id || busy}>
            <legend>Upload a document</legend>
            <div className="form-grid"><Field label="Document type"><select value={documentType} onChange={(event) => setDocumentType(event.target.value)}>{["IDENTITY", "EDUCATION", "EMPLOYMENT", "BANK", "TAX"].map((type) => <option key={type}>{type}</option>)}</select></Field><Field label="File"><input ref={fileInput} type="file" accept=".pdf,.doc,.docx,.txt,.png,.jpg,.jpeg" onChange={(event) => setDocumentFile(event.target.files?.[0] || null)} /></Field></div>
            <Button variant="secondary" busy={busy} disabled={!documentFile} onClick={() => act(async () => {
              if (!documentFile) return;
              const base64 = await new Promise<string>((resolve, reject) => { const reader = new FileReader(); reader.onload = () => resolve(String(reader.result).split(",")[1] || ""); reader.onerror = reject; reader.readAsDataURL(documentFile); });
              await send(`/candidate/onboarding/${selected.id}/documents`, { document_type: documentType, file_name: documentFile.name, base64_data: base64 });
              setDocumentFile(null); if (fileInput.current) fileInput.current.value = ""; refresh();
            }, "Onboarding document uploaded")}><Upload size={15} /> Upload document</Button>
          </fieldset>
          {selected.documents?.map((document: any) => <div className="list-row" key={document.id}><span><strong>{document.file_name}</strong><small>{document.document_type} · v{document.version} · {document.status}{document.is_current === false ? " · Superseded" : ""}{document.review_note ? ` · ${document.review_note}` : ""}</small></span><Button variant="ghost" aria-label={`Download ${document.file_name}`} onClick={() => act(async () => { const result = await send<{ url: string }>(`/candidate/onboarding/${selected.id}/documents/${document.id}/download-link`); window.open(result.url, "_blank", "noopener,noreferrer"); }, "Secure download link created")}><Download size={14} /></Button></div>)}
        </Panel>
        <Panel title="HR review notes"><LoadState loading={review.loading} error={review.error} retry={review.reload}>{review.data?.reviews?.length ? review.data.reviews.map((item: any, index: number) => <div className="list-row" key={`${item.item_key}-${index}`}><span><strong>{item.item_key.replaceAll("_", " ")}</strong><small>{date(item.created_at, true)} · {item.status}</small><p>{item.note}</p></span></div>) : <p>No HR review notes yet.</p>}</LoadState></Panel>
      </>}
    </LoadState>
  </>;
}
