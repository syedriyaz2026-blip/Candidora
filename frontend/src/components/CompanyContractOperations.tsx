import { useState } from "react";
import { send } from "../api";
import type { Row } from "../api";
import { Badge, Button, Field, LoadState, Panel, useAction, useQuery } from "../ui";

export function CompanyContractOperations({ contracts, onRefresh }: { contracts: Row[]; onRefresh: () => void }) {
  const [contractId, setContractId] = useState("");
  const [paymentTerms, setPaymentTerms] = useState("");
  const [note, setNote] = useState("");
  const [metric, setMetric] = useState("time_to_submit");
  const [unit, setUnit] = useState("hours");
  const [target, setTarget] = useState("");
  const versions = useQuery<{ items: Row[] }>(contractId ? `/company/client-contracts/${contractId}/versions` : "");
  const slas = useQuery<{ items: Row[] }>(contractId ? `/company/client-contracts/${contractId}/sla` : "");
  const { act, busy } = useAction();
  return <Panel title="Contract versions and service targets" subtitle="Submit controlled payment-term revisions and review the contract's service targets.">
    <Field label="Contract to manage"><select value={contractId} onChange={(event) => { setContractId(event.target.value); setPaymentTerms(""); setNote(""); }}><option value="">Select contract</option>{contracts.map((row) => <option key={row.id} value={row.id}>{row.title} · {row.status}</option>)}</select></Field>
    {contractId && <>
      <LoadState loading={versions.loading} error={versions.error} retry={versions.reload}>{versions.data?.items.map((version) => <div className="list-row" key={version.id}><span>Version {version.version_number} · {version.change_note}</span><Badge>{version.status}</Badge></div>)}</LoadState>
      <form className="form-grid compact-grid" onSubmit={(event) => { event.preventDefault(); act(async () => {
        await send(`/company/client-contracts/${contractId}/revision`, { payment_terms: paymentTerms, change_note: note }); setPaymentTerms(""); setNote(""); versions.reload(); onRefresh();
      }, "Contract revision awaits approval"); }}>
        <Field label="Revised payment terms"><input required maxLength={120} value={paymentTerms} onChange={(event) => setPaymentTerms(event.target.value)} /></Field>
        <Field label="Contract revision reason"><input required value={note} onChange={(event) => setNote(event.target.value)} /></Field>
        <Button type="submit" busy={busy} disabled={contracts.find((row) => row.id === contractId)?.status === "TERMINATED"}>Submit company revision</Button>
      </form>
      <LoadState loading={slas.loading} error={slas.error} retry={slas.reload}>{slas.data?.items.map((sla) => <p key={sla.id}>{String(sla.metric).replaceAll("_", " ")}: {sla.target_value} {sla.unit} · {sla.measurement_period}</p>)}</LoadState>
      <form className="form-grid compact-grid" onSubmit={(event) => { event.preventDefault(); act(async () => {
        await send(`/company/client-contracts/${contractId}/sla`, { metric, unit, target_value: Number(target), measurement_period: "monthly" }, "PUT"); slas.reload();
      }, "Contract service target saved"); }}>
        <Field label="Service metric"><select value={metric} onChange={(event) => setMetric(event.target.value)}>{["time_to_submit", "time_to_feedback", "placement_rate", "response_time", "quality_score"].map((value) => <option key={value} value={value}>{value.replaceAll("_", " ")}</option>)}</select></Field>
        <Field label="Target value"><input required min="0" type="number" step="any" value={target} onChange={(event) => setTarget(event.target.value)} /></Field>
        <Field label="Target unit"><select value={unit} onChange={(event) => setUnit(event.target.value)}>{["hours", "days", "percentage", "count", "score"].map((value) => <option key={value}>{value}</option>)}</select></Field>
        <Button type="submit" busy={busy}>Save service target</Button>
      </form>
    </>}
  </Panel>;
}
