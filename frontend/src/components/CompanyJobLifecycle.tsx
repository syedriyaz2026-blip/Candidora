import { send } from "../api";
import { Badge, Button, Empty, LoadState, Panel, useAction } from "../ui";
import type { Row } from "../api";

export function CompanyJobLifecycle({
  jobs,
  loading,
  error,
  reloadJobs,
}: {
  jobs: Row[];
  loading: boolean;
  error: string;
  reloadJobs: () => void;
}) {
  const { act, busy } = useAction();
  const controllable = jobs.filter((job) =>
    ["PUBLISHED", "ACTIVE", "PAUSED"].includes(job.lifecycle_status),
  );
  const transition = (job: Row, action: "PAUSE" | "RESUME") =>
    act(
      async () => {
        await send(`/jobs/${job.id}/approval`, {
          action,
          note: `${action === "PAUSE" ? "Paused" : "Resumed"} from company workspace`,
        });
        reloadJobs();
      },
      action === "PAUSE" ? "Job paused" : "Job resumed",
    );

  return (
    <Panel
      title="Job lifecycle controls"
      subtitle="Pause a live posting temporarily or resume a paused posting. Every transition is audited."
    >
      <LoadState loading={loading} error={error} retry={reloadJobs}>
        {controllable.length ? (
          controllable.map((job) => (
            <div className="list-row" key={job.id}>
              <span>
                {job.title} <Badge>{job.lifecycle_status}</Badge>
              </span>
              {["PUBLISHED", "ACTIVE"].includes(job.lifecycle_status) ? (
                <Button
                  variant="ghost"
                  busy={busy}
                  onClick={() => transition(job, "PAUSE")}
                >
                  Pause
                </Button>
              ) : (
                <Button busy={busy} onClick={() => transition(job, "RESUME")}>
                  Resume
                </Button>
              )}
            </div>
          ))
        ) : (
          <Empty
            title="No controllable postings"
            text="Published and paused jobs will appear here."
          />
        )}
      </LoadState>
    </Panel>
  );
}
