import { useState } from "react";
import { send } from "../api";
import { Button, Panel, useAction } from "../ui";

export function SelfServiceClockPanel({ visible }: { visible: boolean }) {
  const [clockedIn, setClockedIn] = useState(false);
  const { act, busy } = useAction();
  if (!visible) return null;
  return <Panel title="Duty clock" subtitle="Record your local clock-in or clock-out event for the workday.">
    <div className="list-row"><span>Current status</span><strong>{clockedIn ? "Clocked in" : "Clocked out"}</strong><Button busy={busy} onClick={() => act(async () => { const result = await send<{ clocked_in: boolean }>("/people/self-service/attendance/clock", {}); setClockedIn(result.clocked_in); }, clockedIn ? "Clocked out" : "Clocked in")}>{clockedIn ? "Clock out" : "Clock in"}</Button></div>
  </Panel>;
}
