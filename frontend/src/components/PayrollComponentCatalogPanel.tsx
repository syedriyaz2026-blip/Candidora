import { useState } from "react";
import { send } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";

type Component = { code: string; name: string; formula: string; active: boolean };

export function PayrollComponentCatalogPanel({ visible }: { visible: boolean }) {
  const components = useQuery<{ items: Component[] }>(visible ? "/people/payroll/components" : "");
  const { act } = useAction();
  const [form, setForm] = useState({ code: "", name: "", formula: "basic" });
  if (!visible) return null;
  return <Panel title="Payroll component catalog" subtitle="Define organization-scoped arithmetic payroll components for local payroll runs.">
    <form className="inline-actions" onSubmit={(event) => { event.preventDefault(); act(async () => { await send("/people/payroll/components", form, "PUT"); setForm({ code: "", name: "", formula: "basic" }); components.reload(); }, "Payroll component saved"); }}><input required placeholder="Code" aria-label="Payroll component code" value={form.code} onChange={(event) => setForm({ ...form, code: event.target.value })} /><input required placeholder="Name" aria-label="Payroll component name" value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} /><input required placeholder="Formula" aria-label="Payroll component formula" value={form.formula} onChange={(event) => setForm({ ...form, formula: event.target.value })} /><Button type="submit">Save component</Button></form>
    {components.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Code</th><th>Name</th><th>Formula</th><th>Status</th></tr></thead><tbody>{components.data.items.map((item) => <tr key={item.code}><td>{item.code}</td><td>{item.name}</td><td>{item.formula}</td><td><Badge>{item.active ? "ACTIVE" : "INACTIVE"}</Badge></td></tr>)}</tbody></table></div> : <Empty title="No payroll components" text="Add a component definition to reuse it in local payroll formulas." />}
  </Panel>;
}
