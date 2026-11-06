import { useState } from "react";
import { send } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";
import type { Row } from "../api";

export function StatutoryLawDetailsPanel({ visible }: { visible: boolean }) {
  const rows = useQuery<{ items: Row[] }>(visible ? "/statutory/company-law-details" : "");
  const [form, setForm] = useState({
    location_id: "",
    location_code: "",
    location_name: "",
    state: "ALL",
    financial_year: "",
    laws: "[]",
  });
  const { act } = useAction();
  if (!visible) return null;
  return (
    <Panel title="Company-wise statutory laws" subtitle="Configure local statutory laws by establishment location and financial year.">
      <form
        className="inline-actions"
        onSubmit={(event) => {
          event.preventDefault();
          act(async () => {
            let laws: unknown;
            try {
              laws = JSON.parse(form.laws);
            } catch {
              throw new Error("Laws must be valid JSON");
            }
            await send(
              "/statutory/company-law-details",
              {
                ...form,
                financial_year: form.financial_year ? Number(form.financial_year) : null,
                laws,
              },
              "PUT",
            );
            setForm({
              location_id: "",
              location_code: "",
              location_name: "",
              state: "ALL",
              financial_year: "",
              laws: "[]",
            });
            rows.reload();
          }, "Company law details saved");
        }}
      >
        <input required aria-label="Law location id" placeholder="Location ID" value={form.location_id} onChange={(e) => setForm({ ...form, location_id: e.target.value })} />
        <input required aria-label="Law location code" placeholder="Location code" value={form.location_code} onChange={(e) => setForm({ ...form, location_code: e.target.value })} />
        <input required aria-label="Law location name" placeholder="Location name" value={form.location_name} onChange={(e) => setForm({ ...form, location_name: e.target.value })} />
        <input aria-label="Law financial year" type="number" placeholder="Financial year" value={form.financial_year} onChange={(e) => setForm({ ...form, financial_year: e.target.value })} />
        <input aria-label="Law list JSON" placeholder='Laws JSON: [{"code":"PF","enabled":true}]' value={form.laws} onChange={(e) => setForm({ ...form, laws: e.target.value })} />
        <Button type="submit">Save law configuration</Button>
      </form>
      {rows.data?.items?.length ? (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Location</th>
                <th>State</th>
                <th>Financial year</th>
                <th>Laws</th>
              </tr>
            </thead>
            <tbody>
              {rows.data.items.map((row) => (
                <tr key={row.id}>
                  <td>
                    {row.location_code} — {row.location_name}
                  </td>
                  <td>{row.state}</td>
                  <td>{row.financial_year || "All"}</td>
                  <td>
                    <Badge>{(row.laws || []).length} configured</Badge>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <Empty title="No company law configurations" text="Save a location-specific statutory law configuration to begin." />
      )}
    </Panel>
  );
}
