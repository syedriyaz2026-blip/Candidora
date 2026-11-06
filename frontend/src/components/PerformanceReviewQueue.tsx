import { send } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";
import type { Row } from "../api";

export function PerformanceReviewQueue({ visible }: { visible: boolean }) {
  const reviews = useQuery<{ items: Row[] }>(visible ? "/people/performance/reviews" : "");
  const { act } = useAction();
  if (!visible) return null;
  return (
    <Panel title="Performance review queue" subtitle="Review progress is tracked by employee and follows draft, submitted, and acknowledged states.">
      {reviews.data?.items?.length ? (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Employee</th>
                <th>Cycle</th>
                <th>Rating</th>
                <th>Status</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {reviews.data.items.map((row) => (
                <tr key={row.id}>
                  <td>{row.employee_number}</td>
                  <td>{row.cycle_id}</td>
                  <td>{row.rating ?? "—"}</td>
                  <td>
                    <Badge>{row.status}</Badge>
                  </td>
                  <td>
                    {row.status === "DRAFT" ? (
                      <Button
                        onClick={() =>
                          act(async () => {
                            await send(
                              `/people/performance/reviews/${row.id}`,
                              {
                                goals: row.goals || {},
                                rating: row.rating,
                                status: "SUBMITTED",
                              },
                              "PATCH",
                            );
                            reviews.reload();
                          }, "Review submitted")
                        }
                      >
                        Submit
                      </Button>
                    ) : row.status === "SUBMITTED" && row.rating != null ? (
                      <Button
                        onClick={() =>
                          act(async () => {
                            await send(
                              `/people/performance/reviews/${row.id}`,
                              {
                                goals: row.goals || {},
                                rating: row.rating,
                                status: "ACKNOWLEDGED",
                              },
                              "PATCH",
                            );
                            reviews.reload();
                          }, "Review acknowledged")
                        }
                      >
                        Acknowledge
                      </Button>
                    ) : (
                      "—"
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <Empty title="No performance reviews" text="Create a review to begin the performance workflow." />
      )}
    </Panel>
  );
}
