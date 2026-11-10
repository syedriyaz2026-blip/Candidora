import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Plus, UsersRound } from "lucide-react";
import { send } from "../api";
import type { Row } from "../api";
import { Badge, Button, Empty, Field, LoadState, PageHeader, Panel, useAction, useQuery } from "../ui";
import { RelationshipLedgerPanel } from "../components/RelationshipLedgerPanel";

export function AgencyDashboard() {
  const profile = useQuery<Row>("/agency/profile");
  const jobs = useQuery<{ items: Row[]; total: number }>("/agency/jobs");
  const applications = useQuery<Row[]>("/agency/applications");
  const dashboard = useQuery<Row>("/agency/dashboard");
  const members = useQuery<Row[]>("/agency/members");
  const candidates = useQuery<{ items: Row[] }>("/agency/candidates");
  const consentRequests = useQuery<{ items: Row[] }>("/agency/consent-requests");
  const submissions = useQuery<{ items: Row[] }>("/agency/submissions");
  const placements = useQuery<{ items: Row[] }>("/agency/placements");
  const contracts = useQuery<{ items: Row[] }>("/agency/client-contracts");
  const assignments = useQuery<{ items: Row[] }>("/agency/assignments");
  const invoices = useQuery<{ items: Row[] }>("/agency/invoices");
  const metrics = useQuery<Row>("/agency/metrics?days=30");
  const [selectedJobId, setSelectedJobId] = useState("");
  const [workflowDraft, setWorkflowDraft] = useState<Array<{ key: string; name: string; stage_type: string }>>([]);
  useEffect(() => {
    if (!selectedJobId && jobs.data?.items?.[0]?.id) setSelectedJobId(jobs.data.items[0].id);
  }, [jobs.data, selectedJobId]);
  const pipeline = useQuery<any>(selectedJobId ? `/agency/jobs/${selectedJobId}/pipeline` : "");
  useEffect(() => {
    if (pipeline.data?.workflow) {
      setWorkflowDraft(pipeline.data.workflow.map((stage: Row) => ({ key: stage.key, name: stage.name, stage_type: stage.stage_type })));
    }
  }, [pipeline.data]);
  const { act, busy } = useAction();
  const [creating, setCreating] = useState(false);
  const emptyForm = { title: "", company: "", location: "", description: "", url: "", skills: "", work_mode: "Unknown", employment_type: "Full Time", salary_min: "", salary_max: "", experience_min: "", experience_max: "", vacancies: "", application_deadline: "", round1_mode: "VIRTUAL" };
  const [form, setForm] = useState(emptyForm);
  const interviewWorkflow = useQuery<{ rounds: Row[] }>(selectedJobId ? `/agency/jobs/${selectedJobId}/interview-workflow` : "");
  const [panelReviewerIds, setPanelReviewerIds] = useState("");
  const [panelDecisionRule, setPanelDecisionRule] = useState("UNANIMOUS_PASS");
  const [panelScorecard, setPanelScorecard] = useState("");
  useEffect(() => {
    const round = interviewWorkflow.data?.rounds?.[0];
    const config = round?.config || {};
    setPanelReviewerIds(Array.isArray(config.reviewer_user_ids) ? config.reviewer_user_ids.join(", ") : "");
    setPanelDecisionRule(config.decision_rule || "UNANIMOUS_PASS");
    setPanelScorecard(Array.isArray(config.scorecard) ? config.scorecard.join(", ") : "");
  }, [interviewWorkflow.data]);
  const [reviewDrafts, setReviewDrafts] = useState<Record<string, { score: string; feedback: string; scorecard: Record<string, string> }>>({});
  const [offerDrafts, setOfferDrafts] = useState<Record<string, { title: string; salary: string; terms: string }>>({});
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState("RECRUITER");
  const [invitationLink, setInvitationLink] = useState("");
  const [candidateId, setCandidateId] = useState("");
  const [candidateSource, setCandidateSource] = useState("REFERRAL");
  const [consentCandidateId, setConsentCandidateId] = useState("");
  const [consentJobId, setConsentJobId] = useState("");
  const [consentRoleId, setConsentRoleId] = useState("");
  const [revisionTerms, setRevisionTerms] = useState<Record<string, string>>({});
  const [assignmentRecruiterId, setAssignmentRecruiterId] = useState("");
  const [assignmentJobId, setAssignmentJobId] = useState("");
  const [assignmentNote, setAssignmentNote] = useState("");
  const agencyStatus = String(profile.data?.verification_status || profile.data?.status || "PENDING").toUpperCase();
  const canSubmitForReview = agencyStatus === "VERIFIED" || agencyStatus === "APPROVED";
  const decideApplication = (application: Row, status: string, reason: string) => act(async () => {
    await send(`/agency/applications/${application.id}/decision`, { status, reason });
    applications.reload();
  }, `Application ${status.toLowerCase().replaceAll("_", " ")}`);

  return (
    <div className="page-stack">
      <PageHeader
        eyebrow="AGENCY WORKSPACE"
        title={profile.data?.name || "Agency workspace"}
        description="Publish verified opportunities and manage candidates within your authorized agency." 
      >
        {profile.data && <Badge>{profile.data.verification_status || profile.data.status}</Badge>}
        <Button onClick={() => setCreating(!creating)}>
          <Plus size={16} /> Create job
        </Button>
      </PageHeader>
      <RelationshipLedgerPanel title="Agency relationship ledger" subtitle="Trace candidate representation, job submissions, recruiter scope, and company relationships without exposing unrelated records." />

      {!canSubmitForReview && (
        <Panel title="Verification required" subtitle="A Super Admin must verify this agency before jobs can be submitted.">
          <p className="muted">Your agency is currently {agencyStatus.toLowerCase()}. You may save drafts, but submission and publication require approval.</p>
        </Panel>
      )}

      {creating && (
        <Panel title="Create a job posting" subtitle="New postings enter Super Admin review before candidates can discover them.">
          <form className="form-grid" onSubmit={(event) => { event.preventDefault(); act(async () => {
            await send("/agency/jobs", { ...form, skills: form.skills.split(",").map((value) => value.trim()).filter(Boolean), salary_min: form.salary_min === "" ? null : Number(form.salary_min), salary_max: form.salary_max === "" ? null : Number(form.salary_max), experience_min: form.experience_min === "" ? null : Number(form.experience_min), experience_max: form.experience_max === "" ? null : Number(form.experience_max), vacancies: form.vacancies === "" ? null : Number(form.vacancies), application_deadline: form.application_deadline ? new Date(form.application_deadline).toISOString() : null, submit_for_review: canSubmitForReview });
            setForm(emptyForm);
            setCreating(false); jobs.reload();
          }, "Job submitted for review"); }}>
            <Field label="Job title"><input required minLength={2} value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} /></Field>
            <Field label="Company"><input required minLength={2} value={form.company} onChange={(e) => setForm({ ...form, company: e.target.value })} /></Field>
            <Field label="Location"><input value={form.location} onChange={(e) => setForm({ ...form, location: e.target.value })} /></Field>
            <Field label="Work mode"><select value={form.work_mode} onChange={(e) => setForm({ ...form, work_mode: e.target.value })}><option>Unknown</option><option>Remote</option><option>Hybrid</option><option>Onsite</option></select></Field>
            <Field label="Employment type"><input value={form.employment_type} onChange={(e) => setForm({ ...form, employment_type: e.target.value })} /></Field>
            <Field label="Job URL"><input required type="url" value={form.url} onChange={(e) => setForm({ ...form, url: e.target.value })} /></Field>
            <Field label="Skills" hint="Comma-separated"><input value={form.skills} onChange={(e) => setForm({ ...form, skills: e.target.value })} /></Field>
            <Field label="Salary range"><div className="inline-actions"><input aria-label="Minimum salary" type="number" min="0" placeholder="Min" value={form.salary_min} onChange={(e) => setForm({ ...form, salary_min: e.target.value })} /><input aria-label="Maximum salary" type="number" min="0" placeholder="Max" value={form.salary_max} onChange={(e) => setForm({ ...form, salary_max: e.target.value })} /></div></Field>
            <Field label="Experience years"><div className="inline-actions"><input aria-label="Minimum experience" type="number" min="0" max="70" step="0.5" placeholder="Min" value={form.experience_min} onChange={(e) => setForm({ ...form, experience_min: e.target.value })} /><input aria-label="Maximum experience" type="number" min="0" max="70" step="0.5" placeholder="Max" value={form.experience_max} onChange={(e) => setForm({ ...form, experience_max: e.target.value })} /></div></Field>
            <Field label="Openings"><input type="number" min="1" value={form.vacancies} onChange={(e) => setForm({ ...form, vacancies: e.target.value })} /></Field>
            <Field label="Application deadline" hint="Your local time"><input type="datetime-local" value={form.application_deadline} onChange={(e) => setForm({ ...form, application_deadline: e.target.value })} /></Field>
            <Field label="Round 1 format" hint="This is shown to candidates before scheduling"><select value={form.round1_mode} onChange={(e) => setForm({ ...form, round1_mode: e.target.value })}><option value="VIRTUAL">Virtual interview</option><option value="AI">AI screening</option></select></Field>
            <Field label="Description"><textarea required minLength={20} rows={6} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></Field>
            <Button type="submit" busy={busy}>{canSubmitForReview ? "Submit for review" : "Save draft"}</Button>
          </form>
        </Panel>
      )}

      <div className="metric-grid" aria-label="Agency overview">
        <article className="metric-card"><span>Published jobs</span><strong>{dashboard.data?.jobs?.PUBLISHED ?? "—"}</strong><small>Drafts: {dashboard.data?.jobs?.DRAFT ?? "—"} · Closed: {dashboard.data?.jobs?.CLOSED ?? "—"}</small></article>
        <article className="metric-card"><span>Review queue</span><strong>{dashboard.data?.applications_awaiting_review ?? "—"}</strong><small>Applications awaiting review</small></article>
        <article className="metric-card"><span>Interviews</span><strong>{dashboard.data?.reports_awaiting_review ?? "—"}</strong><small>Reports awaiting review · Upcoming: {dashboard.data?.interviews_upcoming ?? "—"}</small></article>
        <article className="metric-card"><span>Recruiters</span><strong><UsersRound size={22} aria-hidden="true" /></strong><small>Membership management is backend-authorized.</small></article>
        <article className="metric-card"><span>Funnel health</span><strong>{dashboard.data?.conversion_rates?.hired_from_submitted ?? "—"}%</strong><small>Submitted applications reaching hire · Avg. time to hire: {dashboard.data?.average_time_to_hire_days == null ? "—" : `${dashboard.data.average_time_to_hire_days} days`}</small></article>
      </div>

      <Panel title="Agency team" subtitle="Invite recruiters with an expiring, email-bound invitation.">
        <div className="form-grid compact-grid">
          <Field label="Invite by email"><input type="email" placeholder="recruiter@example.com" value={inviteEmail} onChange={(event) => setInviteEmail(event.target.value)} /></Field>
          <Field label="Role"><select value={inviteRole} onChange={(event) => setInviteRole(event.target.value)}><option value="RECRUITER">Recruiter</option><option value="MANAGER">Manager</option></select></Field>
          <Button disabled={!inviteEmail} busy={busy} onClick={() => act(async () => { const result = await send("/agency/invitations", { email: inviteEmail, role: inviteRole }, "POST"); setInvitationLink(`${window.location.origin}/agency/invitations/${result.token}`); setInviteEmail(""); members.reload(); }, "Invitation created")}>Send invitation</Button>
        </div>
        {invitationLink && <div className="info-strip compact"><strong>Invitation link</strong><input aria-label="Invitation link" readOnly value={invitationLink} onFocus={(event) => event.currentTarget.select()} /><Button variant="secondary" onClick={() => navigator.clipboard?.writeText(invitationLink)}>Copy link</Button></div>}
        {members.data?.length ? <div className="table-wrap"><table><thead><tr><th>Member</th><th>Role</th><th>Status</th></tr></thead><tbody>{members.data.map((member) => <tr key={member.id}><td>{member.user?.name || member.user?.email}</td><td><Badge>{member.role}</Badge></td><td>{member.active ? "Active" : "Inactive"}</td></tr>)}</tbody></table></div> : <Empty title="No team members yet" text="Invite a recruiter to share the agency workspace." />}
      </Panel>
      <Panel title="Recruiter assignments" subtitle="Managers assign client/job scopes; recruiters can act only after approval.">
        <div className="form-grid compact-grid">
          <Field label="Recruiter"><select value={assignmentRecruiterId} onChange={(event) => setAssignmentRecruiterId(event.target.value)}><option value="">Select recruiter</option>{members.data?.filter((member) => member.active && ["RECRUITER", "SOURCER", "MANAGER"].includes(member.role)).map((member) => <option key={member.user_id} value={member.user_id}>{member.user?.name || member.user?.email}</option>)}</select></Field>
          <Field label="Job"><select value={assignmentJobId} onChange={(event) => setAssignmentJobId(event.target.value)}><option value="">Select authorized job</option>{jobs.data?.items?.map((job) => <option key={job.id} value={job.id}>{job.title}</option>)}</select></Field>
          <Field label="Manager note"><input value={assignmentNote} onChange={(event) => setAssignmentNote(event.target.value)} placeholder="Scope and expected outcome" /></Field>
          <Button disabled={!assignmentRecruiterId || !assignmentJobId} busy={busy} onClick={() => act(async () => { await send("/agency/assignments", { recruiter_user_id: assignmentRecruiterId, job_id: assignmentJobId, scope_type: "JOB", note: assignmentNote }); assignments.reload(); setAssignmentNote(""); }, "Assignment submitted for approval")}>Create assignment</Button>
        </div>
        {assignments.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Recruiter</th><th>Job</th><th>Scope</th><th>Status</th><th>Decision</th></tr></thead><tbody>{assignments.data.items.map((item) => <tr key={item.id}><td>{item.recruiter?.name || item.recruiter?.email}</td><td>{item.job?.title || "—"}</td><td>{item.scope_type}</td><td><Badge>{item.status}</Badge></td><td>{item.status === "PENDING" ? <div className="inline-actions"><Button variant="secondary" onClick={() => act(async () => { await send(`/agency/assignments/${item.id}/decision`, { decision: "APPROVE", note: "Approved by agency manager" }); assignments.reload(); }, "Assignment approved")}>Approve</Button><Button variant="ghost" onClick={() => act(async () => { await send(`/agency/assignments/${item.id}/decision`, { decision: "REJECT", note: "Assignment not approved" }); assignments.reload(); }, "Assignment rejected")}>Reject</Button></div> : "—"}</td></tr>)}</tbody></table></div> : <Empty title="No assignments" text="Create a manager-approved recruiter assignment for a client job." />}
      </Panel>
      <Panel title="Client contracts" subtitle="Review contract status and submit controlled revisions for company approval.">
        {contracts.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Contract</th><th>Status</th><th>History</th><th>Revision</th></tr></thead><tbody>{contracts.data.items.map((contract) => <tr key={contract.id}><td>{contract.title}</td><td><Badge>{contract.status}</Badge></td><td>{contract.approval_history?.length || 0} events</td><td><div className="inline-actions"><input aria-label={`Revision terms ${contract.id}`} placeholder="Updated payment terms" value={revisionTerms[contract.id] || ""} onChange={(event) => setRevisionTerms({ ...revisionTerms, [contract.id]: event.target.value })} /><Button variant="secondary" disabled={!revisionTerms[contract.id]} onClick={() => act(async () => { await send(`/agency/client-contracts/${contract.id}/revision`, { payment_terms: revisionTerms[contract.id] }); setRevisionTerms({ ...revisionTerms, [contract.id]: "" }); contracts.reload(); }, "Contract revision submitted")}>Submit revision</Button></div></td></tr>)}</tbody></table></div> : <Empty title="No client contracts" text="Approved company relationships will appear here." />}
      </Panel>

      <Panel title="Candidate sourcing" subtitle="Track prospects separately from company submissions and request explicit representation consent.">
        <div className="form-grid compact-grid">
          <Field label="Candidate account ID"><input placeholder="Candidate user ID" value={candidateId} onChange={(event) => setCandidateId(event.target.value)} /></Field>
          <Field label="Source"><input value={candidateSource} onChange={(event) => setCandidateSource(event.target.value)} /></Field>
          <Button disabled={!candidateId} busy={busy} onClick={() => act(async () => { await send("/agency/candidates", { candidate_user_id: candidateId, source_type: candidateSource }); setCandidateId(""); candidates.reload(); }, "Candidate added to sourcing")}>Add prospect</Button>
        </div>
        {candidates.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Candidate</th><th>Stage</th><th>Consent</th><th>Owner</th></tr></thead><tbody>{candidates.data.items.map((item) => <tr key={item.id}><td>{item.candidate?.name || item.candidate?.email}</td><td><Badge>{item.stage}</Badge></td><td><Badge>{item.consent_status}</Badge></td><td>{item.recruiter?.name || "—"}</td></tr>)}</tbody></table></div> : <Empty title="No sourced candidates" text="Add an existing candidate account to begin a consent-aware sourcing workflow." />}
        <div className="form-grid compact-grid">
          <Field label="Sourced candidate"><select value={consentCandidateId} onChange={(event) => setConsentCandidateId(event.target.value)}><option value="">Select candidate</option>{candidates.data?.items?.map((item) => <option key={item.id} value={item.id}>{item.candidate?.name || item.candidate?.email}</option>)}</select></Field>
          <Field label="Job ID"><input placeholder="Assigned company job ID" value={consentJobId} onChange={(event) => setConsentJobId(event.target.value)} /></Field>
          <Field label="Candidate role ID"><input placeholder="Candidate role ID" value={consentRoleId} onChange={(event) => setConsentRoleId(event.target.value)} /></Field>
          <Button disabled={!consentCandidateId || !consentJobId || !consentRoleId} busy={busy} onClick={() => act(async () => { await send(`/agency/candidates/${consentCandidateId}/consent-requests`, { job_id: consentJobId, role_id: consentRoleId, requested_message: "Please review the agency representation request." }); consentRequests.reload(); candidates.reload(); }, "Consent request sent")}>Request consent</Button>
        </div>
      </Panel>

      <Panel title="Consent requests" subtitle="Candidates decide what the agency may store, represent, share, and coordinate.">
        {consentRequests.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Candidate</th><th>Job</th><th>Requested</th><th>Status</th></tr></thead><tbody>{consentRequests.data.items.map((item) => <tr key={item.id}><td>{item.candidate?.name || item.candidate?.email}</td><td>{item.job?.title}</td><td>{item.created_at ? new Date(item.created_at).toLocaleString() : "—"}</td><td><Badge>{item.status}</Badge></td></tr>)}</tbody></table></div> : <Empty title="No consent requests" text="Pending candidate decisions will appear here." />}
      </Panel>

      <Panel title="Your job postings" subtitle="Only jobs belonging to your authorized agency are shown.">
        <LoadState loading={jobs.loading} error={jobs.error} retry={jobs.reload}>
          {jobs.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Title</th><th>Company</th><th>Status</th></tr></thead><tbody>{jobs.data.items.map((job) => <tr key={job.id}><td>{job.title}</td><td>{job.company}</td><td><Badge>{job.lifecycle_status || job.approval_status}</Badge></td></tr>)}</tbody></table></div> : <Empty title="No postings yet" text="Create your first verified job posting to begin recruiting." />}
        </LoadState>
      </Panel>

      <Panel title="Applicant review" subtitle="AI matching is advisory only; review the candidate evidence before making a decision.">
        <LoadState loading={applications.loading} error={applications.error} retry={applications.reload}>
          {applications.data?.length ? <div className="table-wrap"><table><thead><tr><th>Candidate</th><th>Job</th><th>Status</th><th>Match</th><th>Interview</th><th>Missing requirements</th><th>Decision</th></tr></thead><tbody>{applications.data.map((application) => {
            const explanation = application.match?.explanation || {};
            return <tr key={application.id}>
              <td>{application.candidate?.name || application.candidate?.email || "Candidate"}</td>
              <td>{application.job?.title || "—"}</td>
              <td><Badge>{application.status}</Badge></td>
              <td>{application.match ? `${application.match.score}%` : "Not processed"}</td>
              <td>{application.interview ? <><span>{`${application.interview.status} ${application.interview.report?.objective_summary || ""}`}</span>{application.interview.status === "SCHEDULED" && <div className="inline-actions"><a className="button ghost compact" href={`/api/agency/interviews/${application.interview.id}/calendar.ics`}>Calendar</a><Button variant="ghost" busy={busy} onClick={() => act(async () => { await send(`/agency/interviews/${application.interview.id}/calendar-sync`, { provider: "google_calendar" }, "POST"); applications.reload(); }, "Google Calendar event created")}>Google sync</Button><Button variant="ghost" busy={busy} onClick={() => act(async () => { await send(`/agency/interviews/${application.interview.id}/calendar-sync`, { provider: "outlook_calendar" }, "POST"); applications.reload(); }, "Outlook Calendar event created")}>Outlook sync</Button></div>}</> : "Not started"}</td>
              <td>{explanation.mandatory_missing?.join(", ") || "None recorded"}</td>
              <td>{application.interview?.status === "AWAITING_REVIEW" ? (() => {
                const draft = reviewDrafts[application.interview.id] || { score: "", feedback: "", scorecard: {} };
                const updateDraft = (next: Partial<typeof draft>) => setReviewDrafts((current) => ({ ...current, [application.interview.id]: { ...draft, ...next } }));
                const scorecardKeys = Array.isArray(application.interview.round?.config?.scorecard) ? application.interview.round.config.scorecard.map(String) : [];
                return <div className="review-controls">
                  <input aria-label={`Score for ${application.candidate?.name || "candidate"}`} type="number" min="0" max="100" placeholder="Score /100" value={draft.score} onChange={(event) => updateDraft({ score: event.target.value })} />
                  {scorecardKeys.map((key: string) => <input key={key} aria-label={`Scorecard ${key}`} placeholder={key} value={draft.scorecard[key] || ""} onChange={(event) => updateDraft({ scorecard: { ...draft.scorecard, [key]: event.target.value } })} />)}
                  <textarea aria-label={`Feedback for ${application.candidate?.name || "candidate"}`} rows={2} placeholder="Evidence-based feedback" value={draft.feedback} onChange={(event) => updateDraft({ feedback: event.target.value })} />
                  <div className="inline-actions"><Button onClick={() => act(async () => { await send(`/agency/interviews/${application.interview.id}/review`, { decision: "PASS", reason: draft.feedback || "Approved after recruiter review", feedback: draft.feedback, score: draft.score === "" ? null : Number(draft.score), scorecard: draft.scorecard }); applications.reload(); }, "Interview advanced")}>Advance</Button><Button variant="secondary" onClick={() => act(async () => { await send(`/agency/interviews/${application.interview.id}/review`, { decision: "RETRY", reason: draft.feedback || "Additional evidence required", feedback: draft.feedback, score: draft.score === "" ? null : Number(draft.score), scorecard: draft.scorecard }); applications.reload(); }, "Retry requested")}>Retry</Button></div>
                </div>;
              })() : application.status === "INTERVIEW_APPROVED" && !application.offer ? (() => {
                const draft = offerDrafts[application.id] || { title: application.job?.title || "Offer", salary: "", terms: "" };
                const updateOffer = (next: Partial<typeof draft>) => setOfferDrafts((current) => ({ ...current, [application.id]: { ...draft, ...next } }));
                return <div className="review-controls">
                  <input aria-label={`Offer title for ${application.candidate?.name || "candidate"}`} placeholder="Offer title" value={draft.title} onChange={(event) => updateOffer({ title: event.target.value })} />
                  <input aria-label={`Offer salary for ${application.candidate?.name || "candidate"}`} type="number" min="0" placeholder="Annual salary" value={draft.salary} onChange={(event) => updateOffer({ salary: event.target.value })} />
                  <textarea aria-label={`Offer terms for ${application.candidate?.name || "candidate"}`} rows={2} placeholder="Offer terms" value={draft.terms} onChange={(event) => updateOffer({ terms: event.target.value })} />
                  <Button onClick={() => act(async () => { await send(`/agency/applications/${application.id}/offer`, { title: draft.title, salary: draft.salary === "" ? null : Number(draft.salary), currency: "INR", terms: draft.terms }); applications.reload(); }, "Offer issued")}>Issue offer</Button>
                </div>;
              })() : application.offer ? <Badge>{application.offer.status}</Badge> : "—"}
                {!["REJECTED", "WITHDRAWN", "HIRED", "OFFER", "OFFER_ACCEPTED", "OFFER_DECLINED"].includes(application.status) && <div className="inline-actions application-decisions">
                  {application.status !== "SHORTLISTED" && <Button variant="secondary" busy={busy} onClick={() => decideApplication(application, "SHORTLISTED", "Shortlisted after recruiter review.")}>Shortlist</Button>}
                  {application.status !== "ON_HOLD" && <Button variant="secondary" busy={busy} onClick={() => decideApplication(application, "ON_HOLD", "Held for additional recruiter review.")}>Hold</Button>}
                  {application.status !== "INTERVIEW_APPROVED" && <Button busy={busy} onClick={() => decideApplication(application, "INTERVIEW_APPROVED", "Approved for configured interview workflow.")}>Advance</Button>}
                  <Button variant="ghost" busy={busy} onClick={() => decideApplication(application, "REJECTED", "Not selected after recruiter review.")}>Reject</Button>
                </div>}
              </td>
            </tr>;
          })}</tbody></table></div> : <Empty title="No applicants yet" text="Published jobs and candidate applications will appear here." />}
        </LoadState>
      </Panel>

      <Panel title="Recruitment pipeline" subtitle="Move candidates between configured stages; final hiring decisions remain human-controlled.">
        <div className="form-grid compact-grid">
          <Field label="Job"><select aria-label="Pipeline job" value={selectedJobId} onChange={(event) => setSelectedJobId(event.target.value)}><option value="">Select a job</option>{jobs.data?.items?.map((job) => <option key={job.id} value={job.id}>{job.title} · {job.company}</option>)}</select></Field>
        </div>
        <LoadState loading={pipeline.loading} error={pipeline.error} retry={pipeline.reload}>
          {pipeline.data?.workflow?.length ? <div className="pipeline--board" aria-label="Recruitment pipeline">
            {pipeline.data.workflow.map((stage: Row) => {
              const candidates = pipeline.data.workflow_stages?.[stage.key] || [];
              return <div key={stage.id} className="pipeline-stage">
                <div className="pipeline-stage-copy"><strong>{stage.name}</strong><small>{candidates.length} candidate{candidates.length === 1 ? "" : "s"}</small></div>
                {candidates.map((application: Row) => <div className="pipeline-card" key={application.id}>
                  <strong>{application.candidate?.name || application.candidate?.email || "Candidate"}</strong>
                  <small>{application.match ? `${application.match.score}% match` : "No match score"} · {application.status}</small>
                  <select aria-label={`Move ${application.candidate?.name || "candidate"}`} value={application.stage?.id || ""} onChange={(event) => act(async () => {
                    await send(`/agency/applications/${application.id}/stage`, { stage_id: event.target.value, note: `Moved to ${pipeline.data.workflow.find((item: Row) => item.id === event.target.value)?.name || "next stage"}` });
                    pipeline.reload();
                    applications.reload();
                  }, "Candidate stage updated")}>
                    {pipeline.data.workflow.map((option: Row) => <option key={option.id} value={option.id}>{option.name}</option>)}
                  </select>
                </div>)}
              </div>;
            })}
          </div> : <Empty title="No recruitment workflow configured" text="Configure stages for a job to start managing its candidate pipeline." />}
        </LoadState>
      </Panel>

      <Panel title="Submissions and placements" subtitle="Company-owned jobs remain company-controlled through offer, joining, handover, and fee confirmation.">
        <div className="inline-actions"><Button variant="secondary" onClick={() => act(async () => { await send("/agency/placements/reconcile-replacements", undefined, "POST"); placements.reload(); }, "Replacement periods reconciled")}>Reconcile expired replacements</Button></div>
        {submissions.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Candidate</th><th>Job</th><th>Submission</th><th>Handover</th></tr></thead><tbody>{submissions.data.items.map((item) => <tr key={item.id}><td>{item.candidate?.name || item.candidate?.email}</td><td>{item.job?.title}</td><td><Badge>{item.status}</Badge></td><td><Badge>{item.handover_state}</Badge></td></tr>)}</tbody></table></div> : <Empty title="No formal submissions" text="Consent-backed submissions will be recorded here." />}
        {placements.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Placement</th><th>Status</th><th>Fee</th><th>Invoice</th><th>Replacement</th></tr></thead><tbody>{placements.data.items.map((item) => <tr key={item.id}><td>{item.submission?.candidate?.name || item.candidate_user_id}</td><td><Badge>{item.status}</Badge></td><td>{item.fee_amount == null ? "Pending" : `${item.fee_currency} ${item.fee_amount}`}</td><td>{item.invoice_status === "NOT_INVOICED" && item.fee_amount != null ? <Button variant="ghost" onClick={() => act(async () => { await send(`/agency/placements/${item.id}/update`, { action: "MARK_INVOICE_READY" }); placements.reload(); }, "Invoice marked ready")}>Mark ready</Button> : <Badge>{item.invoice_status}</Badge>}</td><td>{item.replacement_period_end ? new Date(item.replacement_period_end).toLocaleDateString() : "—"}</td></tr>)}</tbody></table></div> : <Empty title="No placements yet" text="Company placement confirmations and replacement periods will appear here." />}
      </Panel>

      <Panel title="Commercial reporting" subtitle="Placement quality, response time, fees, invoices, and client SLA targets for the last 30 days.">
        <div className="metric-grid"><article className="metric-card"><span>Placement rate</span><strong>{metrics.data?.placement_rate ?? "—"}%</strong><small>{metrics.data?.placements ?? 0} placements / {metrics.data?.submissions ?? 0} submissions</small></article><article className="metric-card"><span>Quality score</span><strong>{metrics.data?.quality_score ?? "—"}</strong><small>Company scorecards</small></article><article className="metric-card"><span>Avg. response</span><strong>{metrics.data?.average_response_hours ?? "—"}</strong><small>Hours</small></article><article className="metric-card"><span>Fees</span><strong>{metrics.data?.fees ?? "—"}</strong><small>Contract currency</small></article></div>
        {invoices.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Invoice</th><th>Total</th><th>Status</th><th>Action</th></tr></thead><tbody>{invoices.data.items.map((invoice) => <tr key={invoice.id}><td>{invoice.invoice_number}</td><td>{invoice.currency} {invoice.total_amount}</td><td><Badge>{invoice.status}</Badge></td><td>{["DRAFT", "READY"].includes(invoice.status) ? <Button variant="secondary" onClick={() => act(async () => { await send(`/agency/invoices/${invoice.id}/action`, { action: "SEND" }); invoices.reload(); }, "Invoice sent")}>Send</Button> : "—"}</td></tr>)}</tbody></table></div> : <Empty title="No invoices" text="Eligible placement fees become invoices after finance review." />}
      </Panel>

      <Panel title="Configure recruitment workflow" subtitle="Define any number of stages for the selected job. Existing candidates are assigned to the first active stage when saved.">
        <div className="form-grid compact-grid">
          <Field label="Job"><select aria-label="Workflow job" value={selectedJobId} onChange={(event) => setSelectedJobId(event.target.value)}><option value="">Select a job</option>{jobs.data?.items?.map((job) => <option key={job.id} value={job.id}>{job.title} · {job.company}</option>)}</select></Field>
        </div>
        <div className="workflow-editor">
          {workflowDraft.map((stage, index) => <div className="workflow-editor-row" key={`${stage.key}-${index}`}>
            <span className="workflow-position">{index + 1}</span>
            <input aria-label={`Stage ${index + 1} key`} placeholder="stage-key" value={stage.key} onChange={(event) => setWorkflowDraft((current) => current.map((item, itemIndex) => itemIndex === index ? { ...item, key: event.target.value } : item))} />
            <input aria-label={`Stage ${index + 1} name`} placeholder="Stage name" value={stage.name} onChange={(event) => setWorkflowDraft((current) => current.map((item, itemIndex) => itemIndex === index ? { ...item, name: event.target.value } : item))} />
            <select aria-label={`Stage ${index + 1} type`} value={stage.stage_type} onChange={(event) => setWorkflowDraft((current) => current.map((item, itemIndex) => itemIndex === index ? { ...item, stage_type: event.target.value } : item))}>
              {(["SCREENING", "ASSESSMENT", "INTERVIEW", "OFFER", "DECISION", "CUSTOM"] as const).map((type) => <option key={type} value={type}>{type}</option>)}
            </select>
            <Button variant="secondary" aria-label={`Remove stage ${index + 1}`} onClick={() => setWorkflowDraft((current) => current.filter((_, itemIndex) => itemIndex !== index))}>Remove</Button>
          </div>)}
          <div className="inline-actions">
            <Button variant="secondary" onClick={() => setWorkflowDraft((current) => [...current, { key: `stage-${current.length + 1}`, name: `Stage ${current.length + 1}`, stage_type: "CUSTOM" }])}>Add stage</Button>
            <Button busy={busy} disabled={!selectedJobId || workflowDraft.length === 0} onClick={() => act(async () => {
              await send(`/agency/jobs/${selectedJobId}/recruitment-workflow`, { stages: workflowDraft.map((stage, index) => ({ ...stage, position: index + 1, config: {} })) }, "PUT");
              pipeline.reload();
            }, "Recruitment workflow saved")}>Save workflow</Button>
          </div>
        </div>
      </Panel>
      <Panel title="Interview panel policy" subtitle="Assign independent reviewers, choose the decision rule, and require structured scorecard fields before a panel can close a round.">
        <div className="form-grid compact-grid">
          <Field label="Reviewers" hint="Comma-separated active agency member IDs"><input value={panelReviewerIds} onChange={(event) => setPanelReviewerIds(event.target.value)} placeholder="user-id-1, user-id-2" /></Field>
          <Field label="Decision rule"><select value={panelDecisionRule} onChange={(event) => setPanelDecisionRule(event.target.value)}><option value="UNANIMOUS_PASS">Unanimous pass</option><option value="MAJORITY_PASS">Majority pass</option></select></Field>
          <Field label="Scorecard fields" hint="Comma-separated criteria"><input value={panelScorecard} onChange={(event) => setPanelScorecard(event.target.value)} placeholder="communication, technical_depth" /></Field>
          <Button busy={busy} disabled={!selectedJobId} onClick={() => act(async () => {
            const current = interviewWorkflow.data?.rounds || [];
            const rounds = current.length ? current : [{ position: 1, name: "Round 1", interview_type: "HUMAN_INTERVIEW", config: {} }];
            await send(`/agency/jobs/${selectedJobId}/interview-workflow`, {
              rounds: rounds.map((round, index) => ({
                name: round.name || `Round ${index + 1}`,
                position: round.position || index + 1,
                interview_type: round.interview_type || "HUMAN_INTERVIEW",
                config: { ...(round.config || {}), reviewer_user_ids: panelReviewerIds.split(",").map((value) => value.trim()).filter(Boolean), decision_rule: panelDecisionRule, scorecard: panelScorecard.split(",").map((value) => value.trim()).filter(Boolean) },
              })),
            }, "PUT");
            interviewWorkflow.reload();
            applications.reload();
          }, "Interview panel policy saved")}>Save panel policy</Button>
        </div>
      </Panel>
    </div>
  );
}

export function AgencyInvitation() {
  const { token } = useParams();
  const navigate = useNavigate();
  const { act, busy } = useAction();
  return <div className="page-stack"><PageHeader eyebrow="AGENCY INVITATION" title="Join an agency workspace" description="Accept this invitation to collaborate with the recruiting team." /><Panel title="Ready to join?"><Button busy={busy} onClick={() => act(async () => { await send(`/agency/invitations/${token}/accept`, undefined, "POST"); navigate("/agency"); }, "Invitation accepted")}>Accept invitation</Button></Panel></div>;
}
