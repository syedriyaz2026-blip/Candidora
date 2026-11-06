import { useState } from "react";
import { send } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";
import type { Row } from "../api";

export function EmployeeDetailsOperationsPanel({ visible, employees }: { visible: boolean; employees: Row[] }) {
  const [selected, setSelected] = useState("");
  const [number, setNumber] = useState("");
  const [career, setCareer] = useState("");
  const [custom, setCustom] = useState("{}");
  const detail = useQuery<any>(visible && selected ? `/people/employees/${selected}/career-transactions` : "");
  const mandatory = useQuery<any>(visible && selected ? `/people/employees/${selected}/mandatory-activity-status` : "");
  const { act } = useAction();
  if (!visible) return null;
  return (
    <Panel title="Employee details operations" subtitle="Maintain local career history, employee number, joining kit, and checklist records.">
      <select
        aria-label="Employee detail employee"
        value={selected}
        onChange={(e) => {
          setSelected(e.target.value);
          const row = employees.find((item) => item.id === e.target.value);
          setNumber(row?.employee_number || "");
        }}
      >
        <option value="">Select employee</option>
        {employees.map((row) => (
          <option key={row.id} value={row.id}>
            {row.employee_number}
          </option>
        ))}
      </select>
      {selected ? (
        <>
          <form
            className="inline-actions"
            onSubmit={(event) => {
              event.preventDefault();
              act(async () => {
                await send(`/people/employees/${selected}/employee-number`, { employee_number: number }, "PUT");
              }, "Employee number updated");
            }}
          >
            <input required aria-label="Employee number update" value={number} onChange={(e) => setNumber(e.target.value)} />
            <Button type="submit">Update number</Button>
            <Button
              type="button"
              variant="secondary"
              onClick={() =>
                act(async () => {
                  await send(`/people/employees/${selected}/joining-kit`, {
                    documents: [],
                  });
                }, "Joining kit released")
              }
            >
              Release joining kit
            </Button>
          </form>
          <form
            className="inline-actions"
            onSubmit={(event) => {
              event.preventDefault();
              act(async () => {
                let value: any;
                try {
                  value = JSON.parse(custom);
                } catch {
                  throw new Error("Custom parameters must be valid JSON");
                }
                await send(`/people/employees/${selected}/custom-parameters`, value);
              }, "Custom parameters saved");
            }}
          >
            <input aria-label="Employee custom parameters" placeholder="Custom parameters JSON" value={custom} onChange={(e) => setCustom(e.target.value)} />
            <Button type="submit">Save dynamic fields</Button>
          </form>
          <div className="list-row">
            <span>Mandatory activities</span>
            <Badge>{mandatory.data?.complete ? "COMPLETE" : `${mandatory.data?.items?.length || 0} tracked`}</Badge>
            <Button
              variant="ghost"
              onClick={() =>
                act(async () => {
                  const items = mandatory.data?.items?.length
                    ? mandatory.data.items.map((item: any) => ({
                        ...item,
                        status: "COMPLETED",
                      }))
                    : [
                        {
                          code: "HR_REVIEW",
                          name: "HR review",
                          status: "COMPLETED",
                        },
                      ];
                  await send(`/people/employees/${selected}/mandatory-activity-status`, { items }, "PUT");
                  mandatory.reload();
                }, "Mandatory activities updated")
              }
            >
              Mark complete
            </Button>
          </div>
          <form
            className="inline-actions"
            onSubmit={(event) => {
              event.preventDefault();
              act(async () => {
                await send(`/people/employees/${selected}/career-transactions`, { type: "HR_UPDATE", details: { note: career } });
                setCareer("");
                detail.reload();
              }, "Career transaction saved");
            }}
          >
            <input required aria-label="Career transaction note" placeholder="Career transaction note" value={career} onChange={(e) => setCareer(e.target.value)} />
            <Button type="submit">Add career event</Button>
          </form>
          {detail.data?.items?.length ? (
            detail.data.items.map((item: any) => (
              <div className="list-row" key={item.id}>
                <span>
                  {item.type} · {item.details?.note || "Career event"}
                </span>
                <Badge>{new Date(item.created_at).toLocaleDateString()}</Badge>
              </div>
            ))
          ) : (
            <Empty title="No career transactions" text="Add a local career event for this employee." />
          )}
        </>
      ) : (
        <Empty title="Select an employee" text="Choose an employee to manage employee-detail operations." />
      )}
    </Panel>
  );
}
