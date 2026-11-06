import { useEffect, useState } from "react";
import { send } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";
import type { Row } from "../api";

export function EmployeeProfileEditor({ visible }: { visible: boolean }) {
  const employees = useQuery<{ items: Row[] }>(visible ? "/people/employees" : "");
  const [selected, setSelected] = useState("");
  const [status, setStatus] = useState("ONBOARDING");
  const [profile, setProfile] = useState("{}");
  const { act } = useAction();
  const employee = employees.data?.items?.find((row) => row.id === selected);
  const detail = useQuery<{ employee: Row }>(selected ? `/people/employees/${selected}` : "");
  const ctc = useQuery<{
    currency: string;
    monthly_gross: number;
    monthly_deductions: number;
    monthly_net: number;
    annual_ctc: number;
    effective_from: string | null;
  }>(selected ? `/people/employees/${selected}/ctc` : "");
  useEffect(() => {
    if (employee) setStatus(employee.status);
    if (detail.data?.employee) setProfile(JSON.stringify(detail.data.employee.profile || {}));
  }, [employee, detail.data]);
  if (!visible) return null;
  return (
    <Panel title="Employee profile editor" subtitle="Update lifecycle status and profile metadata; changes are audited.">
      {employees.data?.items?.length ? (
        <>
          <form
            className="inline-actions"
            onSubmit={(event) => {
              event.preventDefault();
              act(async () => {
                let parsed: Record<string, unknown>;
                try {
                  parsed = JSON.parse(profile);
                } catch {
                  throw new Error("Profile must be valid JSON");
                }
                await send(`/people/employees/${selected}`, { status, profile: parsed }, "PATCH");
                employees.reload();
                detail.reload();
                ctc.reload();
              }, "Employee profile updated");
            }}
          >
            <select required aria-label="Edit employee" value={selected} onChange={(event) => setSelected(event.target.value)}>
              <option value="">Select employee</option>
              {employees.data.items.map((row) => (
                <option key={row.id} value={row.id}>
                  {row.employee_number} · {row.status}
                </option>
              ))}
            </select>
            <select aria-label="Employee status" value={status} onChange={(event) => setStatus(event.target.value)}>
              <option value="ONBOARDING">Onboarding</option>
              <option value="ACTIVE">Active</option>
              <option value="EXIT_PENDING">Exit pending</option>
              <option value="EXITED">Exited</option>
            </select>
            <input aria-label="Employee profile JSON" placeholder='Profile JSON: {"phone":"..."}' value={profile} onChange={(event) => setProfile(event.target.value)} />
            <Button type="submit" disabled={!employee}>
              Save profile
            </Button>
          </form>
          {selected && ctc.data && (
            <div className="list-row">
              <span>
                Current CTC · {ctc.data.currency} {ctc.data.monthly_gross.toLocaleString()} monthly gross · {ctc.data.annual_ctc.toLocaleString()} annual
              </span>
              <Badge>Net {ctc.data.monthly_net.toLocaleString()}</Badge>
            </div>
          )}
        </>
      ) : (
        <Empty title="No employees" text="Create an employee before editing a profile." />
      )}
    </Panel>
  );
}
