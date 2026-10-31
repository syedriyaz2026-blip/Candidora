import { useState } from "react";
import { send } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";
import type { Row } from "../api";

export function StatutoryConfigurationPanel({ visible }: { visible: boolean }) {
  const configurations = useQuery<{ items: Row[] }>(visible ? "/statutory/configurations" : "");
  const [form, setForm] = useState({ config_type: "LAW", code: "", name: "", state: "ALL", settings: "{}" });
  const { act } = useAction();
  if (!visible) return null;
  return <Panel title="Statutory configuration" subtitle="Maintain organization-scoped establishment, law, act, form, location, and holiday settings.">
    <form className="inline-actions" onSubmit={(event) => { event.preventDefault(); act(async () => { let settings: Record<string, unknown>; try { settings = JSON.parse(form.settings); } catch { throw new Error("Settings must be valid JSON"); } await send("/statutory/configurations", { ...form, settings }); setForm({ config_type: "LAW", code: "", name: "", state: "ALL", settings: "{}" }); configurations.reload(); }, "Statutory configuration saved"); }}>
      <select aria-label="Statutory configuration type" value={form.config_type} onChange={(event) => setForm({ ...form, config_type: event.target.value })}><option value="ESTABLISHMENT">Establishment</option><option value="LAW">Law</option><option value="ACT">Act</option><option value="FORM">Form</option><option value="LOCATION">Location</option><option value="HOLIDAY">Holiday</option></select>
      <input required aria-label="Statutory configuration code" placeholder="Code" value={form.code} onChange={(event) => setForm({ ...form, code: event.target.value })} />
      <input required aria-label="Statutory configuration name" placeholder="Name" value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} />
      <input aria-label="Statutory configuration state" placeholder="State / ALL" value={form.state} onChange={(event) => setForm({ ...form, state: event.target.value })} />
      <input aria-label="Statutory configuration settings" placeholder='Settings JSON' value={form.settings} onChange={(event) => setForm({ ...form, settings: event.target.value })} />
      <Button type="submit">Save configuration</Button>
    </form>
    {configurations.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Type</th><th>Code</th><th>Name</th><th>State</th><th>Status</th></tr></thead><tbody>{configurations.data.items.map((row) => <tr key={row.id}><td>{row.config_type}</td><td>{row.code}</td><td>{row.name}</td><td>{row.state}</td><td><Badge>{row.active ? "ACTIVE" : "INACTIVE"}</Badge></td></tr>)}</tbody></table></div> : <Empty title="No statutory configurations" text="Add a law, act, form, establishment, location, or holiday configuration." />}
  </Panel>;
}
