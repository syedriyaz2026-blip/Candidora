import { useState } from "react";
import { send } from "../api";
import { Badge, Button, Panel, useAction, useQuery } from "../ui";

export function ProhanceAttendancePanel({ visible }: { visible: boolean }) {
  const [rows, setRows] = useState("[]");
  const last = useQuery<{ last_update: string | null }>(visible ? "/people/attendance/integrations/prohance/last-update" : "");
  const { act } = useAction();
  if (!visible) return null;
  return <Panel title="Prohance attendance import" subtitle="Ingest an approved Prohance batch into local organization-scoped attendance records.">
    <form className="inline-actions" onSubmit={(event) => { event.preventDefault(); act(async () => { let parsed: unknown; try { parsed = JSON.parse(rows); } catch { throw new Error("Attendance rows must be valid JSON"); } if (!Array.isArray(parsed)) throw new Error("Attendance rows must be an array"); await send("/people/attendance/integrations/prohance", { rows: parsed }); setRows("[]"); last.reload(); }, "Prohance attendance imported"); }}>
      <input aria-label="Prohance attendance rows" placeholder='Rows JSON: [{"employee_id":"...","work_date":"...","status":"PRESENT","hours":8}]' value={rows} onChange={(event) => setRows(event.target.value)} />
      <Button type="submit">Import batch</Button>
    </form>
    <div className="list-row"><span>Last local update</span><Badge>{last.data?.last_update ? new Date(last.data.last_update).toLocaleString() : "No updates"}</Badge></div>
  </Panel>;
}
