import { useState } from "react";
import { send } from "../api";
import { Button, Panel, useAction } from "../ui";
import type { Row } from "../api";
import { fileToBase64 } from "../hr/api";
export function EmployeeDocumentUploadPanel({ visible, employees, onUploaded }: { visible: boolean; employees: Row[]; onUploaded: () => void }) {
  const [employeeId, setEmployeeId] = useState("");
  const [type, setType] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [zipFile, setZipFile] = useState<File | null>(null);
  const { act } = useAction();
  if (!visible) return null;
  return <Panel title="Upload employee document" subtitle="Files are uploaded through the encrypted private storage boundary."><form className="inline-actions" onSubmit={(event) => { event.preventDefault(); act(async () => { if (!file) throw new Error("Choose a document file"); await send(`/people/employees/${employeeId}/documents/upload`, { document_type: type, file_name: file.name, base64_data: await fileToBase64(file) }); setFile(null); setType(""); onUploaded(); }, "Employee document uploaded"); }}><select required aria-label="Upload employee" value={employeeId} onChange={(e) => setEmployeeId(e.target.value)}><option value="">Select employee</option>{employees.map((x) => <option key={x.id} value={x.id}>{x.employee_number}</option>)}</select><input required placeholder="Document type" aria-label="Upload document type" value={type} onChange={(e) => setType(e.target.value)} /><input required type="file" aria-label="Employee document file" onChange={(e) => setFile(e.target.files?.[0] || null)} /><Button type="submit">Upload document</Button></form><form className="inline-actions" onSubmit={(event) => { event.preventDefault(); act(async () => { if (!zipFile) throw new Error("Choose a ZIP archive"); await send(`/people/employees/${employeeId}/documents/bulk-upload`, { document_type: type || "BULK", file_name: zipFile.name, base64_data: await fileToBase64(zipFile) }); setZipFile(null); onUploaded(); }, "Bulk documents uploaded"); }}><select required aria-label="Bulk upload employee" value={employeeId} onChange={(e) => setEmployeeId(e.target.value)}><option value="">Select employee</option>{employees.map((x) => <option key={x.id} value={x.id}>{x.employee_number}</option>)}</select><input required type="file" accept=".zip,application/zip" aria-label="Bulk document ZIP" onChange={(e) => setZipFile(e.target.files?.[0] || null)} /><Button type="submit">Upload ZIP documents</Button></form></Panel>;
}
