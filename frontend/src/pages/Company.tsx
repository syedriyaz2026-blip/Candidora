import { InterviewAttemptLabel, InterviewRetry } from "../components/InterviewRetry";
import { Building2, Plus } from "lucide-react";
import { dateTimeLocalToIso, send, toDateTimeLocal } from "../api";
import type { Row } from "../api";
import { Badge, Button, Empty, Field, LoadState, PageHeader, Panel, useAction, useQuery } from "../ui";
import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { CompanyHandoverPanel } from "../components/CompanyHandoverPanel";
import { CompanyContractOperations } from "../components/CompanyContractOperations";
import { CompanyJobEditor } from "../components/CompanyJobEditor";
import { CompanyWorkflowEditors } from "../components/CompanyWorkflowEditors";
import { CompanyJobLifecycle } from "../components/CompanyJobLifecycle";
import { CompanySkillRequirements } from "../components/CompanySkillRequirements";
import { OfferApprovalPanel } from "../components/OfferApprovalPanel";
import { AgencySharePanel } from "../components/AgencySharePanel";
import { CompanyAgencyInvoiceActions } from "../components/CompanyAgencyInvoiceActions";
import { RelationshipLedgerPanel } from "../components/RelationshipLedgerPanel";

function InterviewScheduleControl({
  applicationId,
  interview,
  act,
  busy,
  onRefresh,
}: {
  applicationId: string;
  interview: Row;
  act: (work: () => Promise<unknown>, successMessage?: string) => void;
  busy: boolean;
  onRefresh: () => void;
}) {
  const [scheduledFor, setScheduledFor] = useState(toDateTimeLocal(interview.scheduled_for));
  useEffect(() => {
    setScheduledFor(toDateTimeLocal(interview.scheduled_for));
  }, [interview.id, interview.scheduled_for]);
  if (!["AUTHORIZED", "SCHEDULED"].includes(String(interview.status))) {
    return null;
  }
  return <div className="interview-schedule-control">
    <label>
      <span>Interview time</span>
      <input aria-label={`Interview time ${applicationId}`} type="datetime-local" value={scheduledFor} onChange={(event) => setScheduledFor(event.target.value)} />
    </label>
    <div className="inline-actions">
      <Button
        variant="secondary"
        busy={busy}
        disabled={!dateTimeLocalToIso(scheduledFor)}
        onClick={() => act(async () => {
          await send(`/applications/${applicationId}/interviews/${interview.id}/schedule`, { scheduled_for: dateTimeLocalToIso(scheduledFor) });
          onRefresh();
        }, interview.status === "SCHEDULED" ? "Interview rescheduled" : "Interview scheduled")}
      >{interview.status === "SCHEDULED" ? "Reschedule" : "Schedule"}</Button>
      {interview.status === "SCHEDULED" && <a className="button ghost compact" href={`/api/applications/${applicationId}/interviews/${interview.id}/calendar.ics`}>Calendar</a>}
    </div>
  </div>;
}

export function CompanyDashboard() {
  const jobs = useQuery<{ items: Row[]; total: number }>("/company/jobs");
  const applications = useQuery<Row[]>("/company/applications");
  const dashboard = useQuery<Row>("/company/dashboard");
  const contracts = useQuery<Row[]>("/company/client-contracts");
  const agencyInvoices = useQuery<{ items: Row[] }>("/company/agency-invoices");
  const { act, busy } = useAction();
  const [open, setOpen] = useState(false);
  const emptyForm = { title: "", company: "", location: "", description: "", url: "", skills: "", work_mode: "Unknown", hiring_mode: "DIRECT_AND_AGENCY", salary_min: "", salary_max: "", experience_min: "", experience_max: "", vacancies: "", application_deadline: "", round1_mode: "VIRTUAL" };
  const [form, setForm] = useState(emptyForm);
  const [contractOpen, setContractOpen] = useState(false);
  const emptyContractForm = { agency_id: "", title: "", start_date: "", end_date: "", fee_type: "PERCENTAGE", fee_percentage: "", fixed_placement_fee: "", payment_terms: "30 days", replacement_period_days: "90", terms: "" };
  const [contractForm, setContractForm] = useState(emptyContractForm);
  const [offerDrafts, setOfferDrafts] = useState<Record<string, { title: string; salary: string; terms: string; start_date: string }>>({});
  const [reviewDrafts, setReviewDrafts] = useState<Record<string, { score: string; feedback: string; scorecard: Record<string, string> }>>({});
  const [pipelineJobId, setPipelineJobId] = useState("");
  const pipeline = useQuery<Row>(pipelineJobId ? `/company/jobs/${pipelineJobId}/agency-pipeline` : "");
  const interviewWorkflow = useQuery<{ rounds: Row[] }>(pipelineJobId ? `/company/jobs/${pipelineJobId}/interview-workflow` : "");
  const [panelReviewerIds, setPanelReviewerIds] = useState("");
  const [panelDecisionRule, setPanelDecisionRule] = useState("UNANIMOUS_PASS");
  const [panelScorecard, setPanelScorecard] = useState("");
  const [assessmentDifficulty, setAssessmentDifficulty] = useState("MODERATE");
  const [assessmentExperience, setAssessmentExperience] = useState("MID_LEVEL");
  const [assessmentQuestionCount, setAssessmentQuestionCount] = useState("10");
  const [assessmentDuration, setAssessmentDuration] = useState("30");
  const [assessmentPassingScore, setAssessmentPassingScore] = useState("60");
  const [assessmentProctoring, setAssessmentProctoring] = useState(false);
  useEffect(() => {
    const config = interviewWorkflow.data?.rounds?.[0]?.config || {};
    setPanelReviewerIds(Array.isArray(config.reviewer_user_ids) ? config.reviewer_user_ids.join(", ") : "");
    setPanelDecisionRule(config.decision_rule || "UNANIMOUS_PASS");
    setPanelScorecard(Array.isArray(config.scorecard) ? config.scorecard.join(", ") : "");
    setAssessmentDifficulty(config.difficulty || "MODERATE");
    setAssessmentExperience(config.experience_level || "MID_LEVEL");
    setAssessmentQuestionCount(String(config.question_count || 10));
    setAssessmentDuration(String(config.duration_minutes || 30));
    setAssessmentPassingScore(String(config.passing_score ?? 60));
    setAssessmentProctoring(Boolean(config.proctoring?.required));
  }, [interviewWorkflow.data]);
  const pipelineData = pipeline.data;
  const submit = (event: FormEvent) => { event.preventDefault(); act(async () => { await send("/company/jobs", { ...form, skills: form.skills.split(",").map((v) => v.trim()).filter(Boolean), salary_min: form.salary_min === "" ? null : Number(form.salary_min), salary_max: form.salary_max === "" ? null : Number(form.salary_max), experience_min: form.experience_min === "" ? null : Number(form.experience_min), experience_max: form.experience_max === "" ? null : Number(form.experience_max), vacancies: form.vacancies === "" ? null : Number(form.vacancies), application_deadline: form.application_deadline ? new Date(form.application_deadline).toISOString() : null, submit_for_review: true }); setForm(emptyForm); setOpen(false); jobs.reload(); }, "Company job submitted for review"); };
  const submitContract = (event: FormEvent) => { event.preventDefault(); act(async () => { await send("/company/client-contracts", { agency_id: contractForm.agency_id, title: contractForm.title, start_date: new Date(contractForm.start_date).toISOString(), end_date: contractForm.end_date ? new Date(contractForm.end_date).toISOString() : null, fee_type: contractForm.fee_type, fee_percentage: contractForm.fee_percentage === "" ? null : Number(contractForm.fee_percentage), fixed_placement_fee: contractForm.fixed_placement_fee === "" ? null : Number(contractForm.fixed_placement_fee), payment_terms: contractForm.payment_terms, replacement_period_days: Number(contractForm.replacement_period_days), terms: contractForm.terms }); setContractForm(emptyContractForm); setContractOpen(false); contracts.reload(); }, "Company contract draft created"); };
  return <div className="page-stack">
    <PageHeader eyebrow="COMPANY WORKSPACE" title="Hiring workspace" description="Create company-owned postings, review candidates, and keep agency access governed by an approved contract."><Badge><Building2 size={14} /> Company</Badge><Button onClick={() => setOpen(!open)}><Plus size={16} /> Create job</Button></PageHeader>
    <div className="metric-grid" aria-label="Company hiring metrics">
      <article className="metric-card"><span>Active jobs</span><strong>{dashboard.data?.active_jobs ?? "—"}</strong><small>{dashboard.data?.pending_job_approvals ?? "—"} awaiting approval</small></article>
      <article className="metric-card"><span>Applicants</span><strong>{dashboard.data?.applicants ?? "—"}</strong><small>{dashboard.data?.agency_applications ?? "—"} through agencies</small></article>
      <article className="metric-card"><span>Offers</span><strong>{dashboard.data?.offers_sent ?? "—"}</strong><small>{dashboard.data?.pending_offer_approvals ?? "—"} awaiting approval</small></article>
      <article className="metric-card"><span>Interviews</span><strong>{dashboard.data?.interviews_upcoming ?? "—"}</strong><small>{dashboard.data?.interviews_awaiting_review ?? "—"} awaiting review</small></article>
    </div>
    <Panel title="Agency collaboration" subtitle="Review the agencies authorized to recruit for this company. Candidate access remains limited to approved contracts and related jobs.">
      <div className="inline-actions"><Button variant="secondary" onClick={() => setContractOpen(!contractOpen)}><Plus size={15} /> Create contract draft</Button></div>
      {contractOpen && <form className="form-grid compact-grid" onSubmit={submitContract}>
        <Field label="Agency ID" hint="Use the approved agency identifier"><input required value={contractForm.agency_id} onChange={(event) => setContractForm({ ...contractForm, agency_id: event.target.value })} /></Field>
        <Field label="Contract title"><input required value={contractForm.title} onChange={(event) => setContractForm({ ...contractForm, title: event.target.value })} /></Field>
        <Field label="Starts"><input required type="datetime-local" value={contractForm.start_date} onChange={(event) => setContractForm({ ...contractForm, start_date: event.target.value })} /></Field>
        <Field label="Ends"><input type="datetime-local" value={contractForm.end_date} onChange={(event) => setContractForm({ ...contractForm, end_date: event.target.value })} /></Field>
        <Field label="Fee type"><select value={contractForm.fee_type} onChange={(event) => setContractForm({ ...contractForm, fee_type: event.target.value })}><option value="PERCENTAGE">Percentage</option><option value="FIXED">Fixed placement fee</option><option value="RETAINER">Retainer</option><option value="NONE">No fee</option></select></Field>
        <Field label="Fee percentage"><input type="number" min="0" max="100" step="0.01" value={contractForm.fee_percentage} onChange={(event) => setContractForm({ ...contractForm, fee_percentage: event.target.value })} /></Field>
        <Field label="Fixed placement fee"><input type="number" min="0" step="0.01" value={contractForm.fixed_placement_fee} onChange={(event) => setContractForm({ ...contractForm, fixed_placement_fee: event.target.value })} /></Field>
        <Field label="Payment terms"><input value={contractForm.payment_terms} onChange={(event) => setContractForm({ ...contractForm, payment_terms: event.target.value })} /></Field>
        <Field label="Replacement days"><input required type="number" min="0" max="3650" value={contractForm.replacement_period_days} onChange={(event) => setContractForm({ ...contractForm, replacement_period_days: event.target.value })} /></Field>
        <Field label="Terms"><textarea rows={3} value={contractForm.terms} onChange={(event) => setContractForm({ ...contractForm, terms: event.target.value })} /></Field>
        <Button type="submit" busy={busy}>Save draft</Button>
      </form>}
      <LoadState loading={contracts.loading} error={contracts.error} retry={contracts.reload}>
        {contracts.data?.length ? <div className="table-wrap"><table><thead><tr><th>Contract</th><th>Type</th><th>Status</th><th>Dates</th><th>History</th><th>Action</th></tr></thead><tbody>{contracts.data.map((contract) => <tr key={contract.id}><td>{contract.title}</td><td>{contract.contract_type}</td><td><Badge>{contract.status}</Badge></td><td>{contract.start_date ? new Date(contract.start_date).toLocaleDateString() : "—"} {contract.end_date ? `– ${new Date(contract.end_date).toLocaleDateString()}` : ""}</td><td>{contract.approval_history?.map((event: Row) => `${event.status} · ${new Date(event.at).toLocaleDateString()}`).join(" → ") || "—"}</td><td>{contract.status === "DRAFT" ? <Button variant="secondary" onClick={() => act(async () => { await send(`/company/client-contracts/${contract.id}/approve`, undefined, "POST"); contracts.reload(); }, "Agency contract approved")}>Approve</Button> : "—"}</td></tr>)}</tbody></table></div> : <Empty title="No agency contracts" text="Approved agency contracts will appear here when an agency is engaged for company recruitment." />}
      </LoadState>
    </Panel>
    <Panel title="Agency invoices" subtitle="Company finance records payment, credit, refund, and void decisions against approved placement fees.">
      {agencyInvoices.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Invoice</th><th>Total</th><th>Status</th><th>Action</th></tr></thead><tbody>{agencyInvoices.data.items.map((invoice) => <tr key={invoice.id}><td>{invoice.invoice_number}</td><td>{invoice.currency} {invoice.total_amount}</td><td><Badge>{invoice.status}</Badge></td><td><CompanyAgencyInvoiceActions invoice={invoice} company onRefresh={agencyInvoices.reload} /></td></tr>)}</tbody></table></div> : <Empty title="No agency invoices" text="Invoices appear after an agency submits an eligible placement fee." />}
    </Panel>
    <Panel title="Company-visible agency pipeline" subtitle="Only stages and candidates marked visible to the company are projected here.">
      <Field label="Company job"><select aria-label="Company pipeline job" value={pipelineJobId} onChange={(event) => setPipelineJobId(event.target.value)}><option value="">Select a company job</option>{jobs.data?.items?.filter((job) => job.posting_type === "COMPANY").map((job) => <option key={job.id} value={job.id}>{job.title}</option>)}</select></Field>
      {pipelineData?.stages?.length ? <div className="pipeline--board">{pipelineData.stages.map((stage: Row) => <div className="pipeline-stage" key={stage.id}><strong>{stage.name}</strong>{pipelineData.items?.filter((item: Row) => item.stage?.id === stage.id).map((item: Row) => <div className="pipeline-card" key={item.application_id}><strong>{item.candidate_name || item.candidate_user_id}</strong><small>{item.source_type} · {item.status}</small></div>)}</div>)}</div> : pipelineJobId ? <Empty title="No company-visible candidates" text="Agency-private stages and notes remain hidden." /> : <Empty title="Select a job" text="Choose a company-owned job to view its projected pipeline." />}
    </Panel>
    <Panel title="Interview workflow and AI assessment" subtitle="Configure the first round, assign panel reviewers, and schedule authorized candidate sessions from the same workspace.">
      <div className="form-grid compact-grid">
        <Field label="Company job"><select aria-label="Interview policy job" value={pipelineJobId} onChange={(event) => setPipelineJobId(event.target.value)}><option value="">Select a company job</option>{jobs.data?.items?.filter((job) => job.posting_type === "COMPANY").map((job) => <option key={job.id} value={job.id}>{job.title}</option>)}</select></Field>
        <Field label="Assessment difficulty"><select value={assessmentDifficulty} onChange={(event) => setAssessmentDifficulty(event.target.value)}><option value="EASY">Easy</option><option value="MODERATE">Moderate</option><option value="ADVANCED">Advanced</option><option value="EXPERT">Expert</option></select></Field>
        <Field label="Candidate experience"><select value={assessmentExperience} onChange={(event) => setAssessmentExperience(event.target.value)}><option value="ENTRY_LEVEL">Entry level</option><option value="JUNIOR">Junior</option><option value="MID_LEVEL">Mid level</option><option value="SENIOR">Senior</option><option value="LEAD">Lead</option><option value="EXECUTIVE">Executive</option></select></Field>
        <Field label="Questions"><input type="number" min="1" max="100" value={assessmentQuestionCount} onChange={(event) => setAssessmentQuestionCount(event.target.value)} /></Field>
        <Field label="Duration (minutes)"><input type="number" min="5" max="480" value={assessmentDuration} onChange={(event) => setAssessmentDuration(event.target.value)} /></Field>
        <Field label="Passing score"><input type="number" min="0" max="100" value={assessmentPassingScore} onChange={(event) => setAssessmentPassingScore(event.target.value)} /></Field>
        <label className="check-field"><input type="checkbox" checked={assessmentProctoring} onChange={(event) => setAssessmentProctoring(event.target.checked)} /><span>Require consent-based proctoring</span></label>
        <Field label="Reviewers" hint="Comma-separated active company user IDs"><input value={panelReviewerIds} onChange={(event) => setPanelReviewerIds(event.target.value)} placeholder="user-id-1, user-id-2" /></Field>
        <Field label="Decision rule"><select value={panelDecisionRule} onChange={(event) => setPanelDecisionRule(event.target.value)}><option value="UNANIMOUS_PASS">Unanimous pass</option><option value="MAJORITY_PASS">Majority pass</option></select></Field>
        <Field label="Scorecard fields" hint="Comma-separated criteria"><input value={panelScorecard} onChange={(event) => setPanelScorecard(event.target.value)} placeholder="communication, technical_depth" /></Field>
        <Button busy={busy} disabled={!pipelineJobId} onClick={() => act(async () => {
          const current = interviewWorkflow.data?.rounds || [];
          const rounds = current.length ? current : [{ position: 1, name: "AI first-round assessment", interview_type: "AI", config: {} }];
          await send(`/company/jobs/${pipelineJobId}/interview-workflow`, { rounds: rounds.map((round, index) => ({ name: round.name || `Round ${index + 1}`, position: round.position || index + 1, interview_type: round.interview_type || "AI", config: index === 0 ? { ...(round.config || {}), difficulty: assessmentDifficulty, experience_level: assessmentExperience, question_count: Number(assessmentQuestionCount), duration_minutes: Number(assessmentDuration), passing_score: Number(assessmentPassingScore), human_review: true, proctoring: { ...(round.config?.proctoring || {}), required: assessmentProctoring }, reviewer_user_ids: panelReviewerIds.split(",").map((value) => value.trim()).filter(Boolean), decision_rule: panelDecisionRule, scorecard: panelScorecard.split(",").map((value) => value.trim()).filter(Boolean) } : (round.config || {}) })) }, "PUT");
          interviewWorkflow.reload();
          applications.reload();
        }, "Interview panel policy saved")}>Save panel policy</Button>
      </div>
    </Panel>
    {open && <Panel title="Create a company job" subtitle="Your verified organization owns the posting and candidate data."><form className="form-grid" onSubmit={submit}>
      <Field label="Job title"><input required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} /></Field><Field label="Company"><input required value={form.company} onChange={(e) => setForm({ ...form, company: e.target.value })} /></Field><Field label="Location"><input value={form.location} onChange={(e) => setForm({ ...form, location: e.target.value })} /></Field><Field label="Work mode"><select value={form.work_mode} onChange={(e) => setForm({ ...form, work_mode: e.target.value })}><option>Unknown</option><option>Remote</option><option>Hybrid</option><option>Onsite</option></select></Field><Field label="Job URL"><input required type="url" value={form.url} onChange={(e) => setForm({ ...form, url: e.target.value })} /></Field><Field label="Skills" hint="Comma-separated"><input value={form.skills} onChange={(e) => setForm({ ...form, skills: e.target.value })} /></Field><Field label="Salary range"><div className="inline-actions"><input aria-label="Minimum salary" type="number" min="0" placeholder="Min" value={form.salary_min} onChange={(e) => setForm({ ...form, salary_min: e.target.value })} /><input aria-label="Maximum salary" type="number" min="0" placeholder="Max" value={form.salary_max} onChange={(e) => setForm({ ...form, salary_max: e.target.value })} /></div></Field><Field label="Experience years"><div className="inline-actions"><input aria-label="Minimum experience" type="number" min="0" max="70" step="0.5" placeholder="Min" value={form.experience_min} onChange={(e) => setForm({ ...form, experience_min: e.target.value })} /><input aria-label="Maximum experience" type="number" min="0" max="70" step="0.5" placeholder="Max" value={form.experience_max} onChange={(e) => setForm({ ...form, experience_max: e.target.value })} /></div></Field><Field label="Openings"><input type="number" min="1" value={form.vacancies} onChange={(e) => setForm({ ...form, vacancies: e.target.value })} /></Field><Field label="Application deadline"><input type="datetime-local" value={form.application_deadline} onChange={(e) => setForm({ ...form, application_deadline: e.target.value })} /></Field><Field label="Description"><textarea required minLength={20} rows={6} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></Field><Button type="submit" busy={busy}>Submit for admin review</Button>
      <Field label="Round 1 format" hint="Choose AI screening or virtual interview"><select value={form.round1_mode} onChange={(e) => setForm({ ...form, round1_mode: e.target.value })}><option value="VIRTUAL">Virtual interview</option><option value="AI">AI screening</option></select></Field>
      <Field label="Hiring mode"><select value={form.hiring_mode} onChange={(e) => setForm({ ...form, hiring_mode: e.target.value })}><option value="DIRECT_AND_AGENCY">Direct and agency</option><option value="DIRECT_ONLY">Direct only</option><option value="AGENCY_ONLY">Agency only</option><option value="INTERNAL_REFERRAL">Internal referral</option><option value="CONFIDENTIAL">Confidential</option></select></Field>
    </form></Panel>}
    <Panel title="Company postings" subtitle="Lifecycle and approval status are visible here. Every transition is validated and audited."><LoadState loading={jobs.loading} error={jobs.error} retry={jobs.reload}>{jobs.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Title</th><th>Company</th><th>Lifecycle</th><th>Approval</th><th>Action</th></tr></thead><tbody>{jobs.data.items.map((job) => <tr key={job.id}><td>{job.title}</td><td>{job.company}</td><td><Badge>{job.lifecycle_status}</Badge></td><td><Badge>{job.approval_status}</Badge></td><td>{job.lifecycle_status === "DRAFT" ? <Button onClick={() => act(async () => { await send(`/jobs/${job.id}/approval`, { action: "SUBMIT_FOR_REVIEW", note: "Submitted from company workspace" }); jobs.reload(); }, "Job submitted for review")}>Submit</Button> : job.lifecycle_status === "APPROVED" ? <Button onClick={() => act(async () => { await send(`/jobs/${job.id}/approval`, { action: "PUBLISH", note: "Published from company workspace" }); jobs.reload(); }, "Job published")}>Publish</Button> : ["PUBLISHED", "ACTIVE"].includes(job.lifecycle_status) ? <Button variant="ghost" onClick={() => act(async () => { await send(`/jobs/${job.id}/approval`, { action: "CLOSE", note: "Closed from company workspace" }); jobs.reload(); }, "Job closed")}>Close</Button> : ["CLOSED", "REJECTED"].includes(job.lifecycle_status) ? <Button variant="ghost" onClick={() => act(async () => { await send(`/jobs/${job.id}/approval`, { action: "REOPEN", note: "Reopened from company workspace" }); jobs.reload(); }, "Job reopened")}>Reopen</Button> : "—"}</td></tr>)}</tbody></table></div> : <Empty title="No company postings" text="Create your first job to start hiring." />}</LoadState></Panel>
    <Panel title="Interview scheduling" subtitle="Schedule or reschedule authorized interview sessions. The candidate receives the time and can open the same session from their portal.">
      <LoadState loading={applications.loading} error={applications.error} retry={applications.reload}>
        {applications.data?.filter((row) => row.interview && ["AUTHORIZED", "SCHEDULED"].includes(String(row.interview.status))).map((row) => <div className="list-row" key={`schedule-${row.id}`}><div><strong>{row.job_title || row.job_id}</strong><small>{row.candidate_name || row.candidate_user_id} · {row.interview.round?.name || "Interview round"}</small></div><InterviewScheduleControl applicationId={row.id} interview={row.interview} act={act} busy={busy} onRefresh={applications.reload} /></div>)}
        {!applications.data?.some((row) => row.interview && ["AUTHORIZED", "SCHEDULED"].includes(String(row.interview.status))) && <Empty title="No sessions ready to schedule" text="Approve a candidate for the configured workflow and their first interview session will appear here." />}
      </LoadState>
    </Panel>
    <AgencySharePanel jobs={jobs.data?.items || []} contracts={contracts.data || []} />
    <RelationshipLedgerPanel title="Hiring relationship ledger" subtitle="See the authorized candidate, agency, job, application, and organization edges that are visible to this company." />
    <Panel title="Candidate applications" subtitle="Company-owned applications are visible to authorized company members. Human decisions and offers are auditable."><LoadState loading={applications.loading} error={applications.error} retry={applications.reload}>{applications.data?.length ? <div className="table-wrap"><table><thead><tr><th>Job</th><th>Candidate</th><th>Status</th><th>Interview</th><th>Decision</th><th>Offer</th><th>Approval</th></tr></thead><tbody>{applications.data.map((row) => { const draft = offerDrafts[row.id] || { title: "Offer", salary: "", terms: "", start_date: "" }; return <tr key={row.id}><td>{row.job_title || row.job_id}</td><td>{row.candidate_name || row.candidate_user_id}</td><td><Badge>{row.status}</Badge></td><td>{row.interview ? row.interview.status === "AWAITING_REVIEW" ? (() => { const interviewDraft = reviewDrafts[row.interview.id] || { score: "", feedback: "", scorecard: {} }; const scorecardKeys = Array.isArray(row.interview.round?.config?.scorecard) ? row.interview.round.config.scorecard.map(String) : []; const updateReview = (next: Partial<typeof interviewDraft>) => setReviewDrafts((current) => ({ ...current, [row.interview.id]: { ...interviewDraft, ...next } })); return <div className="review-controls"><strong>{row.interview.round?.name || "Interview"} · <InterviewAttemptLabel attempt={row.interview.attempt} /></strong><input aria-label={`Interview score ${row.id}`} type="number" min="0" max="100" placeholder="Score /100" value={interviewDraft.score} onChange={(event) => updateReview({ score: event.target.value })} />{scorecardKeys.map((key: string) => <input key={key} aria-label={`Interview scorecard ${key}`} placeholder={key} value={interviewDraft.scorecard[key] || ""} onChange={(event) => updateReview({ scorecard: { ...interviewDraft.scorecard, [key]: event.target.value } })} />)}<textarea aria-label={`Interview feedback ${row.id}`} rows={2} placeholder="Evidence-based feedback" value={interviewDraft.feedback} onChange={(event) => updateReview({ feedback: event.target.value })} /><div className="inline-actions"><Button onClick={() => act(async () => { await send(`/company/applications/${row.id}/interviews/${row.interview.id}/review`, { decision: "PASS", reason: interviewDraft.feedback || "Approved after company panel review", feedback: interviewDraft.feedback, score: interviewDraft.score === "" ? null : Number(interviewDraft.score), scorecard: interviewDraft.scorecard }); applications.reload(); }, "Interview advanced")}>Advance</Button><Button variant="secondary" onClick={() => act(async () => { await send(`/company/applications/${row.id}/interviews/${row.interview.id}/review`, { decision: "RETRY", reason: interviewDraft.feedback || "Additional evidence required", feedback: interviewDraft.feedback, score: interviewDraft.score === "" ? null : Number(interviewDraft.score), scorecard: interviewDraft.scorecard }); applications.reload(); }, "Retry requested")}>Retry</Button><Button variant="secondary" onClick={() => act(async () => { await send(`/company/applications/${row.id}/interviews/${row.interview.id}/review`, { decision: "FAIL", reason: interviewDraft.feedback || "Did not meet the interview criteria", feedback: interviewDraft.feedback, score: interviewDraft.score === "" ? null : Number(interviewDraft.score), scorecard: interviewDraft.scorecard }); applications.reload(); }, "Interview rejection recorded")}>Fail round</Button></div></div>; })() : <><Badge>{row.interview.status} · <InterviewAttemptLabel attempt={row.interview.attempt} /> {row.interview.panel?.pending_reviewers?.length ? `· ${row.interview.panel.pending_reviewers.length} pending` : ""}</Badge><InterviewRetry key={row.interview.id} endpoint={`/company/applications/${row.id}/interviews/${row.interview.id}/retry`} status={row.interview.status} attempt={row.interview.attempt} onRefresh={applications.reload} /></> : "—"}</td><td><div className="inline-actions"><Button variant="secondary" onClick={() => act(async () => { await send(`/company/applications/${row.id}/decision`, { status: "INTERVIEW_APPROVED", reason: "Approved by HR" }); applications.reload(); }, "Candidate approved")}>Approve</Button><Button variant="ghost" onClick={() => act(async () => { await send(`/company/applications/${row.id}/decision`, { status: "REJECTED", reason: "HR decision recorded" }); applications.reload(); }, "Candidate rejected")}>Reject</Button></div></td><td>{row.status === "INTERVIEW_APPROVED" || row.status === "OFFER" ? <div className="inline-actions"><input aria-label={`Offer title ${row.id}`} placeholder="Offer title" value={draft.title} onChange={(e) => setOfferDrafts({ ...offerDrafts, [row.id]: { ...draft, title: e.target.value } })} /><input aria-label={`Offer salary ${row.id}`} type="number" min="0" placeholder="Salary" value={draft.salary} onChange={(e) => setOfferDrafts({ ...offerDrafts, [row.id]: { ...draft, salary: e.target.value } })} /><input aria-label={`Offer start date ${row.id}`} type="date" value={draft.start_date} onChange={(e) => setOfferDrafts({ ...offerDrafts, [row.id]: { ...draft, start_date: e.target.value } })} /><textarea aria-label={`Offer terms ${row.id}`} placeholder="Offer terms" value={draft.terms} onChange={(e) => setOfferDrafts({ ...offerDrafts, [row.id]: { ...draft, terms: e.target.value } })} /><Button onClick={() => act(async () => { await send(`/company/applications/${row.id}/offer`, { title: draft.title, salary: draft.salary === "" ? null : Number(draft.salary), currency: "INR", start_date: draft.start_date ? new Date(draft.start_date).toISOString() : null, terms: draft.terms }); applications.reload(); }, "Company offer drafted")}>Draft offer</Button></div> : row.offer ? row.offer.title : "—"}</td><td>{row.offer ? <OfferApprovalPanel applicationId={row.id} /> : "—"}</td></tr>; })}</tbody></table></div> : <Empty title="No applications yet" text="Applications will appear after a published job receives candidates." />}</LoadState></Panel>
    <CompanyContractOperations contracts={contracts.data || []} onRefresh={contracts.reload} />
    <CompanyWorkflowEditors jobs={jobs.data?.items || []} onRefresh={() => { applications.reload(); interviewWorkflow.reload(); pipeline.reload(); }} />
    <CompanyHandoverPanel applications={applications.data || []} onRefresh={applications.reload} />
    <CompanyJobEditor jobs={jobs.data?.items || []} onRefresh={jobs.reload} />
    <CompanyJobLifecycle jobs={jobs.data?.items || []} loading={jobs.loading} error={jobs.error} reloadJobs={jobs.reload} />
    <CompanySkillRequirements jobs={jobs.data?.items || []} loading={jobs.loading} error={jobs.error} reloadJobs={jobs.reload} />
  </div>;
}
