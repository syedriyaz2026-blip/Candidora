import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  ArrowLeft,
  ArrowRight,
  BarChart3,
  BriefcaseBusiness,
  Check,
  Copy,
  FileText,
  MapPin,
  Pencil,
  Play,
  Plus,
  Save,
  Target,
  Trash2,
} from "lucide-react";
import { list, send } from "../api";
import type { Row } from "../api";
import {
  Badge,
  Button,
  Confirm,
  Empty,
  Field,
  LoadState,
  PageHeader,
  Panel,
  Toggle,
  useAction,
  useQuery,
} from "../ui";

export function Roles() {
  const query = useQuery<Row[]>("/roles");
  const resumes = useQuery<Row[]>("/resumes");
  const [remove, setRemove] = useState<Row | null>(null);
  const { act, busy } = useAction();
  const update = (role: Row, enabled: boolean) =>
    act(async () => {
      await send(
        "/roles/" + role.id,
        {
          name: role.name,
          enabled,
          resume_id: role.resume_id,
          config: role.config,
        },
        "PUT",
      );
      query.reload();
    });
  return (
    <>
      <PageHeader
        eyebrow="MAKE YOUR SEARCH PERSONAL"
        title="A role for every ambition."
        description="Give each career direction its own resume, preferences, and routine."
      >
        <Link className="button primary" to="/roles/new">
          <Plus size={17} /> Add role
        </Link>
      </PageHeader>
      <div className="info-strip">
        <Target size={19} />
        <span>
          Each role searches independently. Choose the skills, locations, and
          opportunities that matter to you.
        </span>
      </div>
      <LoadState {...query} retry={query.reload}>
        <div className="role-grid">
          {query.data?.map((role, index) => (
            <Panel key={role.id} className="role-card">
              <div className="role-card-top">
                <div className={`large-icon c${index % 4}`}>
                  <Target size={24} />
                </div>
                <Toggle
                  label={"Enable " + role.name}
                  checked={role.enabled}
                  disabled={busy}
                  onChange={(enabled) => update(role, enabled)}
                />
              </div>
              <Link to={"/roles/" + role.id}>
                <h2>{role.name}</h2>
              </Link>
              <div className="role-meta">
                <Badge tone={role.enabled ? "green" : "neutral"}>
                  {role.enabled ? "Active" : "Paused"}
                </Badge>
                <span>
                  {role.config.application_mode === "automatic"
                    ? "Automatic where supported"
                    : role.config.application_mode === "semi"
                      ? "Assisted review"
                      : "Manual approval"}
                </span>
              </div>
              <RoleSkillsGap roleId={role.id} />
              <div className="chips">
                {(role.config.required_skills || [])
                  .slice(0, 5)
                  .map((skill: string) => (
                    <span className="chip" key={skill}>
                      {skill}
                    </span>
                  ))}
              </div>
              <div className="role-facts">
                <span>
                  <MapPin size={15} />
                  {role.config.locations?.join(", ") || "Any location"} ·{" "}
                  {role.config.work_mode}
                </span>
                <span>
                  <FileText size={15} />
                  {resumes.data?.find((r) => r.id === role.resume_id)?.name ||
                    "No resume selected"}
                </span>
                <span>
                  <Check size={15} />
                  Minimum match {role.config.minimum_match}% ·{" "}
                  {role.config.daily_application_limit} applications/day
                </span>
              </div>
              <div className="role-card-actions">
                <Button
                  variant="secondary"
                  busy={busy}
                  disabled={!role.enabled}
                  onClick={() =>
                    act(async () => {
                      await send(`/roles/${role.id}/run`);
                    }, "Run queued. View progress in Automation.")
                  }
                >
                  <Play size={14} /> Run now
                </Button>
                <Link
                  to={"/roles/" + role.id}
                  className="icon-button"
                  aria-label={"Edit " + role.name}
                >
                  <Pencil size={16} />
                </Link>
                <button
                  className="icon-button"
                  aria-label={"Duplicate " + role.name}
                  onClick={() =>
                    act(async () => {
                      await send(`/roles/${role.id}/duplicate`);
                      query.reload();
                    }, "Role duplicated and paused")
                  }
                >
                  <Copy size={16} />
                </button>
                <button
                  className="icon-button danger-text"
                  aria-label={"Delete " + role.name}
                  onClick={() => setRemove(role)}
                >
                  <Trash2 size={16} />
                </button>
              </div>
              <div className="role-links">
                <Link to={"/jobs?role_id=" + role.id}>
                  <BriefcaseBusiness size={13} />
                  Jobs
                </Link>
                <Link to={"/applications?role_id=" + role.id}>
                  Applications
                </Link>
                <Link to={"/roles/" + role.id + "?analytics=1"}>
                  <BarChart3 size={13} />
                  Analytics
                </Link>
              </div>
            </Panel>
          ))}
          <Link to="/roles/new" className="add-role-card">
            <div>
              <Plus size={26} />
            </div>
            <h3>Explore another direction</h3>
            <p>Add a role and open up new possibilities.</p>
            <span>
              Create a job role <ArrowRight size={16} />
            </span>
          </Link>
        </div>
        {!query.data?.length && (
          <Empty
            title="What does your next role look like?"
            text="Start with a title, a few skills, and the places you’d like to work."
          />
        )}
      </LoadState>
      {remove && (
        <Confirm
          title="Delete this role?"
          text={`“${remove.name}” and its matching, application, and schedule history will be removed.`}
          busy={busy}
          onClose={() => setRemove(null)}
          onConfirm={() =>
            act(async () => {
              await send("/roles/" + remove.id, undefined, "DELETE");
              setRemove(null);
              query.reload();
            }, "Role deleted")
          }
        />
      )}
    </>
  );
}

function RoleSkillsGap({ roleId }: { roleId: string }) {
  const gap = useQuery<{ coverage: number; missing: string[] }>(`/roles/${roleId}/skills-gap`);
  if (!gap.data) return null;
  return <p className="field-note">Skill coverage: <strong>{gap.data.coverage}%</strong>{gap.data.missing.length ? ` · Missing: ${gap.data.missing.slice(0, 3).join(", ")}` : " · No configured gaps"}</p>;
}

const defaults = {
  keywords: [] as string[],
  alternative_titles: [] as string[],
  required_skills: [] as string[],
  preferred_skills: [] as string[],
  excluded_keywords: [] as string[],
  locations: [] as string[],
  work_mode: "Any",
  experience_min: 0,
  experience_max: 15,
  salary_min: null as number | null,
  salary_max: null as number | null,
  currency: "INR",
  employment_type: "Full Time",
  notice_days: 30,
  application_mode: "manual",
  daily_application_limit: 10,
  daily_search_limit: 100,
  minimum_match: 70,
  max_age_days: 30,
  source_ids: [] as string[],
  email_template_id: null as string | null,
  email_enabled: false,
  email_provider: "smtp",
  daily_email_draft_limit: 10,
};

export function RoleEditor() {
  const { id } = useParams();
  const navigate = useNavigate();
  // The static `/roles/new` route has no dynamic param; the editor must treat
  // both that route and an explicit `:id === "new"` as creation mode.
  const isNew = !id || id === "new";
  const query = useQuery<Row[]>("/roles");
  const resumes = useQuery<Row[]>("/resumes");
  const sources = useQuery<Row[]>("/sources");
  const templates = useQuery<Row[]>("/email-templates");
  const jobs = useQuery(isNew ? "/dashboard" : "/jobs?role_id=" + id);
  const [name, setName] = useState("");
  const [enabled, setEnabled] = useState(true);
  const [resume, setResume] = useState("");
  const [config, setConfig] = useState({ ...defaults });
  const { act, busy } = useAction();
  useEffect(() => {
    const role = query.data?.find((r) => r.id === id);
    if (role) {
      setName(role.name);
      setEnabled(role.enabled);
      setResume(role.resume_id || "");
      setConfig({ ...defaults, ...role.config });
    }
  }, [query.data, id]);
  const set = (key: keyof typeof defaults, value: any) =>
    setConfig((current) => ({ ...current, [key]: value }));
  const multi = (
    key: keyof typeof defaults,
    label: string,
    placeholder: string,
  ) => (
    <Field label={label} hint="Separate entries with commas.">
      <input
        name={key}
        defaultValue={(config[key] as string[]).join(", ")}
        key={id + ":" + key + ":" + JSON.stringify(config[key])}
        placeholder={placeholder}
        onBlur={(e) => set(key, list(e.target.value))}
      />
    </Field>
  );
  return (
    <>
      <Link className="back-link" to="/roles">
        <ArrowLeft size={15} /> Back to roles
      </Link>
      <PageHeader
        title={isNew ? "Create your next direction." : name || "Edit job role"}
        description="One role. Its own search, resume, and application preferences."
      />
      <LoadState
        loading={query.loading}
        error={query.error}
        retry={query.reload}
      >
        {!isNew && query.data && !query.data.find((r) => r.id === id) ? (
          <Empty
            title="Role not found"
            text="This role may have been removed."
          />
        ) : (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const entries = new FormData(e.currentTarget);
              const savedConfig = {
                ...config,
                ...Object.fromEntries(
                  Array.from(entries.entries()).map(([key, value]) => [
                    key,
                    list(String(value)),
                  ]),
                ),
              };
              act(
                async () => {
                  await send(
                    isNew ? "/roles" : "/roles/" + id,
                    {
                      name,
                      enabled,
                      resume_id: resume || null,
                      config: savedConfig,
                    },
                    isNew ? "POST" : "PUT",
                  );
                  navigate("/roles");
                },
                isNew ? "Your role is ready" : "Role updated",
              );
            }}
          >
            <div className="editor-grid">
              <div className="editor-main">
                <Panel
                  title="The essentials"
                  subtitle="Tell us what a good opportunity looks like."
                >
                  <div className="form-grid">
                    <Field label="Role name" full>
                      <input
                        required
                        minLength={2}
                        maxLength={160}
                        value={name}
                        onChange={(e) => setName(e.target.value)}
                        placeholder="e.g. Python Backend Developer"
                      />
                    </Field>
                    {multi(
                      "keywords",
                      "Search keywords",
                      "Python, FastAPI, REST API",
                    )}
                    {multi(
                      "alternative_titles",
                      "Alternative titles",
                      "Backend Engineer, API Developer",
                    )}
                    {multi(
                      "required_skills",
                      "Required skills",
                      "Python, SQL, AWS",
                    )}
                    {multi(
                      "preferred_skills",
                      "Preferred skills",
                      "Docker, Kubernetes",
                    )}
                    {multi(
                      "locations",
                      "Preferred locations",
                      "Bangalore, Hyderabad, Remote",
                    )}
                    <Field label="Work mode">
                      <select
                        value={config.work_mode}
                        onChange={(e) => set("work_mode", e.target.value)}
                      >
                        {["Any", "Remote", "Hybrid", "Onsite"].map((v) => (
                          <option key={v}>{v}</option>
                        ))}
                      </select>
                    </Field>
                    <Field label="Minimum experience (years)">
                      <input
                        type="number"
                        min={0}
                        max={70}
                        step="0.1"
                        value={config.experience_min}
                        onChange={(e) =>
                          set("experience_min", Number(e.target.value))
                        }
                      />
                    </Field>
                    <Field label="Maximum experience (years)">
                      <input
                        type="number"
                        min={config.experience_min}
                        max={70}
                        step="0.1"
                        value={config.experience_max}
                        onChange={(e) =>
                          set("experience_max", Number(e.target.value))
                        }
                      />
                    </Field>
                    <Field label="Minimum annual salary">
                      <input
                        type="number"
                        min={0}
                        value={config.salary_min ?? ""}
                        onChange={(e) =>
                          set(
                            "salary_min",
                            e.target.value ? Number(e.target.value) : null,
                          )
                        }
                      />
                    </Field>
                    <Field label="Maximum annual salary">
                      <input
                        type="number"
                        min={config.salary_min || 0}
                        value={config.salary_max ?? ""}
                        onChange={(e) =>
                          set(
                            "salary_max",
                            e.target.value ? Number(e.target.value) : null,
                          )
                        }
                      />
                    </Field>
                    <Field label="Currency">
                      <select
                        value={config.currency}
                        onChange={(e) => set("currency", e.target.value)}
                      >
                        {["INR", "USD", "EUR", "GBP"].map((v) => (
                          <option key={v}>{v}</option>
                        ))}
                      </select>
                    </Field>
                    <Field label="Employment type">
                      <select
                        value={config.employment_type}
                        onChange={(e) => set("employment_type", e.target.value)}
                      >
                        {["Any", "Full Time", "Contract", "Part Time"].map(
                          (v) => (
                            <option key={v}>{v}</option>
                          ),
                        )}
                      </select>
                    </Field>
                    <Field label="Notice period (days)">
                      <input
                        type="number"
                        min={0}
                        max={365}
                        value={config.notice_days}
                        onChange={(e) =>
                          set("notice_days", Number(e.target.value))
                        }
                      />
                    </Field>
                    <Field label="Posted within (days)">
                      <input
                        type="number"
                        min={1}
                        max={365}
                        value={config.max_age_days}
                        onChange={(e) =>
                          set("max_age_days", Number(e.target.value))
                        }
                      />
                    </Field>
                    {multi(
                      "excluded_keywords",
                      "Excluded keywords",
                      "Intern, Unpaid, Night shift",
                    )}
                  </div>
                </Panel>
                <Panel
                  title="Where to look"
                  subtitle="Select the sources for this role. Add public boards in Job sources."
                >
                  <div className="source-checks">
                    {sources.data?.map((source) => (
                      <label className="check-option" key={source.id}>
                        <input
                          type="checkbox"
                          checked={config.source_ids.includes(source.id)}
                          onChange={(e) =>
                            set(
                              "source_ids",
                              e.target.checked
                                ? [...config.source_ids, source.id]
                                : config.source_ids.filter(
                                    (v) => v !== source.id,
                                  ),
                            )
                          }
                        />
                        <span>
                          <strong>{source.name}</strong>
                          <small>
                            {source.enabled ? "Enabled" : "Currently disabled"}{" "}
                            ·{" "}
                            {source.adapter === "greenhouse" ||
                            source.adapter === "lever"
                              ? "Public board search"
                              : "Manual import"}
                          </small>
                        </span>
                        <Badge>{source.status}</Badge>
                      </label>
                    ))}
                  </div>
                  <Link to="/sources" className="text-link">
                    Manage job sources <ArrowRight size={14} />
                  </Link>
                </Panel>
              </div>
              <div className="editor-side">
                <Panel title="Resume & applications">
                  <div className="stack">
                    <Field label="Resume">
                      <select
                        value={resume}
                        onChange={(e) => setResume(e.target.value)}
                      >
                        <option value="">Select a resume</option>
                        {resumes.data
                          ?.filter((r) => !r.archived)
                          .map((r) => (
                            <option key={r.id} value={r.id}>
                              {r.name}
                            </option>
                          ))}
                      </select>
                    </Field>
                    <Field label="Application mode">
                      <select
                        value={config.application_mode}
                        onChange={(e) =>
                          set("application_mode", e.target.value)
                        }
                      >
                        <option value="manual">Manual approval</option>
                        <option value="semi">Semi automatic</option>
                        <option value="automatic">
                          Automatic where permitted
                        </option>
                      </select>
                    </Field>
                    <p className="field-note">
                      Current sources support preparation and manual submission.
                      You’ll be asked to review and submit on the employer’s
                      site.
                    </p>
                    <Field label="Daily application limit">
                      <input
                        type="number"
                        min={0}
                        max={100}
                        value={config.daily_application_limit}
                        onChange={(e) =>
                          set("daily_application_limit", Number(e.target.value))
                        }
                      />
                    </Field>
                    <Field label="Daily search limit">
                      <input
                        type="number"
                        min={1}
                        max={1000}
                        value={config.daily_search_limit}
                        onChange={(e) =>
                          set("daily_search_limit", Number(e.target.value))
                        }
                      />
                    </Field>
                    <Field
                      label={`Minimum matching estimate: ${config.minimum_match}%`}
                    >
                      <input
                        type="range"
                        min={0}
                        max={100}
                        value={config.minimum_match}
                        onChange={(e) =>
                          set("minimum_match", Number(e.target.value))
                        }
                      />
                    </Field>
                    <Field label="Outreach template">
                      <select
                        value={config.email_template_id || ""}
                        onChange={(e) =>
                          set("email_template_id", e.target.value || null)
                        }
                      >
                        <option value="">No template selected</option>
                        {templates.data?.map((t) => (
                          <option key={t.id} value={t.id}>
                            {t.name}
                          </option>
                        ))}
                      </select>
                    </Field>
                    <div className="setting-row">
                      <div>
                        <strong>Prepare outreach drafts</strong>
                        <p>
                          Draft one email per matching job for a saved contact
                          at that company. Every send still needs your review
                          and authorization.
                        </p>
                      </div>
                      <Toggle
                        checked={config.email_enabled}
                        onChange={(value) => set("email_enabled", value)}
                        label="Prepare outreach drafts"
                      />
                    </div>
                    {config.email_enabled && (
                      <>
                        <Field label="Outreach provider">
                          <select
                            value={config.email_provider}
                            onChange={(e) =>
                              set("email_provider", e.target.value)
                            }
                          >
                            <option value="smtp">SMTP</option>
                            <option value="gmail">Gmail</option>
                            <option value="outlook">Outlook</option>
                          </select>
                        </Field>
                        <Field label="Daily outreach draft limit">
                          <input
                            type="number"
                            min={0}
                            max={50}
                            value={config.daily_email_draft_limit}
                            onChange={(e) =>
                              set(
                                "daily_email_draft_limit",
                                Number(e.target.value),
                              )
                            }
                          />
                        </Field>
                      </>
                    )}
                    <div className="setting-row">
                      <div>
                        <strong>Role enabled</strong>
                        <p>Include this role in scheduled searches.</p>
                      </div>
                      <Toggle
                        checked={enabled}
                        onChange={setEnabled}
                        label="Role enabled"
                      />
                    </div>
                  </div>
                </Panel>
                {!isNew && (
                  <Panel title="Role snapshot">
                    <div className="mini-metric">
                      <strong>{jobs.data?.total || 0}</strong>
                      <span>jobs matched to this role</span>
                    </div>
                    <Link to={"/jobs?role_id=" + id} className="text-link">
                      Explore this role’s jobs <ArrowRight size={14} />
                    </Link>
                    <div className="form-actions">
                      <Button
                        type="button"
                        variant="secondary"
                        busy={busy}
                        onClick={() =>
                          act(async () => {
                            await send(`/matches/${id}/recalculate`);
                            jobs.reload();
                          }, "Existing jobs recalculated with your saved matching preferences")
                        }
                      >
                        Recalculate matches
                      </Button>
                    </div>
                  </Panel>
                )}
                <div className="sticky-save">
                  <Button type="submit" busy={busy} className="full-width">
                    <Save size={16} />
                    {isNew ? "Create role" : "Save role"}
                  </Button>
                  <Link to="/roles" className="cancel-link">
                    Cancel
                  </Link>
                </div>
              </div>
            </div>
          </form>
        )}
      </LoadState>
    </>
  );
}
