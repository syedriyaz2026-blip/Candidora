import { useState } from "react";
import { api, send } from "../api";
import { Badge, Button, Empty, Panel, useAction, useQuery } from "../ui";
import type { Row } from "../api";

const initialForm = () => ({ period_year: String(new Date().getFullYear()), period_month: "", rows: "[]", wage_ceiling: "15000", employee_rate: "0.12", employer_rate: "0.12", eps_rate: "0.0833", use_ceiling: true });

export function PfBatchPanel({ visible }: { visible: boolean }) {
  const batches = useQuery<{ items: Row[] }>(visible ? "/statutory/pf/monthly-batches" : "");
  const [form, setForm] = useState(initialForm);
  const [editingId, setEditingId] = useState("");
  const [details, setDetails] = useState<Row | null>(null);
  const { act, busy } = useAction();
  if (!visible) return null;
  const inspect = async (row: Row) => {
    const value = await api<Row>(`/statutory/pf/monthly-batches/${row.id}`);
    setDetails(value);
    if (["UPLOADED", "VALIDATION_FAILED"].includes(value.status)) {
      setEditingId(row.id);
      const rules = value.totals?.rules || value.rows?.[0]?.rules || {};
      setForm({ ...initialForm(), ...Object.fromEntries(Object.entries(rules).map(([key, val]) => [key, key === "use_ceiling" ? val : String(val)])), period_year: String(value.period_year), period_month: String(value.period_month), rows: JSON.stringify(value.input_rows || value.rows.map((item: Row) => ({ employee_number: item.employee_number, uan: item.uan, gross_basic_monthly: item.gross_basic_monthly, working_days: item.working_days })), null, 2) });
    }
  };
  return <Panel title="PF monthly preparation" subtitle="Validate configured contributions, prepare local working and challan files, then hand off to a portal operator. Portal-ready does not confirm payment or filing.">
    <form onSubmit={(event) => { event.preventDefault(); act(async () => {
      const payload = { rows: JSON.parse(form.rows), wage_ceiling: Number(form.wage_ceiling), employee_rate: Number(form.employee_rate), employer_rate: Number(form.employer_rate), eps_rate: Number(form.eps_rate), use_ceiling: form.use_ceiling };
      const result = await send(editingId ? `/statutory/pf/monthly-batches/${editingId}` : "/statutory/pf/monthly-batches", editingId ? payload : { ...payload, period_year: Number(form.period_year), period_month: Number(form.period_month) }, editingId ? "PUT" : "POST");
      setDetails(await api<Row>(`/statutory/pf/monthly-batches/${result.id}`));
      if (result.status === "VALIDATION_FAILED") setEditingId(result.id);
      else { setForm(initialForm()); setEditingId(""); }
      batches.reload();
    }, "PF validation recorded; review the batch status"); }}>
      <div className="inline-actions">
        <label>Year<input required disabled={!!editingId} type="number" min="2000" max="2100" aria-label="PF period year" value={form.period_year} onChange={(e) => setForm({ ...form, period_year: e.target.value })} /></label>
        <label>Month<input required disabled={!!editingId} type="number" min="1" max="12" aria-label="PF period month" value={form.period_month} onChange={(e) => setForm({ ...form, period_month: e.target.value })} /></label>
        {([['wage_ceiling', 'Wage ceiling'], ['employee_rate', 'Employee rate'], ['employer_rate', 'Employer rate'], ['eps_rate', 'EPS rate']] as const).map(([key, label]) => <label key={key}>{label}<input required type="number" step="any" min="0" max={key === "wage_ceiling" ? undefined : 1} aria-label={label} value={form[key]} onChange={(e) => setForm({ ...form, [key]: e.target.value })} /></label>)}
        <label><input type="checkbox" checked={form.use_ceiling} onChange={(e) => setForm({ ...form, use_ceiling: e.target.checked })} />Apply wage ceiling</label>
      </div>
      <p>Rates are decimal fractions. Confirm the applicable configuration before preparing a batch.</p>
      <label>Employee input rows<textarea required rows={5} aria-label="PF rows JSON" value={form.rows} onChange={(e) => setForm({ ...form, rows: e.target.value })} /></label>
      <p>Each row needs employee_number and gross_basic_monthly; uan and working_days are optional. Correct all reported rows before generating working.</p>
      <div className="inline-actions"><Button busy={busy} type="submit">{editingId ? "Save corrected batch" : "Upload batch"}</Button>{editingId && <Button variant="ghost" onClick={() => { setEditingId(""); setForm(initialForm()); setDetails(null); }}>Cancel editing</Button>}</div>
    </form>
    {batches.error && <p role="alert">{batches.error}</p>}
    {details && <div aria-live="polite"><h3>Batch review: {details.status}</h3>{details.errors?.length > 0 ? <ul>{details.errors.map((error: Row, index: number) => <li key={index}>Row {error.row} ({error.employee_number}): {error.errors.join("; ")}</li>)}</ul> : <p>No row validation errors.</p>}{details.totals?.challan && <p>Total payable: {details.totals.challan.total_payable}. Local preparation only; provider payment is unverified.</p>}</div>}
    {batches.loading ? <p role="status">Loading PF batches…</p> : batches.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Period</th><th>Local preparation</th><th>Government filing</th><th>Payment</th><th>Errors</th><th>Actions</th></tr></thead><tbody>{batches.data.items.map((row) => <tr key={row.id}><td>{row.period_year}-{String(row.period_month).padStart(2, "0")}</td><td><Badge>{row.status}</Badge></td><td>Not verified</td><td>Not verified</td><td>{row.errors}</td><td><div className="inline-actions"><Button variant="secondary" busy={busy} onClick={() => act(() => inspect(row), "")}>{["UPLOADED", "VALIDATION_FAILED"].includes(row.status) ? "Review / correct" : "Review"}</Button>{row.status === "UPLOADED" && <Button busy={busy} onClick={() => act(async () => { await send(`/statutory/pf/monthly-batches/${row.id}/generate-working`); batches.reload(); await inspect(row); setEditingId(""); }, "PF working generated")}>Generate working</Button>}{row.status === "WORKING_GENERATED" && <Button busy={busy} onClick={() => act(async () => { await send(`/statutory/pf/monthly-batches/${row.id}/challan`); batches.reload(); await inspect(row); }, "PF challan prepared")}>Prepare challan</Button>}{row.status === "CHALLAN_READY" && <Button busy={busy} onClick={() => act(async () => { await send(`/statutory/pf/monthly-batches/${row.id}/portal-submission-ready`); batches.reload(); await inspect(row); }, "Marked locally ready")}>Mark portal-ready</Button>}</div></td></tr>)}</tbody></table></div> : !batches.error && <Empty title="No PF batches" text="Upload a monthly PF input batch to begin local processing." />}
  </Panel>;
}
