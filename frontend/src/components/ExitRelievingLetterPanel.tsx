import { useState } from "react";
import { send } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";
import type { Row } from "../api";

export function ExitRelievingLetterPanel({ visible, exits }: { visible: boolean; exits: Row[] }) {
  const [selected, setSelected] = useState("");
  const [note, setNote] = useState("");
  const letter = useQuery<{ letter?: Row }>(visible && selected ? `/people/exit-cases/${selected}/relieving-letter` : "");
  const { act } = useAction();
  if (!visible) return null;
  return <Panel title="Relieving letters" subtitle="Release the relieving letter after an exit case is approved."><select aria-label="Relieving letter exit case" value={selected} onChange={(e) => setSelected(e.target.value)}><option value="">Select exit case</option>{exits.map((row) => <option key={row.id} value={row.id}>{row.employee_id} · {row.status}</option>)}</select>{selected ? <div className="inline-actions"><Badge>{letter.data?.letter?.status || "NOT RELEASED"}</Badge><input aria-label="Relieving letter note" placeholder="Note" value={note} onChange={(e) => setNote(e.target.value)} /><Button disabled={Boolean(letter.data?.letter?.status)} onClick={() => act(async () => { await send(`/people/exit-cases/${selected}/relieving-letter/release`, { note }); letter.reload(); }, "Relieving letter released")}>Release letter</Button></div> : <Empty title="Select an exit case" text="Choose an approved exit case to view or release its relieving letter." />}</Panel>;
}
