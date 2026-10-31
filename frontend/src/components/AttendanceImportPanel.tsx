import { useState } from "react";
import { send } from "../api";
import { Button, Panel, useAction } from "../ui";

export function AttendanceImportPanel({ visible, onImported }: { visible: boolean; onImported: () => void }) {
  const [raw, setRaw] = useState('[{"employee_id":"EMPLOYEE_ID","work_date":"2026-10-05T00:00:00+05:30","status":"PRESENT","hours":8}]');
  const [dryRun, setDryRun] = useState(true);
  const { act } = useAction();
  if (!visible) return null;
  return <Panel title="Bulk attendance import" subtitle="Preview and validate attendance rows before committing them.">
    <form onSubmit={(event) => { event.preventDefault(); act(async () => { let rows: unknown; try { rows = JSON.parse(raw); } catch { throw new Error("Attendance data must be valid JSON"); } if (!Array.isArray(rows)) throw new Error("Attendance data must be a JSON array"); const result = await send("/people/attendance/import", { rows, dry_run: dryRun }); if (!dryRun) onImported(); return result; }, dryRun ? "Attendance preview generated" : "Attendance imported"); }}>
      <textarea aria-label="Attendance import JSON" rows={6} value={raw} onChange={(event) => setRaw(event.target.value)} />
      <div className="inline-actions"><label><input type="checkbox" checked={dryRun} onChange={(event) => setDryRun(event.target.checked)} /> Preview only</label><Button type="submit">{dryRun ? "Preview attendance" : "Commit attendance"}</Button></div>
    </form>
  </Panel>;
}
