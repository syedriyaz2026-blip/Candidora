import { useEffect, useState } from "react";
import { send } from "../api";
import type { Row } from "../api";
import { Button, Empty, Field, LoadState, Panel, useAction, useQuery } from "../ui";

type Scope = "company" | "agency";
type Draft = { editorId: string; name: string; key: string; interview_type: string; stage_type: string; visibility: string; config: Record<string, any> };
let sequence = 0;
const draft = (row: Partial<Draft> = {}): Draft => ({ editorId: `workflow-row-${++sequence}`, name: "", key: "", interview_type: "HUMAN_INTERVIEW", stage_type: "CUSTOM", visibility: "BOTH", config: {}, ...row });
const list = (text: string) => text.split(",").map((value) => value.trim()).filter(Boolean);
const interviewTypes = ["AI", "RECRUITER_SCREEN", "Q_AND_A", "TECHNICAL_ASSESSMENT", "CODING_TASK", "LIVE_VIDEO", "BROWSER_ASSESSMENT", "HUMAN_INTERVIEW", "HR_MANAGERIAL"];

export function CompanyWorkflowEditors({ jobs, scope = "company", onRefresh }: { jobs: Row[]; scope?: Scope; onRefresh: () => void }) {
  const [jobId, setJobId] = useState("");
  const eligible = jobs.filter((job) => job.posting_type === scope.toUpperCase());
  return <Panel title="Interview rounds and recruitment stages" subtitle="Add, remove, reorder and configure each round or stage independently. Existing settings are preserved.">
    <Field label={`${scope} workflow editor job`}><select value={jobId} onChange={(event) => setJobId(event.target.value)}><option value="">Select owned job</option>{eligible.map((job) => <option key={job.id} value={job.id}>{job.title}</option>)}</select></Field>
    {eligible.some((job) => job.id === jobId) ? <WorkflowForms key={`${scope}-${jobId}`} jobId={jobId} scope={scope} onRefresh={onRefresh} /> : <Empty title="Choose a workflow job" text="Shared company jobs are managed by the company that owns the posting." />}
  </Panel>;
}

function WorkflowForms({ jobId, scope, onRefresh }: { jobId: string; scope: Scope; onRefresh: () => void }) {
  const interviews = useQuery<{ rounds: Row[] }>(`/${scope}/jobs/${jobId}/interview-workflow`);
  const stages = useQuery<{ stages?: Row[]; workflow?: Row[] }>(`/${scope}/jobs/${jobId}/${scope === "agency" ? "pipeline" : "recruitment-workflow"}`);
  return <div className="page-stack">
    <LoadState loading={interviews.loading} error={interviews.error} retry={interviews.reload}>
      {interviews.data && <WorkflowForm kind="round" rows={interviews.data.rounds || []} endpoint={`/${scope}/jobs/${jobId}/interview-workflow`} onRefresh={() => { interviews.reload(); onRefresh(); }} />}
    </LoadState>
    <LoadState loading={stages.loading} error={stages.error} retry={stages.reload}>
      {stages.data && <WorkflowForm kind="stage" rows={(scope === "agency" ? stages.data.workflow : stages.data.stages) || []} endpoint={`/${scope}/jobs/${jobId}/recruitment-workflow`} onRefresh={() => { stages.reload(); onRefresh(); }} />}
    </LoadState>
  </div>;
}

export function WorkflowForm({ kind, rows, endpoint, onRefresh }: { kind: "round" | "stage"; rows: Row[]; endpoint: string; onRefresh: () => void }) {
  const [items, setItems] = useState<Draft[]>([]);
  const { act, busy } = useAction();
  useEffect(() => setItems(rows.map((row) => draft({ name: row.name, key: row.key || "", interview_type: row.interview_type || "HUMAN_INTERVIEW", stage_type: row.stage_type || "CUSTOM", visibility: row.visibility || "BOTH", config: { ...(row.config || {}) } }))), [rows]);
  const update = (id: string, values: Partial<Draft>) => setItems((current) => current.map((item) => item.editorId === id ? { ...item, ...values } : item));
  const move = (index: number, direction: number) => setItems((current) => { const result = [...current]; [result[index], result[index + direction]] = [result[index + direction], result[index]]; return result; });
  const title = kind === "round" ? "Interview rounds" : "Recruitment stages";
  return <form className="page-stack" aria-label={`${title} editor`} onSubmit={(event) => { event.preventDefault(); act(async () => {
    if (kind === "stage" && new Set(items.map((item) => item.key.trim().toLowerCase())).size !== items.length) throw new Error("Each stage needs a unique key.");
    const values = items.map((item, index) => ({ name: item.name, position: index + 1, config: item.config, ...(kind === "round" ? { interview_type: item.interview_type } : { key: item.key, stage_type: item.stage_type, visibility: item.visibility }) }));
    await send(endpoint, kind === "round" ? { rounds: values } : { stages: values }, "PUT"); onRefresh();
  }, `${title} saved`); }}>
    <h3>{title}</h3>
    {items.map((item, index) => {
      const label = `${kind === "round" ? "Round" : "Stage"} ${index + 1}`;
      const config = (values: Record<string, unknown>) => update(item.editorId, { config: { ...item.config, ...values } });
      return <fieldset key={item.editorId} className="form-grid compact-grid"><legend>{label}</legend>
        <Field label={`${label} name`}><input required minLength={2} maxLength={160} value={item.name} onChange={(e) => update(item.editorId, { name: e.target.value })} /></Field>
        {kind === "stage" ? <>
          <Field label={`${label} key`}><input required minLength={2} maxLength={40} pattern="[a-zA-Z0-9_-]+" value={item.key} onChange={(e) => update(item.editorId, { key: e.target.value })} /></Field>
          <Field label={`${label} type`}><select value={item.stage_type} onChange={(e) => update(item.editorId, { stage_type: e.target.value })}>{["SCREENING", "ASSESSMENT", "INTERVIEW", "OFFER", "DECISION", "CUSTOM"].map((value) => <option key={value}>{value}</option>)}</select></Field>
          <Field label={`${label} visibility`}><select value={item.visibility} onChange={(e) => update(item.editorId, { visibility: e.target.value })}><option value="INTERNAL">Internal only</option><option value="COMPANY">Company</option><option value="BOTH">Agency and company</option></select></Field>
        </> : <>
          <Field label={`${label} type`}><select value={item.interview_type} onChange={(e) => update(item.editorId, { interview_type: e.target.value })}>{interviewTypes.map((value) => <option key={value}>{value}</option>)}</select></Field>
          <Field label={`${label} duration minutes`}><input required type="number" min="5" max="480" value={item.config.duration_minutes ?? 30} onChange={(e) => config({ duration_minutes: Number(e.target.value) })} /></Field>
          <Field label={`${label} question count`}><input required type="number" min="1" max="100" value={item.config.question_count ?? 10} onChange={(e) => config({ question_count: Number(e.target.value) })} /></Field>
          <Field label={`${label} passing score`}><input required type="number" min="0" max="100" step="any" value={item.config.passing_score ?? 60} onChange={(e) => config({ passing_score: Number(e.target.value) })} /></Field>
          <Field label={`${label} difficulty`}><select value={item.config.difficulty || "MODERATE"} onChange={(e) => config({ difficulty: e.target.value })}>{["EASY", "MODERATE", "ADVANCED", "EXPERT"].map((value) => <option key={value}>{value}</option>)}</select></Field>
          <Field label={`${label} experience level`}><input pattern="[A-Z0-9_]+" maxLength={40} value={item.config.experience_level || "MID_LEVEL"} onChange={(e) => config({ experience_level: e.target.value.toUpperCase() })} /></Field>
          {(["reviewer_user_ids", "scorecard", "subjects", "sections"] as const).map((key) => <Field key={key} label={`${label} ${key.replaceAll("_", " ")}`} hint="Comma-separated"><input value={Array.isArray(item.config[key]) ? item.config[key].join(", ") : ""} onChange={(e) => config({ [key]: list(e.target.value) })} /></Field>)}
          <Field label={`${label} decision rule`}><select value={item.config.decision_rule || "UNANIMOUS_PASS"} onChange={(e) => config({ decision_rule: e.target.value })}><option value="UNANIMOUS_PASS">Unanimous pass</option><option value="MAJORITY_PASS">Majority pass</option></select></Field>
          <label className="check-field"><input aria-label={`${label} require proctoring`} type="checkbox" checked={Boolean(item.config.proctoring?.required)} onChange={(e) => config({ proctoring: { ...(item.config.proctoring || {}), required: e.target.checked } })} />Require consent-based proctoring</label>
          <label className="check-field"><input aria-label={`${label} human review`} type="checkbox" checked={item.config.human_review ?? true} onChange={(e) => config({ human_review: e.target.checked })} />Human review required</label>
        </>}
        <Field label={`${label} instructions`}><textarea value={item.config.instructions || ""} onChange={(e) => config({ instructions: e.target.value })} /></Field>
        <div className="inline-actions">
          <Button variant="secondary" disabled={index === 0 || busy} onClick={() => move(index, -1)}>Move {label.toLowerCase()} up</Button>
          <Button variant="secondary" disabled={index === items.length - 1 || busy} onClick={() => move(index, 1)}>Move {label.toLowerCase()} down</Button>
          <Button variant="ghost" disabled={busy} onClick={() => setItems((current) => current.filter((value) => value.editorId !== item.editorId))}>Remove {label.toLowerCase()}</Button>
        </div>
      </fieldset>;
    })}
    {kind === "stage" && <small>Candidates in removed stages move to the first active stage when saved.</small>}
    <div className="inline-actions"><Button variant="secondary" disabled={items.length >= 100 || busy} onClick={() => setItems((current) => [...current, draft({ name: `${kind === "round" ? "Round" : "Stage"} ${current.length + 1}`, key: `stage-${sequence + 1}` })])}>Add {kind}</Button><Button type="submit" busy={busy} disabled={kind === "stage" && items.length === 0}>Save {title.toLowerCase()}</Button></div>
  </form>;
}
