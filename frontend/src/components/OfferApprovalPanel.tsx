import { useState } from "react";
import { send } from "../api";
import type { Row } from "../api";
import { Badge, Button, LoadState, useAction, useQuery } from "../ui";

export function OfferApprovalPanel({ applicationId }: { applicationId: string }) {
  const approvals = useQuery<Row>(`/company/applications/${applicationId}/offer/approvals`);
  const { act, busy } = useAction();
  const [note, setNote] = useState("");
  const current = approvals.data?.items?.find((item: Row) => item.status === "PENDING");
  if (!current && approvals.data?.approval_status === "APPROVED") return <Badge>Offer approved</Badge>;
  return <LoadState loading={approvals.loading} error={approvals.error} retry={approvals.reload}>
    {approvals.data ? <div className="stack-sm">
      <Badge>{approvals.data.approval_status || "PENDING"}</Badge>
      {current && <>
        <span className="muted">Awaiting {String(current.stage).replaceAll("_", " ").toLowerCase()}</span>
        <input aria-label={`Approval note ${applicationId}`} placeholder="Decision note" value={note} onChange={(event) => setNote(event.target.value)} />
        <div className="inline-actions">
          <Button busy={busy} onClick={() => act(async () => { await send(`/company/applications/${applicationId}/offer/approvals/${current.id}`, { decision: "APPROVE", note }); approvals.reload(); }, "Offer stage approved")}>Approve</Button>
          <Button variant="ghost" busy={busy} onClick={() => act(async () => { await send(`/company/applications/${applicationId}/offer/approvals/${current.id}`, { decision: "REJECT", note }); approvals.reload(); }, "Offer stage rejected")}>Reject</Button>
        </div>
      </>}
    </div> : null}
  </LoadState>;
}
