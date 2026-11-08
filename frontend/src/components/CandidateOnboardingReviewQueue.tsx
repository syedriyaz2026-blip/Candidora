import { send } from "../api";
import type { Row } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";

export function CandidateOnboardingReviewQueue({ visible = true }: { visible?: boolean }) {
  const cases = useQuery<{ items: Row[] }>(visible ? "/people/candidate-onboarding?status=UNDER_REVIEW" : "");
  const { act, busy } = useAction();
  if (!visible) return null;
  return <Panel title="Candidate onboarding review" subtitle="Review each submitted item before the employee record can be activated.">
    {cases.data?.items?.length ? <div className="stack-list">{cases.data.items.map((item) => <div className="list-row" key={item.id}>
      <span><strong>{item.candidate?.name || item.candidate_user_id}</strong><small>{item.candidate?.email || ""} · {item.progress?.completed || 0}/{item.progress?.total || 0} items ready</small></span>
      <div className="inline-actions">{item.required_items?.slice(0, 4).map((itemKey: string) => <span className="inline-actions" key={itemKey}><Badge>{item.item_status?.[itemKey] || "NOT_STARTED"}</Badge><Button variant="ghost" busy={busy} onClick={() => act(async () => { await send(`/people/candidate-onboarding/${item.id}/items/${itemKey}/review`, { status: "ACCEPTED", note: "Reviewed by HR." }); cases.reload(); }, `${itemKey.replaceAll("_", " ")} approved`)}>Approve</Button></span>)}</div>
    </div>)}</div> : <Empty title="No candidate cases awaiting review" text="Submitted candidate onboarding cases will appear here." />}
  </Panel>;
}
