import { send } from "../api";
import { Button, Panel, useAction, useQuery } from "../ui";

export function SelfServiceClockPanel({ visible }: { visible: boolean }) {
  const duty = useQuery<{ clocked_in: boolean }>(visible ? "/people/self-service/duty-overview" : "");
  const { act, busy } = useAction();
  if (!visible) return null;
  return <Panel title="Duty clock" subtitle="Record your local clock event. Submit daily attendance separately for review.">
    {duty.error ? <p role="alert">{duty.error} <Button onClick={duty.reload}>Retry clock status</Button></p> :
      <div className="list-row"><span>Current status</span><strong>{duty.loading ? "Loading…" : duty.data?.clocked_in ? "Clocked in" : "Clocked out"}</strong>
        <Button busy={busy} disabled={duty.loading || !duty.data} onClick={() => act(async () => {
          await send("/people/self-service/attendance/clock", {});
          duty.reload();
        }, "Clock event recorded")}>{duty.data?.clocked_in ? "Clock out" : "Clock in"}</Button>
      </div>}
  </Panel>;
}
