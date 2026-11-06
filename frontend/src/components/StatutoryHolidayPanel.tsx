import { useState } from "react";
import { send } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";
import type { Row } from "../api";

export function StatutoryHolidayPanel({ visible }: { visible: boolean }) {
  const holidays = useQuery<{ items: Row[] }>(visible ? "/statutory/holidays" : "");
  const [form, setForm] = useState({
    holiday_date: "",
    name: "",
    state: "ALL",
  });
  const { act } = useAction();
  if (!visible) return null;
  return (
    <Panel title="Holiday calendar" subtitle="Maintain organization-scoped statutory holidays by date and state.">
      <form
        className="inline-actions"
        onSubmit={(event) => {
          event.preventDefault();
          act(async () => {
            await send(
              "/statutory/holidays",
              {
                ...form,
                holiday_date: new Date(`${form.holiday_date}T00:00:00`).toISOString(),
              },
              "PUT",
            );
            setForm({ holiday_date: "", name: "", state: "ALL" });
            holidays.reload();
          }, "Holiday saved");
        }}
      >
        <input required type="date" aria-label="Holiday date" value={form.holiday_date} onChange={(event) => setForm({ ...form, holiday_date: event.target.value })} />
        <input required aria-label="Holiday name" placeholder="Holiday name" value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} />
        <input aria-label="Holiday state" placeholder="State / ALL" value={form.state} onChange={(event) => setForm({ ...form, state: event.target.value })} />
        <Button type="submit">Save holiday</Button>
      </form>
      {holidays.data?.items?.length ? (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Date</th>
                <th>Name</th>
                <th>State</th>
                <th>Status</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {holidays.data.items.map((row) => (
                <tr key={row.id}>
                  <td>{new Date(row.holiday_date).toLocaleDateString()}</td>
                  <td>{row.name}</td>
                  <td>{row.state}</td>
                  <td>
                    <Badge>{row.active ? "ACTIVE" : "INACTIVE"}</Badge>
                  </td>
                  <td>
                    {row.active && (
                      <Button
                        variant="ghost"
                        onClick={() =>
                          act(async () => {
                            await send(`/statutory/holidays/${row.id}`, {}, "DELETE");
                            holidays.reload();
                          }, "Holiday archived")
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
        <Empty title="No holidays" text="Add statutory holidays for the organization calendar." />
      )}
    </Panel>
  );
}
