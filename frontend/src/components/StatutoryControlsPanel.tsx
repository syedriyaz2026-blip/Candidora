import { useState } from "react";
import { send } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";
import type { Row } from "../api";

export function StatutoryControlsPanel({ visible }: { visible: boolean }) {
  const years = useQuery<{ items: Row[] }>(visible ? "/statutory/financial-years" : "");
  const exclusions = useQuery<{ items: Row[] }>(visible ? "/statutory/location-exclusions" : "");
  const [year, setYear] = useState("");
  const { act } = useAction();
  if (!visible) return null;
  return (
    <Panel title="Statutory controls" subtitle="Maintain local financial years and exclude locations from statutory processing.">
      <form
        className="inline-actions"
        onSubmit={(event) => {
          event.preventDefault();
          act(async () => {
            await send(
              "/statutory/financial-years",
              {
                start_year: Number(year),
                active: true,
              },
              "PUT",
            );
            setYear("");
            years.reload();
          }, "Financial year saved");
        }}
      >
        <input required type="number" min="2000" max="2100" aria-label="Financial year" placeholder="Start year" value={year} onChange={(e) => setYear(e.target.value)} />
        <Button type="submit">Add financial year</Button>
      </form>
      {years.data?.items?.length ? (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Financial year</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {years.data.items.map((item) => (
                <tr key={item.start_year}>
                  <td>{item.label}</td>
                  <td>
                    <Badge>{item.active ? "ACTIVE" : "INACTIVE"}</Badge>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <Empty title="No financial years" text="Add a statutory financial year to begin local payroll period administration." />
      )}
      {exclusions.data?.items?.length ? (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Location</th>
                <th>Excluded</th>
                <th>Reason</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {exclusions.data.items.map((item) => (
                <tr key={item.location_id}>
                  <td>
                    {item.code} — {item.name}
                  </td>
                  <td>
                    <Badge>{item.excluded ? "EXCLUDED" : "INCLUDED"}</Badge>
                  </td>
                  <td>{item.reason || "—"}</td>
                  <td>
                    <Button
                      variant="ghost"
                      onClick={() =>
                        act(
                          async () => {
                            await send(
                              "/statutory/location-exclusions",
                              {
                                location_id: item.location_id,
                                excluded: !item.excluded,
                                reason: item.reason,
                              },
                              "PUT",
                            );
                            exclusions.reload();
                          },
                          item.excluded ? "Location included" : "Location excluded",
                        )
                      }
                    >
                      {item.excluded ? "Include" : "Exclude"}
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </Panel>
  );
}
