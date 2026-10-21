import { useEffect, useState } from "react";
import { send } from "../api";
import { Button, Empty, Panel, useAction, useQuery } from "../ui";
import type { Row } from "../api";

export function CompanySkillRequirements() {
  const jobs = useQuery<{ items: Row[] }>("/company/jobs");
  const [selected, setSelected] = useState("");
  const [mandatory, setMandatory] = useState("");
  const [preferred, setPreferred] = useState("");
  const [proficiency, setProficiency] = useState('{"Python":"advanced"}');
  const [preferredProficiency, setPreferredProficiency] = useState("{}");
  const { act } = useAction();
  const job = jobs.data?.items?.find((row) => row.id === selected);
  useEffect(() => {
    if (!job) return;
    setMandatory((job.mandatory_skills || job.skills || []).join(", "));
    setPreferred((job.preferred_skills || []).join(", "));
    setProficiency(JSON.stringify(job.mandatory_skill_proficiency || {}, null, 0));
    setPreferredProficiency(JSON.stringify(job.preferred_skill_proficiency || {}, null, 0));
  }, [job]);
  return <Panel title="Skill requirements & proficiency" subtitle="Updating skills re-scores existing applications and returns a published job to review.">{jobs.data?.items?.length ? <form className="inline-actions" onSubmit={(event) => { event.preventDefault(); act(async () => { let levels: Record<string, string>; let preferredLevels: Record<string, string>; try { levels = JSON.parse(proficiency); preferredLevels = JSON.parse(preferredProficiency); } catch { throw new Error("Proficiency must be valid JSON"); } await send(`/company/jobs/${selected}/requirements`, { mandatory_skills: mandatory.split(",").map((x) => x.trim()).filter(Boolean), preferred_skills: preferred.split(",").map((x) => x.trim()).filter(Boolean), mandatory_skill_proficiency: levels, preferred_skill_proficiency: preferredLevels }); jobs.reload(); }, "Skill requirements updated"); }}><select required aria-label="Requirements job" value={selected} onChange={(event) => setSelected(event.target.value)}><option value="">Select job</option>{jobs.data.items.map((row) => <option key={row.id} value={row.id}>{row.title} · {row.lifecycle_status}</option>)}</select><input aria-label="Mandatory skills" placeholder="Mandatory skills, comma-separated" value={mandatory} onChange={(event) => setMandatory(event.target.value)} /><input aria-label="Preferred skills" placeholder="Preferred skills, comma-separated" value={preferred} onChange={(event) => setPreferred(event.target.value)} /><input aria-label="Mandatory skill proficiency" placeholder='Mandatory proficiency JSON' value={proficiency} onChange={(event) => setProficiency(event.target.value)} /><input aria-label="Preferred skill proficiency" placeholder='Preferred proficiency JSON' value={preferredProficiency} onChange={(event) => setPreferredProficiency(event.target.value)} /><Button type="submit" disabled={!job}>Update and rescore</Button></form> : <Empty title="No company jobs" text="Create a job before managing skill requirements." />}</Panel>;
}
