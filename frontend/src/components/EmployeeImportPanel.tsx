import { useState } from "react";
import { send } from "../api";
import { Button, Panel, useAction } from "../ui";
import { fileToBase64 } from "../hr/api";

export function EmployeeImportPanel({ visible, onImported }: { visible: boolean; onImported: () => void }) {
  const [raw, setRaw] = useState('[{"user_id":"USER_ID","employee_number":"EMP-001","employment_type":"FULL_TIME"}]');
  const [file, setFile] = useState<File | null>(null);
  const [dryRun, setDryRun] = useState(true);
  const { act } = useAction();
  if (!visible) return null;
  return <Panel title="Bulk employee import" subtitle="Preview employee imports before committing them to the organization."><a className="button ghost" href="/api/people/employees/import-template">Download CSV template</a>
    <form onSubmit={(event) => { event.preventDefault(); act(async () => { let rows: unknown; try { rows = JSON.parse(raw); } catch { throw new Error("Import data must be valid JSON"); } if (!Array.isArray(rows)) throw new Error("Import data must be a JSON array"); const result = await send("/people/employees/import", { rows, dry_run: dryRun }); if (!dryRun) onImported(); return result; }, dryRun ? "Import preview generated" : "Employees imported"); }}>
      <textarea aria-label="Employee import JSON" rows={6} value={raw} onChange={(event) => setRaw(event.target.value)} />
      <div className="inline-actions"><label><input type="checkbox" checked={dryRun} onChange={(event) => setDryRun(event.target.checked)} /> Preview only</label><Button type="submit">{dryRun ? "Preview import" : "Commit import"}</Button></div>
    </form>
    <form className="inline-actions" onSubmit={(event) => { event.preventDefault(); act(async () => { if (!file) throw new Error("Choose a CSV or XLSX file"); const result = await send("/people/employees/import-spreadsheet", { file_name: file.name, base64_data: await fileToBase64(file), dry_run: dryRun }); if (!dryRun) onImported(); return result; }, dryRun ? "Spreadsheet preview generated" : "Spreadsheet imported"); }}><input required type="file" accept=".csv,.xlsx" aria-label="Employee spreadsheet" onChange={(event) => setFile(event.target.files?.[0] || null)} /><Button type="submit">{dryRun ? "Preview spreadsheet" : "Import spreadsheet"}</Button></form>
  </Panel>;
}
