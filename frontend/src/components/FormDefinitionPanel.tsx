import { useState } from "react";
import { send } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";
import type { Row } from "../api";
export function FormDefinitionPanel({ visible }: { visible: boolean }) {
  const forms = useQuery<{ items: Row[] }>(visible ? "/forms" : "");
  const [form, setForm] = useState({
    code: "",
    name: "",
    description: "",
    fields: "[]",
    validations: "{}",
    transitions: "[]",
  });
  const [selected, setSelected] = useState<Row | null>(null);
  const [values, setValues] = useState("{}");
  const submissions = useQuery<{ items: Row[] }>(selected ? `/forms/${selected.id}/submissions` : "");
  const { act } = useAction();
  if (!visible) return null;
  return (
    <Panel title="Dynamic forms" subtitle="Define reusable local forms, fields, validations, and workflow transitions.">
      <form
        className="inline-actions"
        onSubmit={(event) => {
          event.preventDefault();
          act(async () => {
            const fields = JSON.parse(form.fields);
            const validations = JSON.parse(form.validations);
            const transitions = JSON.parse(form.transitions);
            await send("/forms", { ...form, fields, validations, transitions }, "PUT");
            setForm({
              code: "",
              name: "",
              description: "",
              fields: "[]",
              validations: "{}",
              transitions: "[]",
            });
            forms.reload();
          }, "Form definition saved");
        }}
      >
        <input required placeholder="Code" aria-label="Form code" value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} />
        <input required placeholder="Name" aria-label="Form name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
        <input placeholder="Description" aria-label="Form description" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
        <input required placeholder='Fields JSON: [{"name":"amount","type":"number"}]' aria-label="Form fields" value={form.fields} onChange={(e) => setForm({ ...form, fields: e.target.value })} />
        <input placeholder="Validations JSON" aria-label="Form validations" value={form.validations} onChange={(e) => setForm({ ...form, validations: e.target.value })} />
        <input placeholder="Transitions JSON" aria-label="Form transitions" value={form.transitions} onChange={(e) => setForm({ ...form, transitions: e.target.value })} />
        <Button type="submit">Save form</Button>
      </form>
      {forms.data?.items?.length ? (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Code</th>
                <th>Name</th>
                <th>Fields</th>
                <th>Status</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {forms.data.items.map((row) => (
                <tr key={row.id}>
                  <td>{row.code}</td>
                  <td>{row.name}</td>
                  <td>{row.fields?.length || 0}</td>
                  <td>
                    <Badge>{row.active ? "ACTIVE" : "ARCHIVED"}</Badge>
                  </td>
                  <td>
                    <Button variant="ghost" onClick={() => setSelected(row)}>
                      Submissions
                    </Button>
                    {row.active && (
                      <Button
                        variant="ghost"
                        onClick={() =>
                          act(async () => {
                            await send(`/forms/${row.id}`, {}, "DELETE");
                            forms.reload();
                          }, "Form archived")
                        }
                      >
                        Archive
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <Empty title="No form definitions" text="Create a form schema to start a configurable workflow." />
      )}
      {selected && (
        <Panel title={`Submit ${selected.name}`} subtitle="Validate and submit a JSON payload against the configured fields.">
          <form
            className="inline-actions"
            onSubmit={(event) => {
              event.preventDefault();
              act(async () => {
                await send(`/forms/${selected.id}/submissions`, {
                  values: JSON.parse(values),
                });
                setValues("{}");
                submissions.reload();
              }, "Form submitted");
            }}
          >
            <input aria-label="Form submission values" placeholder='Values JSON: {"amount":100}' value={values} onChange={(e) => setValues(e.target.value)} />
            <Button type="submit">Submit</Button>
            <Button type="button" variant="ghost" onClick={() => setSelected(null)}>
              Close
            </Button>
          </form>
          {submissions.data?.items?.map((item) => (
            <div className="list-row" key={item.id}>
              <span>{JSON.stringify(item.values)}</span>
              <Badge>{item.status}</Badge>
            </div>
          ))}
        </Panel>
      )}
    </Panel>
  );
}
