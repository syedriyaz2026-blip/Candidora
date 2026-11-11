import { useEffect, useState } from "react";
import { dateTimeLocalToIso, send, toDateTimeLocal } from "../api";
import type { Row } from "../api";
import { Badge, Button, Empty, Field, LoadState, Panel, useAction, useQuery } from "../ui";

export function AgencySubmissionPanel({ requests, submissions, onRefresh }: { requests: Row[]; submissions: Row[]; onRefresh: () => void }) {
  const shares = useQuery<{ items: Row[] }>("/agency/job-shares");
  const { act, busy } = useAction();
  const [requestId, setRequestId] = useState("");
  const [summary, setSummary] = useState("");
  const [salary, setSalary] = useState("");
  const [notice, setNotice] = useState("");
  const [availability, setAvailability] = useState("");
  const eligible = requests.filter((request) => request.status === "GRANTED" &&
    !submissions.some((submission) => submission.job_id === request.job_id && submission.candidate_user_id === request.candidate_user_id));
  const selected = eligible.find((request) => request.id === requestId);
  return <Panel title="Company job invitations and submissions" subtitle="Accept the company's invitation, then submit a candidate who has granted representation consent.">
    <LoadState loading={shares.loading} error={shares.error} retry={shares.reload}>
      {shares.data?.items.length ? shares.data.items.map((share) => <div className="list-row" key={share.id}>
        <span>{share.job_title} <Badge>{share.status}</Badge></span>
        {share.status === "PENDING" && <Button busy={busy} onClick={() => act(async () => {
          await send(`/agency/job-shares/${share.id}/accept`, undefined, "POST"); shares.reload(); onRefresh();
        }, "Job invitation accepted")}>Accept job invitation</Button>}
      </div>) : <Empty title="No company job invitations" text="A company must share a job under an active client contract." />}
    </LoadState>
    <form className="form-grid compact-grid" onSubmit={(event) => { event.preventDefault(); if (!selected) return; act(async () => {
      await send(`/agency/jobs/${selected.job_id}/candidate-submissions`, {
        candidate_user_id: selected.candidate_user_id, role_id: selected.role_id,
        candidate_summary: summary, salary_expectation: salary === "" ? null : Number(salary),
        notice_period: notice, availability,
      }); setRequestId(""); setSummary(""); setSalary(""); setNotice(""); setAvailability(""); onRefresh();
    }, "Candidate submitted to company"); }}>
      <Field label="Consented candidate and job"><select required value={requestId} onChange={(event) => setRequestId(event.target.value)}>
        <option value="">Select a consent-approved request</option>{eligible.map((request) => <option key={request.id} value={request.id}>{request.candidate?.name || request.candidate_user_id} · {request.job?.title || request.job_id}</option>)}
      </select></Field>
      <Field label="Candidate summary"><textarea value={summary} onChange={(event) => setSummary(event.target.value)} /></Field>
      <Field label="Expected annual salary"><input type="number" min="0" value={salary} onChange={(event) => setSalary(event.target.value)} /></Field>
      <Field label="Notice period"><input value={notice} onChange={(event) => setNotice(event.target.value)} /></Field>
      <Field label="Availability"><input value={availability} onChange={(event) => setAvailability(event.target.value)} /></Field>
      <Button type="submit" busy={busy} disabled={!selected}>Submit candidate to company</Button>
    </form>
  </Panel>;
}

export function AgencyInterviewSchedule({ interview, onRefresh }: { interview: Row; onRefresh: () => void }) {
  const [time, setTime] = useState(toDateTimeLocal(interview.scheduled_for));
  const { act, busy } = useAction();
  useEffect(() => setTime(toDateTimeLocal(interview.scheduled_for)), [interview.id, interview.scheduled_for]);
  if (!["AUTHORIZED", "SCHEDULED"].includes(interview.status)) return null;
  return <div className="review-controls">
    <input aria-label={`Schedule interview ${interview.id}`} type="datetime-local" value={time} onChange={(event) => setTime(event.target.value)} />
    <Button busy={busy} disabled={!dateTimeLocalToIso(time)} onClick={() => act(async () => {
      await send(`/agency/interviews/${interview.id}/schedule`, { scheduled_for: dateTimeLocalToIso(time) }); onRefresh();
    }, "Interview time saved")}>{interview.status === "SCHEDULED" ? "Reschedule interview" : "Schedule interview"}</Button>
    {interview.status === "SCHEDULED" && interview.scheduled_for && new Date(toDateTimeLocal(interview.scheduled_for)).getTime() <= Date.now() && <Button variant="ghost" busy={busy} onClick={() => act(async () => {
      await send(`/agency/interviews/${interview.id}/no-show`, undefined, "POST"); onRefresh();
    }, "No-show recorded")}>Record no-show</Button>}
  </div>;
}

export function AgencyJobActions({ job, onRefresh }: { job: Row; onRefresh: () => void }) {
  const { act, busy } = useAction();
  if (job.posting_type !== "AGENCY") return <span>Company controlled</span>;
  const transitions: Record<string, string[]> = { DRAFT: ["SUBMIT", "ARCHIVE"], REJECTED: ["SUBMIT", "ARCHIVE"], PUBLISHED: ["PAUSE", "CLOSE"], PAUSED: ["SUBMIT", "CLOSE", "ARCHIVE"], CLOSED: ["REOPEN", "ARCHIVE"] };
  return <div className="inline-actions">{(transitions[job.lifecycle_status] || []).map((action) => <Button key={action} variant="secondary" busy={busy} onClick={() => act(async () => {
    await send(`/agency/jobs/${job.id}/status`, { action, note: "Updated from agency workspace" }); onRefresh();
  }, "Job status updated")}>{action === "SUBMIT" ? "Submit for review" : action.charAt(0) + action.slice(1).toLowerCase()}</Button>)}</div>;
}
