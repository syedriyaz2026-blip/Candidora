import { useState } from "react";
import { send } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";
import type { Row } from "../api";

export function StatutoryLocationPanel({ visible }: { visible: boolean }) {
  const locations = useQuery<{ items: Row[] }>(visible ? "/statutory/locations" : "");
  const [form, setForm] = useState({
    code: "",
    name: "",
    state: "",
    address: "",
  });
  const { act } = useAction();
  if (!visible) return null;
  return (
    <Panel title="Statutory locations" subtitle="Manage local establishment locations used by compliance workflows.">
      <form
        className="inline-actions"
        onSubmit={(event) => {
          event.preventDefault();
          act(async () => {
            await send("/statutory/locations", form, "PUT");
            setForm({ code: "", name: "", state: "", address: "" });
            locations.reload();
          }, "Statutory location saved");
        }}
      >
        <input required placeholder="Code" aria-label="Statutory location code" value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} />
        <input required placeholder="Name" aria-label="Statutory location name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
        <input placeholder="State" aria-label="Statutory location state" value={form.state} onChange={(e) => setForm({ ...form, state: e.target.value })} />
        <input placeholder="Address" aria-label="Statutory location address" value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} />
        <Button type="submit">Save location</Button>
      </form>
      {locations.data?.items?.length ? (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Code</th>
                <th>Name</th>
                <th>State</th>
                <th>Address</th>
                <th>Status</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {locations.data.items.map((row) => (
                <tr key={row.id}>
                  <td>{row.code}</td>
                  <td>{row.name}</td>
                  <td>{row.state || "—"}</td>
                  <td>{row.address || "—"}</td>
                  <td>
                    <Badge>{row.active ? "ACTIVE" : "ARCHIVED"}</Badge>
                  </td>
                  <td>
                    <Button
                      variant="ghost"
                      onClick={() =>
                        act(async () => {
                          await send(`/statutory/locations/${row.id}`, {}, "DELETE");
                          locations.reload();
                        }, "Location archived")
                      }
                    >
                      Archive
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <Empty title="No statutory locations" text="Add a location to prepare compliance administration." />
      )}
    </Panel>
  );
}
