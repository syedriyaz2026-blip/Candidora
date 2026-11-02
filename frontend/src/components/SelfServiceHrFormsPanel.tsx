import { Empty, Panel, useQuery } from "../ui";

type Form = { id: string; code: string; name: string; description: string; category: string; fields: unknown[] };

export function SelfServiceHrFormsPanel({ visible }: { visible: boolean }) {
  const forms = useQuery<{ items: Form[] }>(visible ? "/people/self-service/hr-forms" : "");
  if (!visible) return null;
  return <Panel title="HR forms and guidelines" subtitle="Active local HR forms, policies, and guideline definitions available to employees.">{forms.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Category</th><th>Name</th><th>Description</th><th>Fields</th></tr></thead><tbody>{forms.data.items.map((form) => <tr key={form.id}><td>{form.category}</td><td>{form.name}</td><td>{form.description || "—"}</td><td>{form.fields?.length || 0}</td></tr>)}</tbody></table></div> : <Empty title="No HR forms" text="HR forms and guidelines will appear here when published." />}</Panel>;
}
