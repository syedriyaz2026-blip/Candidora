import { useState } from "react";
import { send } from "../api";
import type { Row } from "../api";
import { Badge, Button, Empty, Field, LoadState, Panel, useAction, useQuery } from "../ui";

type Props = {
  jobs: Row[];
  contracts: Row[];
};

export function AgencySharePanel({ jobs, contracts }: Props) {
  const [jobId, setJobId] = useState("");
  const [agencyId, setAgencyId] = useState("");
  const [contractId, setContractId] = useState("");
  const [deadline, setDeadline] = useState("");
  const [maxSubmissions, setMaxSubmissions] = useState("");
  const shares = useQuery<{ items: Row[] }>(jobId ? `/company/jobs/${jobId}/agency-shares` : "");
  const { act, busy } = useAction();
  const activeJobs = jobs.filter((job) => ["AGENCY_ONLY", "DIRECT_AND_AGENCY"].includes(job.hiring_mode));
  const activeContracts = contracts.filter((contract) => contract.status === "ACTIVE");
  const createShare = () => act(async () => {
    await send(`/company/jobs/${jobId}/agency-shares`, {
      agency_id: agencyId.trim(),
      contract_id: contractId,
      submission_deadline: deadline ? new Date(deadline).toISOString() : null,
      max_submissions: maxSubmissions === "" ? null : Number(maxSubmissions),
    });
    setAgencyId("");
    setDeadline("");
    setMaxSubmissions("");
    shares.reload();
  }, "Agency assignment created");

  return <Panel title="Agency partners" subtitle="Assign approved agencies to specific jobs with contract-bound, revocable access.">
    <div className="form-grid compact-grid">
      <Field label="Company job"><select value={jobId} onChange={(event) => setJobId(event.target.value)}><option value="">Select a job</option>{activeJobs.map((job) => <option key={job.id} value={job.id}>{job.title}</option>)}</select></Field>
      <Field label="Agency ID" hint="Use the verified agency identifier"><input value={agencyId} onChange={(event) => setAgencyId(event.target.value)} placeholder="Agency ID" /></Field>
      <Field label="Active contract"><select value={contractId} onChange={(event) => setContractId(event.target.value)}><option value="">Select a contract</option>{activeContracts.map((contract) => <option key={contract.id} value={contract.id}>{contract.title} · {contract.agency_id}</option>)}</select></Field>
      <Field label="Submission deadline"><input type="datetime-local" value={deadline} onChange={(event) => setDeadline(event.target.value)} /></Field>
      <Field label="Maximum submissions"><input type="number" min="1" value={maxSubmissions} onChange={(event) => setMaxSubmissions(event.target.value)} placeholder="Optional" /></Field>
      <div className="inline-actions"><Button disabled={!jobId || !agencyId.trim() || !contractId} busy={busy} onClick={createShare}>Assign agency</Button></div>
    </div>
    {jobId && <LoadState loading={shares.loading} error={shares.error} retry={shares.reload}>
      {shares.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Agency</th><th>Status</th><th>Deadline</th><th>Submissions</th><th /></tr></thead><tbody>{shares.data.items.map((share) => <tr key={share.id}><td>{share.agency_name || share.agency_id}</td><td><Badge>{share.status}</Badge></td><td>{share.submission_deadline ? new Date(share.submission_deadline).toLocaleString() : "No deadline"}</td><td>{share.max_submissions ?? "Unlimited"}</td><td>{!["REVOKED", "EXPIRED"].includes(share.status) && <Button variant="ghost" busy={busy} onClick={() => act(async () => { await send(`/company/agency-shares/${share.id}/revoke`, undefined, "POST"); shares.reload(); }, "Agency assignment revoked")}>Revoke</Button>}</td></tr>)}</tbody></table></div> : <Empty title="No agency assignments" text="Assign an approved agency to this job to begin contract-bound sourcing." />}
    </LoadState>}
  </Panel>;
}
