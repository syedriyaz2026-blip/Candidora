import { useState } from "react";
import { send } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";

const checks = ["staging_deployment", "hosted_ci", "browser_e2e", "legal_signoff", "external_penetration_test", "backup_restore_rehearsal"] as const;
export function LaunchControls({ visible }: { visible: boolean }) {
  const readiness = useQuery<{ checks: Record<string, boolean>; evidence: Record<string, { evidence?: string }> }>(visible ? "/people/launch-readiness" : "");
  const [evidence, setEvidence] = useState<Record<string, string>>({});
  const { act } = useAction();
  if (!visible) return null;
  const data = readiness.data;
  return <Panel title="Launch evidence controls" subtitle="Record or revoke verifiable evidence for every production gate; every change is audited.">{data ? <div className="table-wrap"><table><thead><tr><th>Control</th><th>Status</th><th>Evidence reference</th><th>Action</th></tr></thead><tbody>{checks.map((check) => <tr key={check}><td>{check.replaceAll("_", " ")}</td><td><Badge>{data.checks?.[check] ? "COMPLETE" : "PENDING"}</Badge></td><td><input aria-label={`${check} evidence`} placeholder={data.evidence?.[check]?.evidence || "Ticket, document, or test reference"} value={evidence[check] || ""} onChange={(event) => setEvidence({ ...evidence, [check]: event.target.value })} /></td><td><div className="inline-actions"><Button disabled={!evidence[check]?.trim()} onClick={() => act(async () => { await send("/people/launch-controls", { check, complete: true, evidence: evidence[check].trim() }, "PATCH"); readiness.reload(); }, "Launch evidence recorded")}>Mark complete</Button>{data.checks?.[check] ? <Button variant="ghost" onClick={() => act(async () => { await send("/people/launch-controls", { check, complete: false, evidence: "Revoked pending re-verification" }, "PATCH"); readiness.reload(); }, "Launch evidence revoked")}>Revoke</Button> : null}</div></td></tr>)}</tbody></table></div> : <Empty title="Loading launch controls" text="Evidence checks will appear here." />}</Panel>;
}
