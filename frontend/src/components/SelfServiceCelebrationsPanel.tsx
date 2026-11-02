import { useState } from "react";
import { send } from "../api";
import { Button, Empty, Panel, useAction, useQuery } from "../ui";

type Celebration = { employee_id: string; employee_number: string; event_type: string; event_date: string };

export function SelfServiceCelebrationsPanel({ visible }: { visible: boolean }) {
  const data = useQuery<{ items: Celebration[] }>(visible ? "/people/self-service/celebrations" : "");
  const [message, setMessage] = useState("");
  const { act, busy } = useAction();
  if (!visible) return null;
  return <Panel title="Celebrations" subtitle="Send birthday and work-anniversary wishes through the local employee workflow.">{data.data?.items?.length ? data.data.items.map((row) => <div className="list-row" key={`${row.event_type}-${row.employee_id}`}><span><strong>{row.employee_number}</strong><small>{row.event_type.replaceAll("_", " ")} · {new Date(row.event_date).toLocaleDateString()}</small></span><div className="inline-actions"><input aria-label={`Celebration wish for ${row.employee_number}`} placeholder="Your message" value={message} onChange={(e) => setMessage(e.target.value)} /><Button busy={busy} disabled={!message.trim()} onClick={() => act(async () => { await send(`/people/self-service/celebrations/${row.event_type}/${row.employee_id}/wish`, { message }); setMessage(""); data.reload(); }, "Wish sent")}>Send wish</Button></div></div>) : <Empty title="No celebrations" text="Birthdays and work anniversaries will appear here." />}</Panel>;
}
