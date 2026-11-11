import { useState } from "react";
import { send } from "../api";
import type { Row } from "../api";
import { Button, Field, Panel, useAction } from "../ui";

// Preserve the rest of the persisted job when using the full-update endpoint.
const fields = ["title", "company", "location", "description", "url", "skills", "work_mode", "employment_type", "salary_min", "salary_max", "currency", "experience_min", "experience_max", "application_deadline", "responsibilities", "required_qualifications", "mandatory_skills", "preferred_skills", "mandatory_skill_proficiency", "preferred_skill_proficiency", "education", "certifications", "vacancies", "recruiter_contact", "round1_mode", "hiring_mode"];

export function CompanyJobEditor({ jobs, scope = "company", onRefresh }: { jobs: Row[]; scope?: "company" | "agency"; onRefresh: () => void }) {
  const [id, setId] = useState("");
  const [form, setForm] = useState({ title: "", company: "", location: "", description: "", url: "" });
  const { act, busy } = useAction();
  const eligible = jobs.filter((job) => job.posting_type === scope.toUpperCase() && !["CLOSED", "EXPIRED", "ARCHIVED"].includes(job.lifecycle_status));
  const job = eligible.find((item) => item.id === id);
  return <Panel title="Edit job details" subtitle="Update an existing posting while preserving its salary, skills and hiring configuration.">
    <Field label="Job to edit"><select value={id} onChange={(event) => { const selected = eligible.find((item) => item.id === event.target.value); setId(event.target.value); setForm({ title: selected?.title || "", company: selected?.company || "", location: selected?.location || "", description: selected?.description || "", url: selected?.url || "" }); }}><option value="">Select posting</option>{eligible.map((item) => <option key={item.id} value={item.id}>{item.title}</option>)}</select></Field>
    {job && <form className="form-grid compact-grid" onSubmit={(event) => { event.preventDefault(); act(async () => {
      const existing = { ...(job.details || {}), ...job };
      const payload: Record<string, unknown> = Object.fromEntries(fields.filter((key) => existing[key] !== undefined).map((key) => [key, existing[key]]));
      if (!payload.recruiter_contact) payload.recruiter_contact = null;
      if (payload.application_deadline && !/[zZ]|[+-]\d\d:\d\d$/.test(String(payload.application_deadline))) payload.application_deadline += "Z";
      if (scope === "agency") payload.client_organization_id = job.organization_id || null;
      await send(`/${scope}/jobs/${job.id}`, { ...payload, ...form, submit_for_review: false }, "PUT"); onRefresh();
    }, "Job details saved"); }}>
      <Field label="Edited job title"><input required minLength={2} value={form.title} onChange={(event) => setForm({ ...form, title: event.target.value })} /></Field>
      <Field label="Edited company"><input required minLength={2} value={form.company} onChange={(event) => setForm({ ...form, company: event.target.value })} /></Field>
      <Field label="Edited location"><input value={form.location} onChange={(event) => setForm({ ...form, location: event.target.value })} /></Field>
      <Field label="Edited job URL"><input required type="url" value={form.url} onChange={(event) => setForm({ ...form, url: event.target.value })} /></Field>
      <Field label="Edited description"><textarea required minLength={20} value={form.description} onChange={(event) => setForm({ ...form, description: event.target.value })} /></Field>
      <Button type="submit" busy={busy}>Save job details</Button>
    </form>}
  </Panel>;
}
