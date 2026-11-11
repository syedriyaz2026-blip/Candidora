import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  Archive,
  ArrowDownToLine,
  ArrowRight,
  ArrowUpRight,
  Check,
  CheckCircle2,
  Eye,
  FileText,
  Globe2,
  KeyRound,
  Link2,
  LockKeyhole,
  Pencil,
  Plus,
  Save,
  ShieldCheck,
  Star,
  Trash2,
  Upload,
  UserRound,
} from "lucide-react";
import { api, date, list, send } from "../api";
import type { Row } from "../api";
import {
  Badge,
  Button,
  Confirm,
  Empty,
  Field,
  LoadState,
  Modal,
  PageHeader,
  Panel,
  Toggle,
  useAction,
  useApp,
  useQuery,
} from "../ui";

export function Profile() {
  const query = useQuery("/profile");
  const [form, setForm] = useState<Record<string, any>>({});
  const { act, busy } = useAction();
  useEffect(() => {
    if (query.data) setForm(query.data);
  }, [query.data]);
  const set = (key: string, value: any) =>
    setForm((old) => ({ ...old, [key]: value }));
  const input = (
    key: string,
    label: string,
    type = "text",
    required = false,
  ) => (
    <Field label={label}>
      <input
        type={type}
        step={key === "experience" ? "0.1" : undefined}
        required={required}
        min={type === "number" ? 0 : undefined}
        value={form[key] ?? ""}
        onChange={(e) =>
          set(
            key,
            type === "number"
              ? e.target.value
                ? Number(e.target.value)
                : null
              : e.target.value,
          )
        }
      />
    </Field>
  );
  const tags = (key: string, label: string) => (
    <Field label={label} hint="Comma separated">
      <input
        key={key + JSON.stringify(form[key])}
        name={key}
        defaultValue={(form[key] || []).join(", ")}
        onBlur={(e) => set(key, list(e.target.value))}
      />
    </Field>
  );
  return (
    <>
      <PageHeader
        eyebrow="THE STORY BEHIND YOUR SEARCH"
        title="Make it personal."
        description="Your profile helps every match and every application feel more like you."
      />
      <LoadState {...query} retry={query.reload}>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const entries = new FormData(e.currentTarget);
            const saved = {
              ...form,
              ...Object.fromEntries(
                Array.from(entries.entries()).map(([key, value]) => [
                  key,
                  list(String(value)),
                ]),
              ),
            };
            act(async () => {
              await send("/profile", saved, "PUT");
              query.reload();
            }, "Profile saved");
          }}
        >
          <div className="editor-grid">
            <div className="editor-main">
              <Panel
                title="A little about you"
                subtitle="The details you want employers to know."
              >
                <div className="form-grid">
                  {input("full_name", "Full name", "text", true)}
                  {input("email", "Contact email", "email", true)}
                  {input("phone", "Phone")}
                  {input("location", "Current location")}
                  {input("current_company", "Current company")}
                  {input("designation", "Current designation")}
                  {input("experience", "Years of experience", "number")}
                  <Field label="Work mode">
                    <select
                      value={form.work_mode || "Any"}
                      onChange={(e) => set("work_mode", e.target.value)}
                    >
                      {["Any", "Remote", "Hybrid", "Onsite"].map((v) => (
                        <option key={v}>{v}</option>
                      ))}
                    </select>
                  </Field>
                  <Field label="Professional summary" full>
                    <textarea
                      rows={5}
                      value={form.summary || ""}
                      onChange={(e) => set("summary", e.target.value)}
                      placeholder="A few lines about the work you do and what you’re looking for next."
                    />
                  </Field>
                </div>
              </Panel>
              <Panel title="Skills & background">
                <div className="form-grid">
                  {tags("skills", "All skills")}
                  {tags("primary_skills", "Primary skills")}
                  {tags("secondary_skills", "Secondary skills")}
                  {tags("certifications", "Certifications")}
                  <Field label="Education" full>
                    <textarea
                      rows={3}
                      value={form.education || ""}
                      onChange={(e) => set("education", e.target.value)}
                    />
                  </Field>
                </div>
              </Panel>
              <Panel title="Your professional footprint">
                <div className="form-grid">
                  {input("portfolio", "Portfolio URL")}
                  {input("github", "GitHub URL")}
                  {input("linkedin", "LinkedIn URL")}
                  {input("naukri", "Naukri URL")}
                </div>
              </Panel>
            </div>
            <div className="editor-side">
              <Panel title="Your next chapter">
                <div className="stack">
                  {tags("preferred_locations", "Preferred locations")}
                  {input("current_salary", "Current annual salary", "number")}
                  {input("expected_salary", "Expected annual salary", "number")}
                  <Field label="Salary currency">
                    <select
                      value={form.currency || "INR"}
                      onChange={(e) => set("currency", e.target.value)}
                    >
                      {["INR", "USD", "EUR", "GBP"].map((v) => (
                        <option key={v}>{v}</option>
                      ))}
                    </select>
                  </Field>
                  {input("notice_days", "Notice period (days)", "number")}
                  {input("work_authorization", "Employment eligibility / work authorization")}
                </div>
              </Panel>
              <div className="privacy-card">
                <ShieldCheck size={22} />
                <h3>Yours to control.</h3>
                <p>
                  Your profile stays in your workspace. Review prepared
                  applications before sharing information with an employer.
                </p>
                <Link to="/settings">
                  Privacy & account settings <ArrowRight size={14} />
                </Link>
              </div>
              <Button busy={busy} type="submit" className="full-width">
                <Save size={16} /> Save profile
              </Button>
            </div>
          </div>
        </form>
      </LoadState>
    </>
  );
}

function ResumeReview({
  resume,
  onClose,
  onSaved,
}: {
  resume: Row;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [name, setName] = useState(resume.name);
  const [skills, setSkills] = useState(resume.parsed.skills.join(", "));
  const [years, setYears] = useState(resume.parsed.years_experience ?? "");
  const { act, busy } = useAction();
  return (
    <Modal title="Review your resume" onClose={onClose} wide>
      <div className="info-strip compact">
        <Eye size={18} />
        <span>
          These fields were extracted automatically. Review them before using
          this resume for matching.
        </span>
      </div>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          act(async () => {
            await send(
              "/resumes/" + resume.id,
              {
                name,
                parsed: {
                  skills: list(skills),
                  years_experience: years === "" ? null : Number(years),
                  review_required: false,
                },
              },
              "PATCH",
            );
            onSaved();
            onClose();
          }, "Resume reviewed and saved");
        }}
      >
        <div className="form-grid">
          <Field label="Resume name">
            <input
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          </Field>
          <Field label="Years of experience">
            <input
              type="number"
              min={0}
              max={70}
              step="0.1"
              value={years}
              onChange={(e) => setYears(e.target.value)}
            />
          </Field>
          <Field label="Skills" full>
            <textarea
              rows={3}
              value={skills}
              onChange={(e) => setSkills(e.target.value)}
            />
          </Field>
        </div>
        <dl className="data-list">
          <dt>Candidate</dt>
          <dd>{resume.parsed.name}</dd>
          <dt>Email</dt>
          <dd>{resume.parsed.email || "Not detected"}</dd>
          <dt>Phone</dt>
          <dd>{resume.parsed.phone || "Not detected"}</dd>
        </dl>
        <details className="text-preview">
          <summary>View extracted text</summary>
          <pre>{resume.parsed.text}</pre>
        </details>
        <div className="form-actions">
          <Button variant="secondary" type="button" onClick={onClose}>
            Close
          </Button>
          <Button busy={busy} type="submit">
            <Check size={16} /> Confirm corrections
          </Button>
        </div>
      </form>
    </Modal>
  );
}

export function Resumes() {
  const query = useQuery<Row[]>("/resumes");
  const [review, setReview] = useState<Row | null>(null);
  const [remove, setRemove] = useState<Row | null>(null);
  const ref = useRef<HTMLInputElement>(null);
  const { act, busy } = useAction();
  const upload = (file?: File) => {
    if (!file) return;
    act(async () => {
      const body = new FormData();
      body.append("file", file);
      const row = await api<Row>("/resumes", { method: "POST", body });
      query.reload();
      setReview(row);
    }, "Resume uploaded and parsed");
  };
  return (
    <>
      <PageHeader
        eyebrow="PUT YOUR EXPERIENCE TO WORK"
        title="The right resume for every role."
        description="Keep your versions together, review extracted skills, and choose your best fit."
      >
        <Button busy={busy} onClick={() => ref.current?.click()}>
          <Upload size={16} /> Upload resume
        </Button>
      </PageHeader>
      <input
        hidden
        ref={ref}
        aria-label="Upload resume file"
        type="file"
        accept=".pdf,.docx,.txt"
        onChange={(e) => {
          upload(e.target.files?.[0]);
          e.target.value = "";
        }}
      />
      <div
        className="upload-zone"
        role="button"
        tabIndex={0}
        aria-label="Upload resume"
        onClick={() => !busy && ref.current?.click()}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            ref.current?.click();
          }
        }}
        onDragOver={(e) => e.preventDefault()}
        onDrop={(e) => {
          e.preventDefault();
          upload(e.dataTransfer.files[0]);
        }}
      >
        <div className="upload-circle">
          <Upload size={25} />
        </div>
        <h3>
          {busy
            ? "Reading your experience…"
            : "Drop your resume here, or choose a file"}
        </h3>
        <p>PDF, DOCX, or TXT · up to 8 MB · encrypted storage</p>
      </div>
      <LoadState {...query} retry={query.reload}>
        <div className="resume-grid">
          {query.data?.map((resume) => (
            <Panel
              key={resume.id}
              className={"resume-card " + (resume.archived ? "archived" : "")}
            >
              <div className="split">
                <div className="large-icon c0">
                  <FileText size={25} />
                </div>
                <Badge tone={resume.is_default ? "green" : "neutral"}>
                  {resume.archived
                    ? "Archived"
                    : resume.is_default
                      ? "Default resume"
                      : "Active"}
                </Badge>
              </div>
              <h2>{resume.name}</h2>
              <p className="muted">
                {resume.filename} · {date(resume.created_at)}
              </p>
              <div className="chips">
                {resume.parsed.skills.slice(0, 6).map((s: string) => (
                  <span className="chip" key={s}>
                    {s}
                  </span>
                ))}
              </div>
              <p className="resume-review-state">
                {resume.parsed.review_required
                  ? "Extracted information needs your review"
                  : "Reviewed and ready to use"}
              </p>
              <div className="role-card-actions">
                <Button variant="secondary" onClick={() => setReview(resume)}>
                  <Pencil size={14} /> Review
                </Button>
                <button
                  className="icon-button"
                  aria-label={"Download " + resume.name}
                  onClick={() =>
                    act(async () => {
                      const link = await send<{ url: string }>("/resumes/" + resume.id + "/download-link", {}, "POST");
                      window.open(link.url, "_blank", "noopener,noreferrer");
                    })
                  }
                >
                  <ArrowDownToLine size={16} />
                </button>
                <button
                  className="icon-button"
                  aria-label={"Set default " + resume.name}
                  disabled={resume.archived || resume.is_default}
                  onClick={() =>
                    act(async () => {
                      await send(
                        "/resumes/" + resume.id,
                        { is_default: true },
                        "PATCH",
                      );
                      query.reload();
                    })
                  }
                >
                  <Star size={16} />
                </button>
                <button
                  className="icon-button"
                  aria-label={
                    resume.archived ? "Restore resume" : "Archive resume"
                  }
                  onClick={() =>
                    act(async () => {
                      await send(
                        "/resumes/" + resume.id,
                        { archived: !resume.archived },
                        "PATCH",
                      );
                      query.reload();
                    })
                  }
                >
                  <Archive size={16} />
                </button>
                <button
                  className="icon-button danger-text"
                  aria-label={"Delete " + resume.name}
                  onClick={() => setRemove(resume)}
                >
                  <Trash2 size={16} />
                </button>
              </div>
            </Panel>
          ))}
        </div>
        {!query.data?.length && (
          <Empty
            title="Your experience deserves a good home."
            text="Upload your first resume, then connect it to a job role."
          />
        )}
      </LoadState>
      {review && (
        <ResumeReview
          resume={review}
          onSaved={query.reload}
          onClose={() => setReview(null)}
        />
      )}
      {remove && (
        <Confirm
          title="Delete this resume?"
          text="The encrypted file and parsed data will be deleted. Roles using it will need another resume."
          onClose={() => setRemove(null)}
          busy={busy}
          onConfirm={() =>
            act(async () => {
              await send("/resumes/" + remove.id, undefined, "DELETE");
              setRemove(null);
              query.reload();
            }, "Resume permanently deleted")
          }
        />
      )}
    </>
  );
}

const platforms = [
  "greenhouse",
  "lever",
  "manual",
  "linkedin",
  "naukri",
  "indeed",
  "foundit",
  "wellfound",
  "glassdoor",
  "shine",
  "internshala",
  "cutshort",
  "hirist",
  "instahyre",
  "workday",
  "company",
];

function SourceEditor({
  source,
  onClose,
  onSaved,
}: {
  source: Row | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [form, setForm] = useState({
    name: source?.name || "",
    adapter: source?.adapter || "greenhouse",
    enabled: source?.enabled ?? true,
    config: {
      board: "",
      company: "",
      search_enabled: true,
      application_enabled: false,
      email_enabled: false,
      daily_limit: 20,
      requests_per_hour: 5,
      authorization_confirmed: false,
      ...source?.config,
    },
  });
  const { act, busy } = useAction();
  const configurable = ["greenhouse", "lever"].includes(form.adapter);
  const set = (key: string, value: any) =>
    setForm({ ...form, config: { ...form.config, [key]: value } });
  return (
    <Modal
      title={source ? "Configure job source" : "Connect a new job source"}
      onClose={onClose}
    >
      <form
        className="stack"
        onSubmit={(e) => {
          e.preventDefault();
          act(async () => {
            await send(
              source ? "/sources/" + source.id : "/sources",
              form,
              source ? "PUT" : "POST",
            );
            onSaved();
            onClose();
          }, "Source configuration saved");
        }}
      >
        <Field label="Display name">
          <input
            required
            minLength={2}
            value={form.name}
            onChange={(e) => setForm({ ...form, name: e.target.value })}
            placeholder="e.g. Acme careers"
          />
        </Field>
        <Field label="Platform">
          <select
            value={form.adapter}
            onChange={(e) => setForm({ ...form, adapter: e.target.value })}
          >
            {platforms.map((v) => (
              <option key={v} value={v}>
                {v.charAt(0).toUpperCase() + v.slice(1)}
              </option>
            ))}
          </select>
        </Field>
        {configurable ? (
          <>
            <Field
              label="Public board identifier"
              hint={
                form.adapter === "greenhouse"
                  ? "The board token from the company’s Greenhouse careers URL."
                  : "The company slug in jobs.lever.co/company."
              }
            >
              <input
                required
                pattern="[a-zA-Z0-9_-]+"
                value={form.config.board}
                onChange={(e) => set("board", e.target.value)}
                placeholder="company-board"
              />
            </Field>
            <Field label="Company name">
              <input
                value={form.config.company}
                onChange={(e) => set("company", e.target.value)}
              />
            </Field>
          </>
        ) : (
          <div className="warning-note">
            This source uses manual search and import. Automated sign-in and
            application submission are not supported.
          </div>
        )}
        <div className="form-grid">
          <Field label="Search requests / hour">
            <input
              type="number"
              min={1}
              max={30}
              value={form.config.requests_per_hour}
              onChange={(e) => set("requests_per_hour", Number(e.target.value))}
            />
          </Field>
          <Field label="Search requests / day">
            <input
              type="number"
              min={1}
              max={100}
              value={form.config.daily_limit}
              onChange={(e) => set("daily_limit", Number(e.target.value))}
            />
          </Field>
        </div>
        <div className="setting-row">
          <span>Source enabled</span>
          <Toggle
            checked={form.enabled}
            onChange={(enabled) => setForm({ ...form, enabled })}
            label="Source enabled"
          />
        </div>
        <div className="setting-row">
          <span>Include in discovery</span>
          <Toggle
            checked={form.config.search_enabled}
            onChange={(value) => set("search_enabled", value)}
            label="Search enabled"
          />
        </div>
        <div className="form-actions">
          <Button variant="secondary" type="button" onClick={onClose}>
            Cancel
          </Button>
          <Button busy={busy} type="submit">
            Save source <Check size={16} />
          </Button>
        </div>
      </form>
    </Modal>
  );
}

export function Sources() {
  const query = useQuery<Row[]>("/sources");
  const [edit, setEdit] = useState<Row | null | undefined>();
  const [remove, setRemove] = useState<Row | null>(null);
  const { act, busy } = useAction();
  return (
    <>
      <PageHeader
        eyebrow="WIDEN YOUR HORIZONS"
        title="Great opportunities come from everywhere."
        description="Bring public job boards and your own discoveries into one search."
      >
        <Button onClick={() => setEdit(null)}>
          <Plus size={17} /> Add source
        </Button>
      </PageHeader>
      <div className="source-banner">
        <Globe2 size={28} />
        <div>
          <h3>Your sources. Clear capabilities.</h3>
          <p>
            Greenhouse and Lever support public job discovery. Other portals use
            manual import. Applications are prepared for you to submit on the
            employer’s site.
          </p>
        </div>
        <Link to="/jobs" className="text-link">
          Import a job <ArrowUpRight size={15} />
        </Link>
      </div>
      <LoadState {...query} retry={query.reload}>
        <div className="source-grid">
          {query.data?.map((source, index) => (
            <Panel key={source.id} className="source-card">
              <div className="split">
                <span className={`source-logo c${index % 4}`}>
                  {source.adapter === "linkedin"
                    ? "in"
                    : source.name.substring(0, 1).toUpperCase()}
                </span>
                <Badge>{source.status}</Badge>
              </div>
              <h2>{source.name}</h2>
              <p className="muted">
                {["greenhouse", "lever"].includes(source.adapter)
                  ? source.config.company || "Public company career board"
                  : "Manual search & import"}
              </p>
              <div className="capability-list">
                <div>
                  <span>Discovery</span>
                  <strong>
                    {["greenhouse", "lever"].includes(source.adapter)
                      ? "Public API"
                      : "Manual import"}
                  </strong>
                </div>
                <div>
                  <span>Applications</span>
                  <strong>Manual submission</strong>
                </div>
                <div>
                  <span>Last successful check</span>
                  <strong>{date(source.last_success, true)}</strong>
                </div>
                <div>
                  <span>Daily search limit</span>
                  <strong>{source.config.daily_limit} requests</strong>
                </div>
              </div>
              {source.last_error && (
                <p className="form-error">{source.last_error}</p>
              )}
              <div className="role-card-actions">
                <Button variant="secondary" onClick={() => setEdit(source)}>
                  <Pencil size={14} /> Configure
                </Button>
                <Button
                  variant="ghost"
                  busy={busy}
                  onClick={() =>
                    act(async () => {
                      const result = await send(
                        "/sources/" + source.id + "/test",
                      );
                      query.reload();
                      if (result.status === "ERROR")
                        throw new Error(result.last_error);
                    }, "Source capability check complete")
                  }
                >
                  <Link2 size={15} /> Test
                </Button>
                <button
                  className="icon-button danger-text"
                  aria-label={"Delete " + source.name}
                  onClick={() => setRemove(source)}
                >
                  <Trash2 size={15} />
                </button>
              </div>
            </Panel>
          ))}
        </div>
      </LoadState>
      {edit !== undefined && (
        <SourceEditor
          source={edit}
          onClose={() => setEdit(undefined)}
          onSaved={query.reload}
        />
      )}
      {remove && (
        <Confirm
          title="Remove source?"
          text="Existing jobs stay in your workspace. This source’s mappings and role selections will be removed."
          onClose={() => setRemove(null)}
          busy={busy}
          onConfirm={() =>
            act(async () => {
              await send("/sources/" + remove.id, undefined, "DELETE");
              setRemove(null);
              query.reload();
            }, "Source removed")
          }
        />
      )}
    </>
  );
}

function OAuthProviders({
  connections,
  reload,
}: {
  connections: Row[];
  reload: () => void;
}) {
  const providers = useQuery<{ provider: string; configured: boolean }[]>(
    "/connections/oauth/providers",
  );
  const { act, busy } = useAction();
  return (
    <>
      {["gmail", "outlook", "google_calendar", "outlook_calendar"].map((provider) => {
        const connection = connections.find(
          (item) => item.provider === provider,
        );
        const configured = providers.data?.find(
          (item) => item.provider === provider,
        )?.configured;
        const label = provider === "gmail" ? "Gmail" : provider === "outlook" ? "Outlook" : provider === "google_calendar" ? "Google Calendar" : "Outlook Calendar";
        return (
          <div className="oauth-provider" key={provider}>
            <div className="provider-row">
              <div className={"provider-logo " + provider}>{label[0]}</div>
              <div>
                <strong>{label}</strong>
                <p>
                  {configured
                    ? provider.includes("calendar") ? "Authorize Candidora to add scheduled interviews to your calendar." : "Secure provider authorization. Passwords stay with your email provider."
                    : "Set the provider OAuth client ID and secret to enable connection."}
                </p>
              </div>
              <Badge>
                {connection?.status ||
                  (configured ? "READY" : "NOT_CONFIGURED")}
              </Badge>
            </div>
            <div className="connection-actions">
              <Button
                variant="secondary"
                disabled={!configured}
                busy={busy}
                onClick={() =>
                  act(async () => {
                    const result = await send(
                      `/connections/oauth/${provider}/start`,
                    );
                    window.location.assign(result.url);
                  }, "")
                }
              >
                <Link2 size={15} />
                {connection ? "Reconnect " : "Connect "}
                {label}
              </Button>
              {connection && (
                <>
                  <Button
                    variant="ghost"
                    busy={busy}
                    onClick={() =>
                      act(async () => {
                        const result = await send(
                          `/connections/${connection.id}/test`,
                        );
                        reload();
                        if (result.status !== "CONNECTED")
                          throw new Error(result.message);
                      }, "Connection verified")
                    }
                  >
                    Test
                  </Button>
                  <Button
                    variant="ghost"
                    busy={busy}
                    onClick={() =>
                      act(async () => {
                        await send(
                          `/connections/${connection.id}`,
                          undefined,
                          "DELETE",
                        );
                        reload();
                      }, "Provider disconnected from this workspace")
                    }
                  >
                    Disconnect
                  </Button>
                </>
              )}
            </div>
          </div>
        );
      })}
    </>
  );
}

export function Connections() {
  const query = useQuery<Row[]>("/connections");
  const [form, setForm] = useState({ username: "", password: "" });
  const { act, busy } = useAction();
  const { toast } = useApp();
  const smtp = query.data?.find((r) => r.provider === "smtp");
  useEffect(() => {
    const result = new URLSearchParams(window.location.search).get("oauth");
    if (result) {
      toast(
        result === "connected"
          ? "Email provider connected"
          : "Provider authorization did not complete. Check the app configuration and try again.",
        result !== "connected",
      );
      window.history.replaceState({}, "", "/connections");
    }
  }, []);
  return (
    <>
      <PageHeader
        eyebrow="CONNECTED, ON YOUR TERMS"
        title="A secure home for your connections."
        description="Authorize your email connection and keep control of every outgoing message."
      />
      <div className="detail-grid">
        <Panel
          title="Email via SMTP"
          subtitle="Use your provider’s supported SMTP credentials or app password."
          action={<Badge>{smtp?.status || "NOT CONNECTED"}</Badge>}
        >
          <form
            className="stack"
            onSubmit={(e) => {
              e.preventDefault();
              act(async () => {
                await send("/connections", { provider: "smtp", ...form });
                setForm({ username: "", password: "" });
                query.reload();
              }, "Credentials encrypted and saved");
            }}
          >
            <Field label="SMTP username">
              <input
                required
                autoComplete="off"
                value={form.username}
                onChange={(e) => setForm({ ...form, username: e.target.value })}
                placeholder="you@company.com"
              />
            </Field>
            <Field
              label="SMTP password / app password"
              hint="Encrypted when saved. Existing secrets are never returned to your browser."
            >
              <input
                type="password"
                required
                autoComplete="new-password"
                value={form.password}
                onChange={(e) => setForm({ ...form, password: e.target.value })}
              />
            </Field>
            <div className="info-strip compact">
              <LockKeyhole size={18} />
              <span>
                SMTP server, port, sender, and TLS are configured by the
                administrator. Connection testing authenticates without sending
                an email.
              </span>
            </div>
            <div className="form-actions">
              <Button busy={busy} type="submit">
                <KeyRound size={16} /> Save connection
              </Button>
            </div>
          </form>
          {smtp && (
            <div className="connection-actions">
              <Button
                variant="secondary"
                busy={busy}
                onClick={() =>
                  act(async () => {
                    const result = await send(
                      "/connections/" + smtp.id + "/test",
                    );
                    query.reload();
                    toast(result.message, result.status === "ERROR");
                  }, "")
                }
              >
                <CheckCircle2 size={16} /> Test connection
              </Button>
              <Button
                variant="ghost"
                busy={busy}
                onClick={() =>
                  act(async () => {
                    await send("/connections/" + smtp.id, undefined, "DELETE");
                    query.reload();
                  }, "Connection disconnected")
                }
              >
                Disconnect
              </Button>
              <small>Last tested {date(smtp.tested_at, true)}</small>
            </div>
          )}
        </Panel>
        <div>
          <Panel title="Provider availability">
            <OAuthProviders
              connections={query.data || []}
              reload={query.reload}
            />
            <div className="provider-row">
              <UserRound size={22} />
              <div>
                <strong>LinkedIn & Naukri</strong>
                <p>
                  Manual job discovery and application links. No portal password
                  required.
                </p>
              </div>
              <Badge>MANUAL</Badge>
            </div>
          </Panel>
          <div className="privacy-card">
            <ShieldCheck size={23} />
            <h3>Permission stays with you.</h3>
            <p>
              Saving a connection doesn’t authorize outreach. Each message
              requires your review and send authorization.
            </p>
          </div>
        </div>
      </div>
      <LoadState {...query} retry={query.reload}>
        <span />
      </LoadState>
    </>
  );
}


// Billing component moved to separate file
