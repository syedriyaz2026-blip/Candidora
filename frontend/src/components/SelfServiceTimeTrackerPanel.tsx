import { useState } from "react";
import { send } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";

type Entry = { id: string; work_date: string; hours: number; description: string; status: string };

export function SelfServiceTimeTrackerPanel({ visible }: { visible: boolean }) {
  const entries = useQuery<{ items: Entry[]; enabled: boolean }>(visible ? "/people/self-service/time-tracker" : "");
  const [form, setForm] = useState({ work_date: "", start_at: "", end_at: "", hours: "8", description: "" });
  const { act } = useAction();
  if (!visible) return null;
  return <Panel title="Timesheet" subtitle="Submit a local time-tracker entry for HR review.">{entries.data?.enabled === false ? <Empty title="Time tracking disabled" text="HR has disabled timesheet submission for your profile." /> : <><form className="inline-actions" onSubmit={(event) => { event.preventDefault(); act(async () => { await send("/people/self-service/time-tracker", { work_date: new Date(form.work_date).toISOString(), start_at: new Date(form.start_at).toISOString(), end_at: form.end_at ? new Date(form.end_at).toISOString() : null, hours: Number(form.hours), description: form.description }); setForm({ work_date: "", start_at: "", end_at: "", hours: "8", description: "" }); entries.reload(); }, "Timesheet submitted"); }}><input required type="date" aria-label="Timesheet date" value={form.work_date} onChange={(e) => setForm({ ...form, work_date: e.target.value })} /><input required type="datetime-local" aria-label="Time start" value={form.start_at} onChange={(e) => setForm({ ...form, start_at: e.target.value })} /><input type="datetime-local" aria-label="Time end" value={form.end_at} onChange={(e) => setForm({ ...form, end_at: e.target.value })} /><input required type="number" min="0" max="24" step="0.25" aria-label="Tracked hours" value={form.hours} onChange={(e) => setForm({ ...form, hours: e.target.value })} /><input aria-label="Timesheet description" placeholder="Work description" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /><Button type="submit">Submit timesheet</Button></form>{entries.data?.items?.map((row) => <div className="list-row" key={row.id}><span>{new Date(row.work_date).toLocaleDateString()} · {row.hours} hours</span><Badge>{row.status}</Badge></div>)}</>}</Panel>;
}
