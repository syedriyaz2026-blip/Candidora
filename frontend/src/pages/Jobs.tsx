import { InterviewAttemptLabel } from "../components/InterviewRetry";
import { useEffect, useRef, useState } from "react";
import {
  Link,
  useNavigate,
  useParams,
  useSearchParams,
} from "react-router-dom";
import {
  ArrowLeft,
  ArrowRight,
  ArrowUpRight,
  BookmarkPlus,
  BriefcaseBusiness,
  CalendarDays,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Clock3,
  ExternalLink,
  Filter,
  MapPin,
  Plus,
  Search,
  Send,
  Sparkles,
  X,
} from "lucide-react";
import { date, dateTimeLocalToIso, list, money, send } from "../api";
import type { Row } from "../api";
import { checkBrowserReadiness, requestInterviewPermissions, stopInterviewStreams } from "../interviews/browserAdapter";
import {
  Badge,
  Button,
  Empty,
  Field,
  LoadState,
  Modal,
  PageHeader,
  Panel,
  Score,
  useAction,
  useQuery,
} from "../ui";
import { AIResumeAnalyzer, AIJobMatchAnalyzer } from "../components/AIResumeAnalyzer";

function CandidateInterviewSchedule({ applicationId, sessionId, onSaved }: { applicationId: string; sessionId: string; onSaved: () => void }) {
  const [scheduledFor, setScheduledFor] = useState("");
  const { act, busy } = useAction();
  return <form className="inline-actions" onSubmit={(event) => {
    event.preventDefault();
    act(async () => { await send(`/applications/${applicationId}/interviews/${sessionId}/schedule`, { scheduled_for: dateTimeLocalToIso(scheduledFor) }); onSaved(); }, "Interview scheduled");
  }}><Field label="Interview date and time (your local time)"><input type="datetime-local" required value={scheduledFor} onChange={(event) => setScheduledFor(event.target.value)} /></Field><Button type="submit" variant="secondary" busy={busy}>Schedule interview</Button></form>;
}

function ImportJob({
  onClose,
  onSaved,
}: {
  onClose: () => void;
  onSaved: () => void;
}) {
  const sources = useQuery<Row[]>("/sources");
  const { act, busy } = useAction();
  const [form, setForm] = useState({
    title: "",
    company: "",
    location: "",
    description: "",
    url: "",
    source_id: "",
    external_id: "",
    skills: "",
    work_mode: "Unknown",
    salary_min: "",
    salary_max: "",
    experience_min: "",
    currency: "INR",
  });
  const field = (
    key: keyof typeof form,
    label: string,
    required = false,
    type = "text",
  ) => (
    <Field label={label}>
      <input
        required={required}
        type={type}
        value={form[key]}
        onChange={(e) => setForm({ ...form, [key]: e.target.value })}
      />
    </Field>
  );
  return (
    <Modal title="Bring an opportunity into focus" onClose={onClose} wide>
      <p className="muted">
        Import a job you’re authorized to use. Duplicate listings are linked to
        the existing job.
      </p>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          act(async () => {
            await send("/jobs/import", {
              ...form,
              skills: list(form.skills),
              salary_min: form.salary_min ? Number(form.salary_min) : null,
              salary_max: form.salary_max ? Number(form.salary_max) : null,
              experience_min: form.experience_min
                ? Number(form.experience_min)
                : null,
            });
            onSaved();
            onClose();
          }, "Job imported and matched");
        }}
      >
        <div className="form-grid">
          {field("title", "Job title", true)}
          {field("company", "Company", true)}
          {field("location", "Location")}
          {field("url", "Application URL", true, "url")}
          <Field label="Job source">
            <select
              required
              value={form.source_id}
              onChange={(e) => setForm({ ...form, source_id: e.target.value })}
            >
              <option value="">Select source</option>
              {sources.data?.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
          </Field>
          {field("external_id", "Source job ID", true)}
          {field("skills", "Required skills (comma separated)")}
          <Field label="Work mode">
            <select
              value={form.work_mode}
              onChange={(e) => setForm({ ...form, work_mode: e.target.value })}
            >
              {["Unknown", "Remote", "Hybrid", "Onsite"].map((v) => (
                <option key={v}>{v}</option>
              ))}
            </select>
          </Field>
          {field("salary_min", "Minimum annual salary", false, "number")}
          {field("salary_max", "Maximum annual salary", false, "number")}
          {field(
            "experience_min",
            "Minimum experience (years)",
            false,
            "number",
          )}
          {field("currency", "Currency")}
          <Field label="Job description" full>
            <textarea
              minLength={20}
              maxLength={100000}
              required
              rows={7}
              value={form.description}
              onChange={(e) =>
                setForm({ ...form, description: e.target.value })
              }
            />
          </Field>
        </div>
        <div className="form-actions">
          <Button variant="secondary" type="button" onClick={onClose}>
            Cancel
          </Button>
          <Button busy={busy} type="submit">
            <Plus size={16} /> Import & match
          </Button>
        </div>
      </form>
    </Modal>
  );
}

function Shortlist({
  job,
  onClose,
  onSaved,
}: {
  job: Row;
  onClose: () => void;
  onSaved: () => void;
}) {
  const roles = useQuery<Row[]>("/roles");
  const [role, setRole] = useState(job.matches?.[0]?.role_id || "");
  const { act, busy } = useAction();
  const navigate = useNavigate();
  return (
    <Modal title="Add to your application center" onClose={onClose}>
      <h3>{job.title}</h3>
      <p className="muted">{job.company}</p>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          act(async () => {
            const result = await send("/applications", {
              job_id: job.id,
              role_id: role,
            });
            onSaved();
            navigate("/applications/" + result.id);
          }, "Added to your shortlist");
        }}
      >
        <Field label="Apply with this role">
          <select
            required
            value={role}
            onChange={(e) => setRole(e.target.value)}
          >
            <option value="">Choose a role</option>
            {roles.data
              ?.filter((r) => r.enabled)
              .map((r) => (
                <option key={r.id} value={r.id}>
                  {r.name}
                </option>
              ))}
          </select>
        </Field>
        <p className="field-note">
          Your selected role determines the resume and answers used to prepare
          this application.
        </p>
        <div className="form-actions">
          <Button variant="secondary" type="button" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" busy={busy}>
            <BookmarkPlus size={16} /> Shortlist
          </Button>
        </div>
      </form>
    </Modal>
  );
}

export function Jobs() {
  const [params, setParams] = useSearchParams();
  const [importing, setImporting] = useState(false);
  const [shortlist, setShortlist] = useState<Row | null>(null);
  const query = useQuery("/jobs?" + params.toString());
  const roles = useQuery<Row[]>("/roles");
  const sources = useQuery<Row[]>("/sources");
  const savedSearches = useQuery<{
    items: { name: string; query: string; alert_enabled?: boolean; frequency?: "daily" | "weekly" }[];
  }>("/saved-searches");
  const { act } = useAction();
  const [searchText, setSearchText] = useState(params.get("q") || "");
  const set = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    if (key !== "page") next.delete("page");
    setParams(next);
  };
  const queryText = params.get("q") || "";
  useEffect(() => setSearchText(queryText), [queryText]);
  useEffect(() => {
    if (searchText === queryText) return;
    const timer = window.setTimeout(() => set("q", searchText), 280);
    return () => window.clearTimeout(timer);
  }, [searchText]);
  const hasFilters = Array.from(params.keys()).some((key) => key !== "page");
  const saveView = () => {
    const name = window.prompt("Name this saved view", "My job search");
    if (!name?.trim()) return;
    const alertEnabled = window.confirm(
      "Would you like Candidora to notify you when this search has matching jobs?",
    );
    const frequency = alertEnabled
      ? window.prompt("Alert frequency: enter daily or weekly", "daily")?.toLowerCase()
      : undefined;
    if (alertEnabled && frequency !== "daily" && frequency !== "weekly") return;
    const current = savedSearches.data?.items || [];
    const next = [
      ...current.filter((view) => view.name.toLowerCase() !== name.trim().toLowerCase()),
      { name: name.trim(), query: params.toString(), ...(alertEnabled ? { alert_enabled: true, frequency } : {}) },
    ].slice(-5);
    act(async () => {
      await send("/saved-searches", next, "PUT");
      await send("/events", { event: "saved_search.created", properties: { has_alert: Boolean(alertEnabled) } }, "POST");
      savedSearches.reload();
    }, "Search saved to your workspace");
  };
  const quickViews = [
    { label: "Saved for later", query: "saved_only=true" },
    { label: "Top matches", query: "min_score=85" },
    { label: "Remote", query: "work_mode=Remote" },
    { label: "Clear view", query: "" },
  ];
  return (
    <>
      <PageHeader
        eyebrow="OPPORTUNITIES, WITH INTENTION"
        title="Find a role that feels right."
        description="Discover, compare, and save opportunities matched to your direction."
      >
        <Button onClick={() => setImporting(true)}>
          <Plus size={17} /> Import job
        </Button>
      </PageHeader>
      <Panel>
        <div className="filter-bar">
          <div className="search-input">
            <Search size={17} />
            <input
              aria-label="Search jobs"
              placeholder="Search job title, company, or location…"
              value={searchText}
              onChange={(e) => setSearchText(e.target.value)}
            />
          </div>
          <select
            aria-label="Filter by role"
            value={params.get("role_id") || ""}
            onChange={(e) => set("role_id", e.target.value)}
          >
            <option value="">All roles</option>
            {roles.data?.map((r) => (
              <option value={r.id} key={r.id}>
                {r.name}
              </option>
            ))}
          </select>
          <select
            aria-label="Filter by source"
            value={params.get("source_id") || ""}
            onChange={(e) => set("source_id", e.target.value)}
          >
            <option value="">All sources</option>
            {sources.data?.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </select>
          <select
            aria-label="Minimum match"
            value={params.get("min_score") || ""}
            onChange={(e) => set("min_score", e.target.value)}
          >
            <option value="">Any match</option>
            <option value="70">70%+ match</option>
            <option value="85">85%+ match</option>
          </select>
          <select
            aria-label="Work mode"
            value={params.get("work_mode") || ""}
            onChange={(e) => set("work_mode", e.target.value)}
          >
            <option value="">Any work mode</option>
            {["Remote", "Hybrid", "Onsite"].map((v) => (
              <option key={v}>{v}</option>
            ))}
          </select>
        </div>
        <div className="quick-filters" aria-label="Saved and quick job views">
          <span className="quick-label">Quick views</span>
          {quickViews.map((view) => (
            <button
              className={`filter-chip ${params.toString() === view.query ? "active" : ""}`}
              key={view.label}
              onClick={() => setParams(new URLSearchParams(view.query))}
            >
              {view.label}
            </button>
          ))}
          {savedSearches.data?.items.map((view) => (
            <button
              className="filter-chip saved"
              key={`${view.name}-${view.query}`}
              onClick={() => setParams(new URLSearchParams(view.query))}
            >
              <BookmarkPlus size={12} /> {view.name}
            </button>
          ))}
          <span className="quick-spacer" />
          <button className="filter-action" onClick={saveView} disabled={!hasFilters}>
            <BookmarkPlus size={13} /> Save view
          </button>
          {hasFilters && (
            <button className="filter-action" onClick={() => { setSearchText(""); setParams(new URLSearchParams()); }}>
              <X size={13} /> Clear
            </button>
          )}
        </div>
        <div className="table-summary">
          <span>
            <Filter size={14} />
            {query.data?.total || 0} opportunities
          </span>
          <small>Matching scores are system-generated estimates.</small>
        </div>
        <LoadState {...query} retry={query.reload}>
          {query.data?.items.length ? (
            <>
              <div className="table-wrap">
                <table className="jobs-table">
                  <thead>
                    <tr>
                      <th>Match</th>
                      <th>Opportunity</th>
                      <th>Location</th>
                      <th>Salary / year</th>
                      <th>Source</th>
                      <th>Status</th>
                      <th>Discovered</th>
                      <th />
                    </tr>
                  </thead>
                  <tbody>
                    {query.data.items.map((job: Row, index: number) => (
                      <tr key={job.id}>
                        <td>
                          <Score value={job.score} />
                        </td>
                        <td>
                          <div className="table-job">
                            <span className={`company-avatar c${index % 4}`}>
                              {job.company.charAt(0)}
                            </span>
                            <div>
                              <Link to={"/jobs/" + job.id}>{job.title}</Link>
                              <small>{job.company}</small>
                            </div>
                          </div>
                        </td>
                        <td>
                          <span>{job.location || "Not listed"}</span>
                          <small>{job.details.work_mode}</small>
                        </td>
                        <td>
                          {money(
                            job.details.salary_min || job.details.salary_max,
                            job.details.currency,
                          )}
                        </td>
                        <td>
                          {job.sources[0]?.name || "Imported"}
                          {job.sources.length > 1 && (
                            <small>+{job.sources.length - 1} more</small>
                          )}
                        </td>
                        <td>
                          <Badge>{job.status}</Badge>
                        </td>
                        <td>{date(job.created_at)}</td>
                        <td>
                          <div className="row-actions">
                            {job.application_id ? (
                              <Link
                                className="icon-button"
                                aria-label="View application"
                                to={"/applications/" + job.application_id}
                              >
                                <ArrowRight size={16} />
                              </Link>
                            ) : (
                              <button
                                className="icon-button"
                                aria-label={"Shortlist " + job.title}
                                onClick={() => setShortlist(job)}
                              >
                                <BookmarkPlus size={17} />
                              </button>
                            )}
                            <a
                              className="icon-button"
                              href={job.url}
                              target="_blank"
                              rel="noreferrer"
                              aria-label="Open original job"
                            >
                              <ExternalLink size={16} />
                            </a>
                            <button
                              className="icon-button"
                              aria-label={"Ignore " + job.title}
                              onClick={() =>
                                act(async () => {
                                  await send(`/jobs/${job.id}/ignore`);
                                  query.reload();
                                }, "Job hidden from discovery")
                              }
                            >
                              <X size={15} />
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="pagination">
                <span>
                  Page {query.data.page} of{" "}
                  {Math.max(
                    1,
                    Math.ceil(query.data.total / query.data.page_size),
                  )}
                </span>
                <Button
                  variant="secondary"
                  disabled={query.data.page === 1}
                  onClick={() => set("page", String(query.data.page - 1))}
                >
                  <ChevronLeft size={15} /> Previous
                </Button>
                <Button
                  variant="secondary"
                  disabled={
                    query.data.page * query.data.page_size >= query.data.total
                  }
                  onClick={() => set("page", String(query.data.page + 1))}
                >
                  Next <ChevronRight size={15} />
                </Button>
              </div>
            </>
          ) : (
            <Empty
              title="Make space for your next opportunity"
              text="Import a job or run a configured role to start discovering matches."
            >
              <Button variant="secondary" onClick={() => setImporting(true)}>
                <Plus size={16} /> Import your first job
              </Button>
            </Empty>
          )}
        </LoadState>
      </Panel>
      {importing && (
        <ImportJob onClose={() => setImporting(false)} onSaved={query.reload} />
      )}
      {shortlist && (
        <Shortlist
          job={shortlist}
          onClose={() => setShortlist(null)}
          onSaved={query.reload}
        />
      )}
    </>
  );
}

function ContactSuggestions({ jobId }: { jobId: string }) {
  const query = useQuery<any[]>(`/jobs/${jobId}/contacts`);
  const [saved, setSaved] = useState<string[]>([]);
  const { act, busy } = useAction();
  if (!query.data?.length) return null;
  return (
    <div className="contact-suggestions">
      {query.data.map((contact) => (
        <div className="prepared-answer" key={contact.email}>
          <strong>{contact.email}</strong>
          <p>{contact.confidence}</p>
          <Button
            variant="secondary"
            disabled={saved.includes(contact.email)}
            busy={busy}
            onClick={() =>
              act(async () => {
                const { confidence: _confidence, ...record } = contact;
                await send("/contacts", record);
                setSaved((values) => [...values, contact.email]);
              }, "Contact saved for review. Outreach is not yet authorized.")
            }
          >
            <Plus size={14} />
            {saved.includes(contact.email)
              ? "Saved for review"
              : "Save business contact"}
          </Button>
        </div>
      ))}
    </div>
  );
}

export function JobDetail() {
  const { id } = useParams();
  const query = useQuery<Row>("/jobs/" + id);
  const similar = useQuery<Row[]>(id ? "/jobs/" + id + "/similar" : "");
  const savedJobs = useQuery<{ items: string[] }>("/saved-jobs");
  const [shortlist, setShortlist] = useState(false);
  const [aiAnalyzer, setAIAnalyzer] = useState<{ type: "resume"; resumeId: string } | { type: "jobmatch"; roleId: string } | null>(null);
  const { act } = useAction();
  const job = query.data;
  const isSaved = Boolean(id && savedJobs.data?.items.includes(id));
  const toggleSaved = () => {
    if (!id) return;
    const items = isSaved ? savedJobs.data!.items.filter((item) => item !== id) : [...(savedJobs.data?.items || []), id];
    act(async () => { await send("/saved-jobs", items, "PUT"); await send("/events", { event: isSaved ? "job.unsaved" : "job.saved", properties: { job_id: id } }, "POST"); savedJobs.reload(); }, isSaved ? "Removed from your watchlist" : "Saved to your watchlist");
  };
  return (
    <>
      <Link to="/jobs" className="back-link">
        <ArrowLeft size={15} /> Back to opportunities
      </Link>
      <LoadState {...query} retry={query.reload}>
        {job && (
          <>
            <PageHeader
              title={job.title}
              description={
                job.company + " · " + (job.location || "Location not listed")
              }
            >
              <a
                className="button secondary"
                href={job.url}
                target="_blank"
                rel="noreferrer"
              >
                Open original <ArrowUpRight size={16} />
              </a>
              {job.application_id ? (
                <Link
                  className="button primary"
                  to={"/applications/" + job.application_id}
                >
                  View application <ArrowRight size={16} />
                </Link>
              ) : (
                <div className="inline-actions">
                  <Button variant="secondary" onClick={toggleSaved}><BookmarkPlus size={16} /> {isSaved ? "Saved" : "Save for later"}</Button>
                  <Button onClick={() => setShortlist(true)}><BookmarkPlus size={16} /> Shortlist</Button>
                  {job.matches?.length && (
                    <Button variant="ghost" onClick={() => {
                      const roleId = job.matches[0]?.role_id;
                      if (roleId) setAIAnalyzer({ type: "jobmatch", roleId });
                    }}>
                      <Sparkles size={16} /> AI Match Analysis
                    </Button>
                  )}
                </div>
              )}
            </PageHeader>
            <div className="detail-grid">
              <div>
                <Panel title="About the opportunity">
                  <div className="job-detail-meta">
                    <span>
                      <MapPin size={16} />
                      {job.location || "Not listed"}
                    </span>
                    <span>
                      <BriefcaseBusiness size={16} />
                      {job.details.work_mode}
                    </span>
                    <span>
                      <Clock3 size={16} />
                      {date(job.posted_at || job.created_at)}
                    </span>
                  </div>
                  <div className="chips">
                    {job.skills.map((s: string) => (
                      <span className="chip" key={s}>
                        {s}
                      </span>
                    ))}
                  </div>
                  <p className="description-text">{job.description}</p>
                </Panel>
                <Panel title="Source links">
                  <div className="link-list">
                    {job.sources.map((s: any) => (
                      <a
                        key={s.url + s.name}
                        href={s.url}
                        target="_blank"
                        rel="noreferrer"
                      >
                        {s.name}
                        <ExternalLink size={16} />
                      </a>
                    ))}
                  </div>
                </Panel>
              </div>
              <div>
                <Panel
                  title="Your matching estimates"
                  subtitle="Explainable signals, not hiring predictions."
                >
                  {job.matches?.length ? (
                    job.matches.map((match: Row) => (
                      <div key={match.id} className="match-detail">
                        <div className="split">
                          <Link to={"/roles/" + match.role_id}>
                            View matching role
                          </Link>
                          <Score value={match.score} />
                        </div>
                        <div className="component-bars">
                          {Object.entries(match.explanation.components).map(
                            ([key, value]) => (
                              <div key={key}>
                                <div>
                                  <span>{key.replace("_", " ")}</span>
                                  <span>
                                    {value == null
                                      ? "Unknown"
                                      : Math.round(value as number) + "%"}
                                  </span>
                                </div>
                                <div className="progress-track">
                                  <i style={{ width: `${value || 0}%` }} />
                                </div>
                              </div>
                            ),
                          )}
                        </div>
                        <h4>Skills in common</h4>
                        <div className="chips">
                          {match.explanation.matched_skills.map((s: string) => (
                            <span key={s} className="chip success">
                              <CheckCircle2 size={12} />
                              {s}
                            </span>
                          ))}
                        </div>
                        <h4>Skills to review</h4>
                        <div className="chips">
                          {match.explanation.missing_skills.map((s: string) => (
                            <span key={s} className="chip warning">
                              {s}
                            </span>
                          ))}
                        </div>
                        {match.explanation.concerns.map((c: string) => (
                          <p className="field-note" key={c}>
                            {c}
                          </p>
                        ))}
                      </div>
                    ))
                  ) : (
                    <p className="muted">
                      Create a role, then recalculate matching to see how this
                      job fits.
                    </p>
                  )}
                </Panel>
                <Panel title="Start a conversation">
                  <ContactSuggestions jobId={job.id} />
                  <p className="muted">
                    Have a legitimate business contact for this role? Prepare a
                    personal introduction.
                  </p>
                  <Link className="button secondary" to="/emails">
                    <Send size={15} /> Draft an email
                  </Link>
                </Panel>
              </div>
            </div>
{similar.data?.length ? <Panel title="Similar opportunities" subtitle="Other roles with a related focus and work mode."><div className="top-jobs">{similar.data.map((item) => <Link to={`/jobs/${item.id}`} className="top-job" key={item.id}><div className="top-job-main"><strong>{item.title}</strong><span>{item.company} · {item.location || "Location not listed"}</span></div><ChevronRight size={17} className="muted" /></Link>)}</div></Panel> : null}
            {shortlist && (
              <Shortlist
                job={job}
                onClose={() => setShortlist(false)}
                onSaved={query.reload}
              />
            )}
            {aiAnalyzer && aiAnalyzer.type === "resume" && (
              <AIResumeAnalyzer
                resumeId={aiAnalyzer.resumeId}
                onClose={() => setAIAnalyzer(null)}
              />
            )}
            {aiAnalyzer && aiAnalyzer.type === "jobmatch" && (
              <AIJobMatchAnalyzer
                jobId={job.id}
                roleId={aiAnalyzer.roleId}
                onClose={() => setAIAnalyzer(null)}
              />
            )}
          </>
        )}
      </LoadState>
    </>
  );
 }

const statuses = [
  "SHORTLISTED",
  "APPROVAL_REQUIRED",
  "READY_TO_APPLY",
  "MANUAL_REVIEW",
  "ACTION_REQUIRED",
  "APPLIED",
  "REJECTED",
  "INTERVIEW",
  "SELECTED",
  "OFFER",
  "WITHDRAWN",
  "FAILED",
  "BLOCKED",
];

export function Applications() {
  const [params] = useSearchParams();
  const [status, setStatus] = useState("");
  const query = useQuery<Row[]>(
    "/applications?" +
      (params.get("role_id") ? "role_id=" + params.get("role_id") + "&" : "") +
      (status ? "status=" + status : ""),
  );
  const allRows = query.data || [];
  const actionOnly = params.get("actions") === "1";
  const rows = allRows.filter(
    (r) =>
      !actionOnly ||
      [
        "ACTION_REQUIRED",
        "MANUAL_REVIEW",
        "APPROVAL_REQUIRED",
        "BLOCKED",
      ].includes(r.status),
  );
  const pipeline = [
    { label: "Shortlisted", note: "Worth exploring", statuses: ["SHORTLISTED", "READY_TO_APPLY"], icon: BookmarkPlus },
    { label: "Needs you", note: "Keep moving", statuses: ["ACTION_REQUIRED", "MANUAL_REVIEW", "APPROVAL_REQUIRED", "BLOCKED"], icon: Clock3 },
    { label: "Applied", note: "In the world", statuses: ["APPLIED"], icon: Send },
    { label: "In conversation", note: "Next chapter", statuses: ["INTERVIEW", "SELECTED", "OFFER"], icon: CalendarDays },
  ];
  return (
    <>
      <PageHeader
        eyebrow="EVERY NEXT STEP, IN ONE PLACE"
        title={
          actionOnly
            ? "A little attention goes a long way."
            : "Your application center."
        }
        description="Prepare with care, track with clarity, and keep your momentum."
      >
        <Link className="button secondary" to="/answer-bank">
          Manage answer bank <ArrowUpRight size={15} />
        </Link>
        <Link className="button primary" to="/jobs">
          Find opportunities <ArrowRight size={16} />
        </Link>
      </PageHeader>
      <div className="tabs">
        <Link to="/applications" className={!actionOnly ? "active" : ""}>
          All applications
        </Link>
        <Link
          to="/applications?actions=1"
          className={actionOnly ? "active" : ""}
        >
          Action required
        </Link>
      </div>
      <div className="application-pipeline" aria-label="Application pipeline overview">
        {pipeline.map(({ label, note, statuses, icon: Icon }) => (
          <button
            className="pipeline-stage"
            key={label}
            onClick={() => setStatus(statuses[0])}
          >
            <span className="pipeline-stage-icon"><Icon size={17} /></span>
            <span className="pipeline-stage-copy"><strong>{label}</strong><small>{note}</small></span>
            <b>{allRows.filter((row) => statuses.includes(row.status)).length}</b>
          </button>
        ))}
      </div>
      <Panel>
        <div className="filter-bar">
          <span className="muted">{rows?.length || 0} applications</span>
          <select
            aria-label="Application status"
            value={status}
            onChange={(e) => setStatus(e.target.value)}
          >
            <option value="">All statuses</option>
            {statuses.map((s) => (
              <option key={s} value={s}>
                {s.replaceAll("_", " ")}
              </option>
            ))}
          </select>
        </div>
        <LoadState {...query} retry={query.reload}>
          {rows?.length ? (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Opportunity</th>
                    <th>Role</th>
                    <th>Match</th>
                    <th>Status</th>
                    <th>Recruitment stage</th>
                    <th>Applied</th>
                    <th>Last activity</th>
                    <th />
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row) => (
                    <tr key={row.id}>
                      <td>
                        <Link to={"/applications/" + row.id}>
                          {row.job.title}
                        </Link>
                        <small>{row.job.company}</small>
                      </td>
                      <td>{row.role.name}</td>
                      <td>
                        <Score value={row.score} />
                      </td>
                      <td>
                        <Badge>{row.status}</Badge>
                      </td>
                      <td>{row.stage?.name || "—"}</td>
                      <td>{date(row.applied_at)}</td>
                      <td>{date(row.updated_at, true)}</td>
                      <td>
                        <Link
                          className="icon-button"
                          aria-label="Open application"
                          to={"/applications/" + row.id}
                        >
                          <ArrowRight size={17} />
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Empty
              title={
                actionOnly
                  ? "You’re all caught up."
                  : "Your next chapter is taking shape."
              }
              text={
                actionOnly
                  ? "Applications that need your review will appear here."
                  : "Shortlist an opportunity to start preparing your first application."
              }
            />
          )}
        </LoadState>
      </Panel>
    </>
  );
}

export function ApplicationDetail() {
  const { id } = useParams();
  const query = useQuery<Row>("/applications/" + id);
  const interviews = useQuery<Row[]>("/applications/" + id + "/interviews");
  const { act, busy } = useAction();
  const [status, setStatus] = useState("APPLIED");
  const [note, setNote] = useState("");
  const [evidence, setEvidence] = useState("");
  const [artifactId, setArtifactId] = useState("");
  const [interviewConsent, setInterviewConsent] = useState(false);
  const [interviewError, setInterviewError] = useState("");
  const row = query.data;
  return (
    <>
      <Link to="/applications" className="back-link">
        <ArrowLeft size={15} /> Back to applications
      </Link>
      <LoadState {...query} retry={query.reload}>
        {row && (
          <>
            <PageHeader
              title={row.job.title}
              description={`${row.job.company} · ${row.role.name}`}
            >
              <Badge>{row.status}</Badge>
              <Button
                busy={busy}
                disabled={!!row.applied_at}
                onClick={() =>
                  act(async () => {
                    await send(`/applications/${id}/prepare`);
                    query.reload();
                  }, "Application prepared for review")
                }
              >
                <Sparkles size={16} /> Prepare application
              </Button>
              {(row.status === "SHORTLISTED" || row.status === "INFO_REQUESTED") && (
                <Button
                  busy={busy}
                  onClick={() =>
                    act(async () => {
                      await send(`/applications/${id}/submit`, {}, "POST");
                      query.reload();
                    }, "Application submitted for recruiter review")
                  }
                >
                  Submit to recruiter
                </Button>
              )}
              <a
                className="button secondary"
                href={row.job.url}
                target="_blank"
                rel="noreferrer"
              >
                Open application <ExternalLink size={16} />
              </a>
            </PageHeader>
            {row.match?.explanation && (
              <Panel title="Matching explanation" subtitle="This is advisory information, not an automatic hiring decision.">
                <p><strong>{row.match.score}% match estimate</strong></p>
                <p>Matched: {row.match.explanation.matched_skills?.join(", ") || "None recorded"}</p>
                <p>Missing: {row.match.explanation.mandatory_missing?.join(", ") || "None recorded"}</p>
                {row.match.explanation.uncertain?.length > 0 && <p>Uncertain: {row.match.explanation.uncertain.join(", ")}</p>}
              </Panel>
            )}
            {row.workflow?.length > 0 && (
              <Panel title="Recruitment progress" subtitle="Your current stage is shown below. Hiring decisions remain with the recruiter or agency.">
                <div className="application-progress" aria-label="Recruitment progress">
                  {row.workflow.map((stage: Row) => <div className={`application-progress-step ${row.stage?.id === stage.id ? "current" : ""} ${row.stage?.position > stage.position ? "complete" : ""}`} key={stage.id}>
                    <span>{row.stage?.position > stage.position ? "✓" : stage.position}</span>
                    <strong>{stage.name}</strong>
                  </div>)}
                </div>
                {row.stage && <p className="muted">Current stage: <strong>{row.stage.name}</strong></p>}
              </Panel>
            )}
            {row.offer && (
              <Panel title="Offer" subtitle="Review the terms carefully. Your response is recorded for the recruiter and agency.">
                <dl className="data-list">
                  <dt>Role</dt><dd>{row.offer.title}</dd>
                  <dt>Compensation</dt><dd>{row.offer.salary == null ? "Not disclosed" : money(row.offer.salary, row.offer.currency)}</dd>
                  <dt>Start date</dt><dd>{date(row.offer.start_date)}</dd>
                  <dt>Expires</dt><dd>{date(row.offer.expires_at)}</dd>
                  <dt>Status</dt><dd><Badge>{row.offer.status}</Badge></dd>
                </dl>
                {row.offer.terms && <div className="info-strip compact"><span>{row.offer.terms}</span></div>}
                {row.offer.status === "SENT" && (
                  <div className="inline-actions">
                    <Button busy={busy} onClick={() => act(async () => {
                      await send(`/applications/${id}/offer/decision`, { decision: "ACCEPT", note: "I accept the offer terms." });
                      query.reload();
                    }, "Offer accepted")}>Accept offer</Button>
                    <Button variant="secondary" busy={busy} onClick={() => act(async () => {
                      await send(`/applications/${id}/offer/decision`, { decision: "DECLINE", note: "I decline the offer terms." });
                      query.reload();
                    }, "Offer declined")}>Decline offer</Button>
                  </div>
                )}
                {row.offer.response_note && <p className="muted">Response: {row.offer.response_note}</p>}
                {row.offer.status === "ACCEPTED" && <Link className="text-link" to="/candidate/onboarding">Continue to onboarding <ArrowRight size={14} /></Link>}
              </Panel>
            )}
            {interviews.data && interviews.data.length > 0 && (
              <Panel title="Interview workflow" subtitle="A session is complete only after you explicitly submit completion evidence.">
                <div className="stack">
                  {interviews.data.map((session) => (
                    <div className="info-strip compact" key={session.id}>
                      <div>
                        <strong>Round {session.round?.position}: {session.round?.name}</strong>
                        <p className="muted">{session.round?.interview_type} · {session.status} · <InterviewAttemptLabel attempt={session.attempt} historical={session.is_latest_attempt === false} /></p>
                        {session.reviews?.map((review: Row) => <div className="interview-feedback" key={review.created_at}>
                          <Badge>{review.decision}</Badge>{review.score != null && <strong>{review.score}/100</strong>}
                          {review.feedback && <p>{review.feedback}</p>}
                        </div>)}
                      </div>
                      {session.status === "AUTHORIZED" || session.status === "SCHEDULED" ? (
                        <div className="stack">
                          {session.status === "AUTHORIZED" && <CandidateInterviewSchedule applicationId={String(id)} sessionId={session.id} onSaved={interviews.reload} />}
                          {session.scheduled_for && <p>Scheduled: {date(session.scheduled_for, true)}</p>}
                          {(session.round?.interview_type === "AI" || session.round?.config?.camera || session.round?.config?.microphone || session.round?.config?.screen_share || session.round?.config?.proctoring?.required) && <label className="checkbox-row"><input type="checkbox" checked={interviewConsent} onChange={(event) => setInterviewConsent(event.target.checked)} /> I understand the interview instructions, device permissions, proctoring policy, and how session evidence will be used{session.round?.interview_type === "AI" ? "; I also consent to AI-assisted screening with human review available." : "."}</label>}
                          <Button busy={busy} disabled={Boolean((session.round?.interview_type === "AI" || session.round?.config?.camera || session.round?.config?.microphone || session.round?.config?.screen_share || session.round?.config?.proctoring?.required) && !interviewConsent)} onClick={() => act(async () => {
                            try {
                              setInterviewError("");
                              const readiness = await checkBrowserReadiness(session.round?.config || {});
                              const { readiness: confirmed, streams } = await requestInterviewPermissions(session.round?.config || {}, readiness);
                              try {
                                await send(`/applications/${id}/interviews/${session.id}/start`, { consent: interviewConsent, ai_disclosure_consent: session.round?.interview_type === "AI" ? interviewConsent : true, readiness: confirmed }, "POST");
                              } finally {
                                stopInterviewStreams(streams);
                              }
                              interviews.reload();
                            } catch (error) {
                              setInterviewError(error instanceof Error ? error.message : "Device permissions or browser readiness failed. You can retry or reschedule.");
                              throw error;
                            }
                          }, "Interview session started")}>Start session</Button>
                          {interviewError && <p className="warning-note">{interviewError}</p>}
                          {session.status === "SCHEDULED" && <div className="inline-actions"><a className="button secondary" href={`/api/applications/${id}/interviews/${session.id}/calendar.ics`}>Download calendar</a><Button variant="secondary" busy={busy} onClick={() => act(async () => { await send(`/applications/${id}/interviews/${session.id}/calendar-sync`, { provider: "google_calendar" }, "POST"); interviews.reload(); }, "Google Calendar event created")}>Sync Google Calendar</Button><Button variant="secondary" busy={busy} onClick={() => act(async () => { await send(`/applications/${id}/interviews/${session.id}/calendar-sync`, { provider: "outlook_calendar" }, "POST"); interviews.reload(); }, "Outlook Calendar event created")}>Sync Outlook</Button></div>}
                        </div>
                      ) : session.status === "IN_PROGRESS" ? (
                        <AssessmentRunner applicationId={String(id)} session={session} artifactId={artifactId} setArtifactId={setArtifactId} busy={busy} act={act} onRefresh={interviews.reload} />
                      ) : session.is_latest_attempt !== false && session.round?.interview_type === "AI" && ["FAILED", "COMPLETED", "AWAITING_REVIEW"].includes(session.status) && !session.evidence?.candidate_human_review_requested ? (
                        <Button variant="secondary" busy={busy} onClick={() => act(async () => { await send(`/applications/${id}/interviews/${session.id}/human-review`, { reason: "I am requesting human review of this AI screening outcome." }, "POST"); interviews.reload(); }, "Human review requested")}>Request human review</Button>
                      ) : null}
                    </div>
                  ))}
                </div>
              </Panel>
            )}
            <div className="detail-grid">
              <div>
                <Panel
                  title="Prepared for you"
                  subtitle="Review your information before submitting on the employer’s site."
                >
                  {row.prepared?.candidate ? (
                    <>
                      <dl className="data-list">
                        <dt>Candidate</dt>
                        <dd>{row.prepared.candidate.full_name}</dd>
                        <dt>Email</dt>
                        <dd>{row.prepared.candidate.email}</dd>
                        <dt>Phone</dt>
                        <dd>{row.prepared.candidate.phone || "Missing"}</dd>
                        <dt>Resume</dt>
                        <dd>{row.prepared.resume_name || "Select a resume"}</dd>
                      </dl>
                      {row.resume_id && (
                        <a
                          href={`/api/resumes/${row.resume_id}/download`}
                          className="text-link"
                        >
                          Download resume <ArrowUpRight size={14} />
                        </a>
                      )}
                      {row.prepared.missing?.map((item: string) => (
                        <div className="warning-note" key={item}>
                          {item}
                        </div>
                      ))}
                      <h3 className="subheading">Your reusable answers</h3>
                      {Object.entries(row.prepared.answers || {}).map(
                        ([q, a]) => (
                          <div className="prepared-answer" key={q}>
                            <strong>{q}</strong>
                            <p>{String(a)}</p>
                          </div>
                        ),
                      )}
                      <Link to="/answer-bank" className="text-link">
                        Edit answers, then prepare again{" "}
                        <ArrowRight size={14} />
                      </Link>
                    </>
                  ) : (
                    <Empty
                      title="A good application starts with preparation."
                      text="Prepare this application to gather your resume, profile, and reusable answers."
                    />
                  )}
                  <div className="info-strip compact">
                    <CheckCircle2 size={18} />
                    <span>
                      No external application is submitted by preparing this
                      record. Your source requires manual submission.
                    </span>
                  </div>
                </Panel>
                <Panel title="Application history">
                  <div className="timeline">
                    {row.events?.map((event: Row) => (
                      <div key={event.id}>
                        <span className="timeline-dot" />
                        <div>
                          <Badge>{event.status}</Badge>
                          <p>{event.note}</p>
                          <small>{date(event.created_at, true)}</small>
                        </div>
                      </div>
                    ))}
                  </div>
                </Panel>
              </div>
              <Panel
                title="Record your next step"
                subtitle="Keep a traceable account of what happened."
              >
                <form
                  className="stack"
                  onSubmit={(e) => {
                    e.preventDefault();
                    act(async () => {
                      await send(
                        "/applications/" + id,
                        { status, note, evidence: evidence || null },
                        "PATCH",
                      );
                      query.reload();
                      setNote("");
                    }, "Application status updated");
                  }}
                >
                  <Field label="New status">
                    <select
                      value={status}
                      onChange={(e) => setStatus(e.target.value)}
                    >
                      {statuses.map((s) => (
                        <option key={s} value={s}>
                          {s.replaceAll("_", " ")}
                        </option>
                      ))}
                    </select>
                  </Field>
                  <Field label="What happened?">
                    <textarea
                      required
                      minLength={3}
                      rows={4}
                      value={note}
                      onChange={(e) => setNote(e.target.value)}
                      placeholder="e.g. Submitted on the company careers page"
                    />
                  </Field>
                  <Field
                    label="Confirmation / evidence"
                    hint="Required for submitted applications and recruiter outcomes. Add a reference, confirmation URL, or email details."
                  >
                    <textarea
                      rows={3}
                      value={evidence}
                      onChange={(e) => setEvidence(e.target.value)}
                      placeholder="Application reference or confirmation details"
                    />
                  </Field>
                  <Button busy={busy} type="submit">
                    Save status <CheckCircle2 size={16} />
                  </Button>
                  {row.evidence && (
                    <div className="evidence">
                      <strong>Recorded evidence</strong>
                      <p>{row.evidence}</p>
                    </div>
                  )}
                </form>
              </Panel>
            </div>
          </>
        )}
      </LoadState>
    </>
  );
}

function VoiceAnswer({ onRecorded, hasRecording }: { onRecorded: (dataUrl: string) => void; hasRecording: boolean }) {
  const recorder = useRef<MediaRecorder | null>(null);
  const stream = useRef<MediaStream | null>(null);
  const [recording, setRecording] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => () => {
    recorder.current?.stop();
    stream.current?.getTracks().forEach((track) => track.stop());
  }, []);
  const start = async () => {
    try {
      setError("");
      if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") throw new Error("Voice recording is not supported in this browser.");
      stream.current = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mimeType = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4"].find((type) => MediaRecorder.isTypeSupported(type));
      const chunks: Blob[] = [];
      const nextRecorder = new MediaRecorder(stream.current, mimeType ? { mimeType } : undefined);
      recorder.current = nextRecorder;
      nextRecorder.ondataavailable = (event) => { if (event.data.size) chunks.push(event.data); };
      nextRecorder.onstop = () => {
        const reader = new FileReader();
        reader.onloadend = () => onRecorded(String(reader.result || ""));
        reader.readAsDataURL(new Blob(chunks, { type: nextRecorder.mimeType || "audio/webm" }));
        stream.current?.getTracks().forEach((track) => track.stop());
        stream.current = null;
      };
      nextRecorder.start();
      setRecording(true);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Microphone permission was not granted.");
      stream.current?.getTracks().forEach((track) => track.stop());
      stream.current = null;
    }
  };
  const stop = () => {
    recorder.current?.stop();
    recorder.current = null;
    setRecording(false);
  };
  return <div className="voice-answer"><div className="inline-actions"><Button type="button" variant={recording ? "secondary" : "ghost"} onClick={recording ? stop : start}>{recording ? "Stop recording" : hasRecording ? "Record again" : "Record voice answer"}</Button>{hasRecording && !recording && <span className="success-note">Voice response ready</span>}</div>{error && <p className="warning-note">{error} You can use the written response instead.</p>}</div>;
}

function AssessmentRunner({
  applicationId,
  session,
  artifactId,
  setArtifactId,
  busy,
  act,
  onRefresh,
}: {
  applicationId: string;
  session: Row;
  artifactId: string;
  setArtifactId: (value: string) => void;
  busy: boolean;
  act: ReturnType<typeof useAction>["act"];
  onRefresh: () => void;
}) {
  const assessment = useQuery<Row>(`/applications/${applicationId}/interviews/${session.id}/assessment`);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [saved, setSaved] = useState<Record<string, boolean>>({});
  const [voiceAnswers, setVoiceAnswers] = useState<Record<string, string>>({});
  const [activeIndex, setActiveIndex] = useState(0);
  const questions = assessment.data?.questions || [];
  const answeredCount = Object.values(saved).filter(Boolean).length;
  const currentQuestion = questions[activeIndex] as Row | undefined;
  useEffect(() => {
    if (!questions.length) return;
    const nextAnswers: Record<string, string> = {};
    const nextSaved: Record<string, boolean> = {};
    questions.forEach((question: Row) => {
      nextAnswers[question.id] = String(question.answer_text || "");
      nextSaved[question.id] = Boolean(question.answered);
    });
    setAnswers(nextAnswers);
    setSaved(nextSaved);
    setActiveIndex((current) => Math.min(current, questions.length - 1));
  }, [assessment.data?.session_id, questions.length]);
  return <div className="assessment-runner">
    <LoadState loading={assessment.loading} error={assessment.error} retry={assessment.reload}>
      <div className="assessment-runner-head"><div><strong>Assessment in progress</strong><small>{answeredCount}/{questions.length || 0} responses saved · {assessment.data?.proctoring?.status || "proctoring not required"}</small></div><Badge>{session.round?.config?.difficulty || "MODERATE"}</Badge></div>
      {assessment.data?.instructions && <p className="muted">{assessment.data.instructions}</p>}
      {currentQuestion ? <div className="assessment-question-list"><div className="assessment-question"><div className="assessment-question-meta"><Badge>{currentQuestion.sequence} / {questions.length}</Badge><span>{currentQuestion.section_key} · {currentQuestion.response_mode} · {currentQuestion.marks} mark{currentQuestion.marks === 1 ? "" : "s"}</span></div><h4>{currentQuestion.prompt}</h4>{currentQuestion.response_mode === "AUDIO" && <VoiceAnswer hasRecording={Boolean(voiceAnswers[currentQuestion.id])} onRecorded={(dataUrl) => setVoiceAnswers({ ...voiceAnswers, [currentQuestion.id]: dataUrl })} />}<textarea rows={7} value={answers[currentQuestion.id] || ""} onChange={(event) => setAnswers({ ...answers, [currentQuestion.id]: event.target.value })} placeholder={currentQuestion.response_mode === "AUDIO" ? "Optional transcript or written fallback" : "Write your own response. Your answer is saved to this question only."} /><div className="inline-actions"><Button variant="secondary" busy={busy} disabled={(!answers[currentQuestion.id]?.trim() && !voiceAnswers[currentQuestion.id]) || saved[currentQuestion.id]} onClick={() => act(async () => { await send(`/applications/${applicationId}/interviews/${session.id}/questions/${currentQuestion.id}/response`, { question_id: currentQuestion.id, answer_text: answers[currentQuestion.id] || (voiceAnswers[currentQuestion.id] ? "Voice response submitted" : ""), answer_payload: voiceAnswers[currentQuestion.id] ? { audio_data_url: voiceAnswers[currentQuestion.id] } : {} }); setSaved({ ...saved, [currentQuestion.id]: true }); assessment.reload(); }, "Response saved")}>{saved[currentQuestion.id] ? "Saved" : "Save response"}</Button>{saved[currentQuestion.id] && <span className="success-note">Saved</span>}</div><div className="assessment-step-actions"><Button variant="ghost" disabled={activeIndex === 0} onClick={() => setActiveIndex((current) => Math.max(0, current - 1))}>Previous</Button><Button variant="secondary" disabled={activeIndex >= questions.length - 1} onClick={() => setActiveIndex((current) => Math.min(questions.length - 1, current + 1))}>Next question</Button></div></div></div> : <div className="info-strip compact"><strong>No validated questions are available yet.</strong><p className="muted">Your session can still be submitted with the required evidence, and the hiring team will see that the question bank needs replenishment.</p></div>}
      <div className="assessment-complete"><input aria-label="Assessment evidence identifier" placeholder="Evidence or submission ID (required for practical rounds)" value={artifactId} onChange={(event) => setArtifactId(event.target.value)} /><Button busy={busy} onClick={() => act(async () => { await send(`/applications/${applicationId}/interviews/${session.id}/complete`, { idempotency_key: `${session.id}-completion`, evidence: { completed: true, answered_count: answeredCount, ...(artifactId ? { artifact_id: artifactId, submission_id: artifactId } : {}) }, result: {} }); onRefresh(); }, "Interview submitted for review")}>Submit completion</Button></div>
    </LoadState>
  </div>;
}
