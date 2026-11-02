import { useState } from "react";
import { send } from "../api";
import { Button, Empty, Panel, useAction, useQuery } from "../ui";

type Birthday = { employee_id: string; employee_number: string; birthday: string };

export function SelfServiceBirthdayPanel({ visible }: { visible: boolean }) {
  const data = useQuery<{ items: Birthday[] }>(visible ? "/people/self-service/birthday-wishes" : "");
  const [message, setMessage] = useState("");
  const { act, busy } = useAction();
  if (!visible) return null;
  return <Panel title="Birthday wishes" subtitle="Send an auditable message to a colleague with a birthday recorded in the local employee profile.">{data.data?.items?.length ? data.data.items.map((row) => <div className="list-row" key={row.employee_id}><span><strong>{row.employee_number}</strong><small>{row.birthday}</small></span><div className="inline-actions"><input aria-label={`Birthday wish for ${row.employee_number}`} placeholder="Your message" value={message} onChange={(e) => setMessage(e.target.value)} /><Button busy={busy} disabled={!message.trim()} onClick={() => act(async () => { await send(`/people/self-service/birthday-wishes/${row.employee_id}`, { message }); setMessage(""); data.reload(); }, "Birthday wish sent")}>Send wish</Button></div></div>) : <Empty title="No birthdays" text="Colleague birthdays will appear here when recorded." />}</Panel>;
}
