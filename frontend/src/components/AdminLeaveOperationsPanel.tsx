import { useState } from "react";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";
import { send } from "../api";
import type { Row } from "../api";

export function AdminLeaveOperationsPanel({ visible }: { visible: boolean }) {
  const [status, setStatus] = useState("PENDING");
  const report = useQuery<{ items: Row[] }>(visible ? `/people/leave/reports/consolidated${status ? `?status=${encodeURIComponent(status)}` : ""}` : "");
  const settings = useQuery<Row>(visible ? "/people/leave/admin-settings" : "");
  const { act } = useAction();
  if (!visible) return null;
  return (
    <>
      <Panel title="Admin leave operations" subtitle="Review consolidated local leave transactions and update administrative decisions.">
        <div className="inline-actions">
          <select aria-label="Leave report status" value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">All statuses</option>
            <option>PENDING</option>
            <option>APPROVED</option>
            <option>REJECTED</option>
            <option>CANCELLED</option>
          </select>
          <Button
            onClick={() => {
              report.reload();
            }}
          >
            Refresh report
          </Button>
        </div>
        {report.data?.items?.length ? (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Employee</th>
                  <th>Type</th>
                  <th>Dates</th>
                  <th>Days</th>
                  <th>Status</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {report.data.items.map((row: Row) => (
                  <tr key={row.id}>
                    <td>{row.employee_number}</td>
                    <td>{row.leave_type}</td>
                    <td>
                      {new Date(row.start_date).toLocaleDateString()} – {new Date(row.end_date).toLocaleDateString()}
                    </td>
                    <td>{row.days}</td>
                    <td>
                      <Badge>{row.status}</Badge>
                    </td>
                    <td>
                      <div className="inline-actions">
                        <Button
                          onClick={() =>
                            act(async () => {
                              await send(`/people/leave/requests/${row.id}/admin`, { status: "APPROVED" }, "PUT");
                              report.reload();
                            }, "Leave approved")
                          }
                        >
                          Approve
                        </Button>
                        <Button
                          variant="ghost"
                          onClick={() =>
                            act(async () => {
                              await send(`/people/leave/requests/${row.id}/admin`, { status: "REJECTED" }, "PUT");
                              report.reload();
                            }, "Leave rejected")
                          }
                        >
                          Reject
                        </Button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty title="No leave transactions" text="Administrative leave transactions will appear here." />
        )}
      </Panel>
      <Panel title="Leave administration settings" subtitle="Persist categories, schemes, and year options in the local organization database.">
        <div className="list-row">
          <span>Categories</span>
          <strong>{(settings.data?.categories || []).length}</strong>
        </div>
        <div className="list-row">
          <span>Schemes</span>
          <strong>{(settings.data?.schemes || []).length}</strong>
        </div>
        <div className="list-row">
          <span>Current year</span>
          <strong>{settings.data?.options?.year || "—"}</strong>
        </div>
      </Panel>
    </>
  );
}
