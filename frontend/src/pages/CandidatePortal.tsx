import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, CheckCircle2, Eye, FileCheck2, LockKeyhole, ShieldCheck } from "lucide-react";
import { send } from "../api";
import { Badge, Button, Empty, LoadState, PageHeader, Panel, useAction, useQuery } from "../ui";
import { RelationshipLedgerPanel } from "../components/RelationshipLedgerPanel";
import { CandidateOnboarding } from "../components/CandidateOnboarding";
import { CandidateSharingConsent } from "../components/CandidateSharingConsent";

type Lifecycle = {
  candidate_status: string;
  employee_status: string;
  profile_completeness: { score: number; missing: string[] };
  events: { id: string; status: string; note: string; created_at: string }[];
};

type Privacy = Record<string, boolean>;

export function CandidatePortal({ section = "overview" }: { section?: "overview" | "onboarding" | "privacy" }) {
  const lifecycle = useQuery<Lifecycle>("/candidate/lifecycle");
  const applications = useQuery<{ items: any[] }>(section === "overview" ? "/candidate/applications" : "");
  const resumeQuality = useQuery<{ items: any[] }>(section === "overview" ? "/candidate/resumes/quality" : "");
  const onboarding = useQuery<{ items: any[] }>(section === "onboarding" || section === "overview" ? "/candidate/onboarding" : "");
  const sharing = useQuery<{ items: any[] }>(section === "privacy" ? "/candidate/sharing" : "");
  const consentRequests = useQuery<{ items: any[] }>(section === "overview" ? "/candidate/consent-requests" : "");
  const privacyQuery = useQuery<Privacy>(section === "privacy" ? "/candidate/privacy" : "");
  const { act, busy } = useAction();
  const [privacy, setPrivacy] = useState<Privacy>({});

  useEffect(() => {
    if (privacyQuery.data) setPrivacy(privacyQuery.data);
  }, [privacyQuery.data]);

  const reload = () => {
    lifecycle.reload();
    applications.reload();
    resumeQuality.reload();
    onboarding.reload();
    sharing.reload();
    consentRequests.reload();
    privacyQuery.reload();
  };

  if (section === "privacy") {
    return (
      <>
        <PageHeader eyebrow="PRIVACY & SHARING" title="Stay in control of your information." description="See who can discover you, what is visible, and where you have granted access." />
        <LoadState loading={privacyQuery.loading || sharing.loading} error={privacyQuery.error || sharing.error} retry={reload}>
          <Panel title="Visibility settings" subtitle="These settings apply to future discovery and profile views.">
            <div className="form-grid">
              {[
                ["recruiter_discoverable", "Recruiters can discover me"],
                ["company_profile_visible", "Companies can view my profile"],
                ["agency_profile_visible", "Agencies can view my profile"],
                ["phone_visible", "Show my phone number"],
                ["email_visible", "Show my email address"],
                ["resume_public", "Make my resume public"],
                ["open_to_work", "Show that I am open to work"],
                ["hide_current_employer", "Hide my current employer"],
              ].map(([key, label]) => (
                <label className="check-row" key={key}>
                  <input type="checkbox" checked={Boolean(privacy[key])} onChange={(event) => setPrivacy({ ...privacy, [key]: event.target.checked })} />
                  <span>{label}</span>
                </label>
              ))}
            </div>
            <div className="form-actions"><Button busy={busy} onClick={() => act(async () => { await send("/candidate/privacy", privacy, "PUT"); privacyQuery.reload(); }, "Privacy settings saved")}>Save visibility</Button></div>
          </Panel>
          <CandidateSharingConsent onSaved={sharing.reload} />
          <Panel title="Data-sharing history" subtitle="Every agency or company share is recorded against the application that created it.">
            {sharing.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Recipient</th><th>Job</th><th>Resume</th><th>Status</th><th>Granted</th></tr></thead><tbody>{sharing.data.items.map((item) => <tr key={item.id}><td>{item.target_type === "AGENCY" ? item.agency : item.company}<small>{item.recruiter || "No recruiter recorded"}</small></td><td>{item.job}</td><td>{item.resume_id || "Profile only"}</td><td><Badge>{item.status}</Badge>{item.status === "GRANTED" && <Button variant="ghost" onClick={() => act(async () => { await send(`/candidate/sharing/${item.id}/revoke`); sharing.reload(); }, "Sharing access revoked")}>Revoke</Button>}</td><td>{item.granted_at ? new Date(item.granted_at).toLocaleString() : "—"}</td></tr>)}</tbody></table></div> : <Empty title="No sharing yet" text="When a company or agency receives your profile, the record will appear here." />}
          </Panel>
          <RelationshipLedgerPanel title="Relationship history" subtitle="Review the active relationships that are visible to your candidate account." />
        </LoadState>
      </>
    );
  }

  if (section === "onboarding") {
    return <CandidateOnboarding onboarding={onboarding} busy={busy} act={act} onSaved={reload} />;
  }

  return (
    <>
      <PageHeader eyebrow="YOUR NEXT CHAPTER" title="Candidate lifecycle" description="One account, one history—from discovery through onboarding and employment." />
      <LoadState loading={lifecycle.loading || onboarding.loading || resumeQuality.loading || applications.loading || consentRequests.loading} error={lifecycle.error || onboarding.error || resumeQuality.error || applications.error || consentRequests.error} retry={reload}>
        {lifecycle.data && <div className="metric-grid"><Panel title="Current status"><div className="hero-metric"><Badge>{lifecycle.data.candidate_status}</Badge><small>Candidate status</small></div></Panel><Panel title="Profile completeness"><div className="hero-metric"><strong>{lifecycle.data.profile_completeness.score}%</strong><small>{lifecycle.data.profile_completeness.missing.length ? `${lifecycle.data.profile_completeness.missing.length} improvements available` : "Ready to share"}</small></div>{lifecycle.data.profile_completeness.missing.slice(0, 3).map((item) => <div className="list-row" key={item}><span>{item}</span><Link to="/profile">Update <ArrowRight size={14} /></Link></div>)}</Panel><Panel title="Privacy"><div className="hero-metric"><ShieldCheck size={22} /><small><Link to="/candidate/privacy">Review visibility and sharing</Link></small></div></Panel></div>}
        <Panel title="Immediate actions"><div className="action-grid"><Link className="action-card" to="/profile"><FileCheck2 size={20} /><strong>Complete profile</strong><span>Keep your professional information current.</span></Link><Link className="action-card" to="/resumes"><Eye size={20} /><strong>Review resumes</strong><span>Choose the right resume for each role.</span></Link><Link className="action-card" to="/candidate/onboarding"><CheckCircle2 size={20} /><strong>Onboarding</strong><span>Complete documents after accepting an offer.</span></Link><Link className="action-card" to="/candidate/privacy"><LockKeyhole size={20} /><strong>Privacy & sharing</strong><span>See who has access to your profile.</span></Link></div></Panel>
        <Panel title="Resume readiness" subtitle="Quality signals are explainable and do not replace your own review.">{resumeQuality.data?.items?.length ? <div className="stack-list">{resumeQuality.data.items.map((resume) => <div className="list-row" key={resume.id}><span><strong>{resume.name}</strong><small>{resume.parser?.confidence} parser confidence · {resume.duplicate_version_count > 1 ? `${resume.duplicate_version_count} matching versions` : "No duplicate version detected"}</small></span><Badge>{resume.ats_score} · {resume.quality_label}</Badge></div>)}</div> : <Empty title="No active resume" text="Upload a resume to receive quality and parser-confidence signals." />}</Panel>
        <Panel title="Agency consent requests" subtitle="Review the agency, recruiter, company, job, and information scope before authorizing representation.">
          {consentRequests.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Agency / recruiter</th><th>Company job</th><th>Status / scope</th><th>Decision</th></tr></thead><tbody>{consentRequests.data.items.map((item) => <tr key={item.id}><td>{item.agency?.name}<small>{item.recruiter?.name || "Recruiter recorded in request"}</small></td><td>{item.job?.title}<small>{item.job?.company}</small></td><td><Badge>{item.status}</Badge><small>{Object.entries(item.scope || {}).filter(([, enabled]) => Boolean(enabled)).map(([key]) => key.replaceAll("_", " ")).join(", ") || "No data scope specified"}</small><small>{(item.consent_types || []).join(", ")}</small></td><td>{item.status === "REQUESTED" ? <div className="inline-actions"><Button busy={busy} onClick={() => act(async () => { await send(`/candidate/consent-requests/${item.id}/decision`, { decision: "APPROVE", note: "I approve this representation request." }); reload(); }, "Agency representation approved")}>Approve</Button><Button variant="ghost" busy={busy} onClick={() => act(async () => { await send(`/candidate/consent-requests/${item.id}/decision`, { decision: "REJECT", note: "I do not approve this request." }); reload(); }, "Agency representation rejected")}>Reject</Button></div> : <Badge>{item.status}</Badge>}</td></tr>)}</tbody></table></div> : <Empty title="No consent requests" text="Agency representation requests will appear here for review." />}
        </Panel>
        <Panel title="Recent applications" action={<Link to="/applications">Open application center <ArrowRight size={14} /></Link>}>
          {applications.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Role</th><th>Company</th><th>Status</th><th>Owner</th><th>Action</th></tr></thead><tbody>{applications.data.items.slice(0, 8).map((item) => <tr key={item.id}><td><Link to={`/applications/${item.id}`}>{item.job.title}</Link></td><td>{item.job.company}</td><td><Badge>{item.canonical_status || item.status}</Badge></td><td>{item.current_owner}</td><td>{!["WITHDRAWN", "REJECTED", "HIRED", "OFFER_ACCEPTED", "OFFER_DECLINED"].includes(item.status) && <Button variant="ghost" busy={busy} onClick={() => act(async () => { await send(`/candidate/applications/${item.id}/withdraw`, { note: "I am withdrawing this application." }); applications.reload(); lifecycle.reload(); }, "Application withdrawn")}>Withdraw</Button>}</td></tr>)}</tbody></table></div> : <Empty title="No applications yet" text="Discover a role and bring it into your application center." />}
        </Panel>
        <Panel title="Lifecycle timeline"><div className="timeline">{lifecycle.data?.events?.length ? lifecycle.data.events.slice(0, 8).map((event) => <div className="timeline-item" key={event.id}><span className="timeline-dot" /><div><strong>{event.status.replaceAll("_", " ")}</strong><small>{new Date(event.created_at).toLocaleString()}</small><p>{event.note}</p></div></div>) : <Empty title="Your journey starts here" text="Profile, application, interview, offer, and onboarding events will appear in this timeline." />}</div></Panel>
      </LoadState>
    </>
  );
}
