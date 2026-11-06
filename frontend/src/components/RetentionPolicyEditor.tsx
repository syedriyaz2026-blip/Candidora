import { useState } from "react";
import { send } from "../api";
import type { Row } from "../api";
import { Button, Empty, Panel, useAction, useQuery } from "../ui";

export function RetentionPolicyEditor({ visible = true }: { visible?: boolean }) {
  const policies = useQuery<{ items: Row[] }>(visible ? "/people/retention-policies" : "");
  const [form, setForm] = useState({
    data_category: "employee_documents",
    retention_days: "365",
    auto_delete: true,
    legal_hold_exempt: false,
    description: "",
  });
  const { act } = useAction();
  if (!visible) return null;
  return (
    <Panel title="Retention policy" subtitle="Define how long HR data is retained. Legal holds remain authoritative over automatic deletion.">
      <form
        className="inline-actions"
        onSubmit={(event) => {
          event.preventDefault();
          act(async () => {
            await send("/people/retention-policies", { ...form, retention_days: Number(form.retention_days) }, "PUT");
            policies.reload();
          }, "Retention policy saved");
        }}
      >
        <input required pattern="[a-z][a-z0-9_.-]*" aria-label="Retention data category" placeholder="Data category" value={form.data_category} onChange={(event) => setForm({ ...form, data_category: event.target.value })} />
        <input required type="number" min="30" max="3650" aria-label="Retention days" value={form.retention_days} onChange={(event) => setForm({ ...form, retention_days: event.target.value })} />
        <label>
          <input type="checkbox" checked={form.auto_delete} onChange={(event) => setForm({ ...form, auto_delete: event.target.checked })} /> Automatic deletion
        </label>
        <label>
          <input type="checkbox" checked={form.legal_hold_exempt} onChange={(event) => setForm({ ...form, legal_hold_exempt: event.target.checked })} /> Legal-hold exempt
        </label>
        <input aria-label="Retention description" placeholder="Description" value={form.description} onChange={(event) => setForm({ ...form, description: event.target.value })} />
        <Button type="submit">Save policy</Button>
      </form>
      {policies.data?.items?.length ? (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Category</th>
                <th>Days</th>
                <th>Auto-delete</th>
                <th>Legal hold</th>
              </tr>
            </thead>
            <tbody>
              {policies.data.items.map((row) => (
                <tr key={row.id}>
                  <td>{row.data_category}</td>
                  <td>{row.retention_days}</td>
                  <td>{row.auto_delete ? "Yes" : "No"}</td>
                  <td>{row.legal_hold_exempt ? "Exempt" : "Protected"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <Empty title="No retention policies" text="Add a policy for employee documents, payroll, applications, or other HR data." />
      )}
    </Panel>
  );
}
