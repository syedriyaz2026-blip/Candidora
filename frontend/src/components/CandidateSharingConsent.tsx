import { useState } from "react";
import { send } from "../api";
import { Button, Empty, Field, LoadState, Panel, useAction, useQuery } from "../ui";

export function CandidateSharingConsent({ onSaved }: { onSaved: () => void }) {
  const applications = useQuery<{ items: any[] }>("/candidate/applications");
  const resumes = useQuery<any[]>("/resumes");
  const { act, busy } = useAction();
  const [applicationId, setApplicationId] = useState("");
  const [targetType, setTargetType] = useState("COMPANY");
  const [resumeId, setResumeId] = useState("");
  const eligible = applications.data?.items.filter((item) => item.job.organization_id || item.job.agency_id) || [];
  const application = eligible.find((item) => item.id === applicationId) || eligible[0];
  const recipientType = targetType === "AGENCY" && application?.job.agency_id ? "AGENCY" : application?.job.organization_id ? "COMPANY" : "AGENCY";
  const targetId = recipientType === "COMPANY" ? application?.job.organization_id : application?.job.agency_id;
  return <Panel title="Grant application sharing" subtitle="Choose the recipient and exactly which resume to share for an existing application.">
    <LoadState loading={applications.loading || resumes.loading} error={applications.error || resumes.error} retry={() => { applications.reload(); resumes.reload(); }}>
      {!application ? <Empty title="No eligible applications" text="Apply to a company or agency role before granting application-specific sharing." /> : <form onSubmit={(event) => {
        event.preventDefault();
        act(async () => {
          await send("/candidate/sharing", { application_id: application.id, target_type: recipientType, target_id: targetId, resume_id: resumeId || null, scope: { profile: true, resume: Boolean(resumeId) }, consent_types: resumeId ? ["PROFILE_SHARING", "RESUME_SHARING"] : ["PROFILE_SHARING"] });
          onSaved();
        }, "Sharing consent recorded");
      }}>
        <div className="form-grid">
          <Field label="Application to share"><select value={application.id} onChange={(event) => { setApplicationId(event.target.value); setTargetType("COMPANY"); }}>{eligible.map((item) => <option key={item.id} value={item.id}>{item.job.title} · {item.job.company}</option>)}</select></Field>
          <Field label="Sharing recipient"><select value={recipientType} onChange={(event) => setTargetType(event.target.value)}>{application.job.organization_id && <option value="COMPANY">Company · {application.job.company}</option>}{application.job.agency_id && <option value="AGENCY">Agency · {application.job.agency_name || application.job.agency_id}</option>}</select></Field>
          <Field label="Resume to share"><select value={resumeId} onChange={(event) => setResumeId(event.target.value)}><option value="">Profile only</option>{resumes.data?.filter((resume) => !resume.archived && !resume.deleted_at).map((resume) => <option key={resume.id} value={resume.id}>{resume.name}</option>)}</select></Field>
        </div>
        <p>This grants access to your profile{resumeId ? " and the selected resume" : ""} for this application. You can revoke it below.</p>
        <Button type="submit" busy={busy} disabled={!targetId}>Grant sharing consent</Button>
      </form>}
    </LoadState>
  </Panel>;
}
