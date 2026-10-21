import { useState } from "react";
import { send } from "../api";
import type { Row } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";

export function OfferOnboardingQueue({ visible = true }: { visible?: boolean }) {
  const offers = useQuery<{ items: Row[] }>("/people/offers");
  const [drafts, setDrafts] = useState<Record<string, { employee_number: string; joined_at: string }>>({});
  const { act } = useAction();
  if (!visible) return null;
  return <Panel title="Offer-to-onboarding queue" subtitle="Accepted offers become controlled onboarding records; the candidate identity and source offer are preserved.">
    {offers.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Candidate</th><th>Role</th><th>Offer</th><th>Status</th><th>Onboarding</th></tr></thead><tbody>{offers.data.items.map((offer) => {
      const draft = drafts[offer.id] || { employee_number: "", joined_at: offer.start_date ? String(offer.start_date).slice(0, 10) : "" };
      return <tr key={offer.id}><td>{offer.candidate_email}</td><td>{offer.job_title}</td><td>{offer.title}</td><td><Badge>{offer.status}</Badge></td><td>{offer.status === "ACCEPTED" ? <form className="inline-actions" onSubmit={(event) => { event.preventDefault(); act(async () => { await send(`/people/offers/${offer.id}/convert-to-employee`, { user_id: offer.candidate_user_id, employee_number: draft.employee_number, joined_at: draft.joined_at ? new Date(draft.joined_at).toISOString() : null }); offers.reload(); }, "Onboarding record created"); }}><input required placeholder="Employee number" aria-label={`Employee number ${offer.id}`} value={draft.employee_number} onChange={(event) => setDrafts({ ...drafts, [offer.id]: { ...draft, employee_number: event.target.value } })} /><input type="date" aria-label={`Join date ${offer.id}`} value={draft.joined_at} onChange={(event) => setDrafts({ ...drafts, [offer.id]: { ...draft, joined_at: event.target.value } })} /><Button type="submit">Start onboarding</Button></form> : offer.status === "SENT" ? "Awaiting candidate response" : "Not eligible"}</td></tr>;
    })}</tbody></table></div> : <Empty title="No offers" text="Offers issued from company recruitment will appear here." />}
  </Panel>;
}
