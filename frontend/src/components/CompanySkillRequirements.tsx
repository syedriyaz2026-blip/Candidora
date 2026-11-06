import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { send } from "../api";
import { Button, Empty, Field, LoadState, Panel, useAction } from "../ui";
import type { Row } from "../api";

export function CompanySkillRequirements({
  jobs,
  loading,
  error,
  reloadJobs,
}: {
  jobs: Row[];
  loading: boolean;
  error: string;
  reloadJobs: () => void;
}) {
  const [selected, setSelected] = useState("");
  const [mandatory, setMandatory] = useState("");
  const [preferred, setPreferred] = useState("");
  const [proficiency, setProficiency] = useState('{"Python":"advanced"}');
  const [preferredProficiency, setPreferredProficiency] = useState("{}");
  const { act } = useAction();
  const job = jobs.find((row) => row.id === selected);
  useEffect(() => {
    if (!job) return;
    setMandatory((job.mandatory_skills || job.skills || []).join(", "));
    setPreferred((job.preferred_skills || []).join(", "));
    setProficiency(
      JSON.stringify(job.mandatory_skill_proficiency || {}, null, 0),
    );
    setPreferredProficiency(
      JSON.stringify(job.preferred_skill_proficiency || {}, null, 0),
    );
  }, [job]);

  const submitRequirements = (event: FormEvent) => {
    event.preventDefault();
    act(async () => {
      let levels: Record<string, string>;
      let preferredLevels: Record<string, string>;
      try {
        levels = JSON.parse(proficiency);
        preferredLevels = JSON.parse(preferredProficiency);
      } catch {
        throw new Error("Proficiency must be valid JSON");
      }
      await send(
        `/company/jobs/${selected}/requirements`,
        {
          mandatory_skills: mandatory
            .split(",")
            .map((value) => value.trim())
            .filter(Boolean),
          preferred_skills: preferred
            .split(",")
            .map((value) => value.trim())
            .filter(Boolean),
          mandatory_skill_proficiency: levels,
          preferred_skill_proficiency: preferredLevels,
        },
        "PATCH",
      );
      reloadJobs();
    }, "Skill requirements updated");
  };

  return (
    <Panel
      title="Skill requirements & proficiency"
      subtitle="Updating skills re-scores existing applications and returns a published job to review."
    >
      <LoadState loading={loading} error={error} retry={reloadJobs}>
        {jobs.length ? (
          <form
            className="form-grid compact-grid"
            onSubmit={submitRequirements}
          >
            <Field label="Job posting">
              <select
                required
                aria-label="Requirements job"
                value={selected}
                onChange={(event) => setSelected(event.target.value)}
              >
                <option value="">Select job</option>
                {jobs.map((row) => (
                  <option key={row.id} value={row.id}>
                    {row.title} · {row.lifecycle_status}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Mandatory skills" hint="Comma-separated">
              <input
                aria-label="Mandatory skills"
                value={mandatory}
                onChange={(event) => setMandatory(event.target.value)}
              />
            </Field>
            <Field label="Preferred skills" hint="Comma-separated">
              <input
                aria-label="Preferred skills"
                value={preferred}
                onChange={(event) => setPreferred(event.target.value)}
              />
            </Field>
            <Field
              label="Mandatory proficiency"
              hint='JSON, for example {"Python":"advanced"}'
            >
              <input
                aria-label="Mandatory skill proficiency"
                value={proficiency}
                onChange={(event) => setProficiency(event.target.value)}
              />
            </Field>
            <Field
              label="Preferred proficiency"
              hint='JSON, for example {"FastAPI":"intermediate"}'
            >
              <input
                aria-label="Preferred skill proficiency"
                value={preferredProficiency}
                onChange={(event) =>
                  setPreferredProficiency(event.target.value)
                }
              />
            </Field>
            <Button type="submit" disabled={!job}>
              Update and rescore
            </Button>
          </form>
        ) : (
          <Empty
            title="No company jobs"
            text="Create a job before managing skill requirements."
          />
        )}
      </LoadState>
    </Panel>
  );
}
