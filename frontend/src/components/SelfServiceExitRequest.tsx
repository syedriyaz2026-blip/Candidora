import { useState } from "react";
import { send } from "../api";
import { Button, Panel, useAction } from "../ui";

export function SelfServiceExitRequest({ visible, onSaved }: { visible: boolean; onSaved: () => void }) {
  const [reason, setReason] = useState("");
  const [lastWorkingDay, setLastWorkingDay] = useState("");
  const { act } = useAction();
  if (!visible) return null;
  return <Panel title="Request exit" subtitle="Submit your resignation request for HR review. This does not immediately end employment."><form className="inline-actions" onSubmit={(event) => { event.preventDefault(); act(async () => { await send("/people/self-service/exit", { reason, last_working_day: lastWorkingDay ? new Date(lastWorkingDay).toISOString() : null, checklist: {} }); setReason(""); setLastWorkingDay(""); onSaved(); }, "Exit request submitted"); }}><input required minLength={2} placeholder="Reason" aria-label="Exit reason" value={reason} onChange={(event) => setReason(event.target.value)} /><input type="date" aria-label="Last working day" value={lastWorkingDay} onChange={(event) => setLastWorkingDay(event.target.value)} /><Button type="submit">Submit exit request</Button></form></Panel>;
}
