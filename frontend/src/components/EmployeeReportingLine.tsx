import { useEffect, useState } from "react";
import { send } from "../api";
import { Button, Empty, Panel, useAction, useQuery } from "../ui";
import type { Row } from "../api";

export function EmployeeReportingLine({ visible }: { visible: boolean }) {
  const employees = useQuery<{ items: Row[] }>(visible ? "/people/employees" : "");
  const [selected, setSelected] = useState("");
  const [manager, setManager] = useState("");
  const { act } = useAction();
  const employee = employees.data?.items?.find((row) => row.id === selected);
  useEffect(() => {
    setManager(employee?.manager_id || "");
  }, [employee]);
  if (!visible) return null;
  return (
    <Panel title="Reporting lines" subtitle="Connect each employee to an organization-scoped manager; changes are audited.">
      {employees.data?.items?.length ? (
        <form
          className="inline-actions"
          onSubmit={(event) => {
            event.preventDefault();
            act(async () => {
              await send(`/people/employees/${selected}`, { manager_id: manager || null }, "PATCH");
              employees.reload();
            }, "Reporting line updated");
          }}
        >
          <select required aria-label="Reporting line employee" value={selected} onChange={(event) => setSelected(event.target.value)}>
            <option value="">Select employee</option>
            {employees.data.items.map((row) => (
              <option key={row.id} value={row.id}>
                {row.employee_number} · {row.position_title || "Employee"}
              </option>
            ))}
          </select>
          <select aria-label="Employee manager" value={manager} onChange={(event) => setManager(event.target.value)}>
            <option value="">No manager</option>
            {employees.data.items
              .filter((row) => row.id !== selected)
              .map((row) => (
                <option key={row.id} value={row.id}>
                  {row.employee_number}
                </option>
              ))}
          </select>
          <Button type="submit" disabled={!employee}>
            Save reporting line
          </Button>
        </form>
      ) : (
        <Empty title="No employees" text="Create employees before assigning reporting lines." />
      )}
    </Panel>
  );
}
