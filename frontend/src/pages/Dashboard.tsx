import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowDownToLine,
  ArrowRight,
  ArrowUpRight,
  BriefcaseBusiness,
  CalendarDays,
  Check,
  CheckCircle2,
  ChevronRight,
  CircleDot,
  Clock3,
  ListChecks,
  Plus,
  Send,
  Sparkles,
  Target,
  TrendingUp,
  Zap,
} from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { date, send } from "../api";
import type { Row } from "../api";
import {
  Badge,
  Button,
  Empty,
  LoadState,
  PageHeader,
  Panel,
  Score,
  SectionLink,
  useAction,
  useApp,
  useQuery,
} from "../ui";

export function Dashboard() {
  const { user } = useApp();
  const [days, setDays] = useState(7);
  const query = useQuery("/dashboard?days=" + days);
  const summary = useQuery("/daily-summary");
  const roles = useQuery<Row[]>("/roles");
  const preferences = useQuery("/settings");
  const { act, busy } = useAction();
  const data = query.data;
  const focusDate = summary.data?.date || new Date().toISOString().slice(0, 10);
  const [focusDone, setFocusDone] = useState<Record<string, boolean>>({});
  useEffect(() => {
    try {
      setFocusDone(JSON.parse(localStorage.getItem(`jobagent-focus-${focusDate}`) || "{}"));
    } catch {
      setFocusDone({});
    }
  }, [focusDate]);
  useEffect(() => {
    void send("/events", { event: "dashboard.viewed", properties: { days } }, "POST").catch(() => undefined);
  }, []);
  const focusItems = [
    {
      id: "review-actions",
      label: summary.data?.manual_actions ? "Review pending actions" : "Check your pipeline",
      detail: summary.data?.manual_actions
        ? `${summary.data.manual_actions} application${summary.data.manual_actions === 1 ? "" : "s"} waiting on you`
        : "Keep your application board moving",
      href: "/applications?actions=1",
      icon: Clock3,
    },
    {
      id: "review-matches",
      label: "Review fresh opportunities",
      detail: summary.data?.jobs_found
        ? `${summary.data.jobs_found} new match${summary.data.jobs_found === 1 ? "" : "es"} in the last 24 hours`
        : "See what your roles are finding",
      href: "/jobs",
      icon: BriefcaseBusiness,
    },
    {
      id: "prep-conversation",
      label: summary.data?.interviews ? "Prepare for your next conversation" : "Polish your next move",
      detail: summary.data?.interviews
        ? `${summary.data.interviews} interview-stage application${summary.data.interviews === 1 ? "" : "s"} to revisit`
        : "Keep your profile and answers ready",
      href: summary.data?.interviews ? "/applications" : "/profile",
      icon: summary.data?.interviews ? CalendarDays : Sparkles,
    },
    {
      id: "run-search",
      label: "Run a focused search",
      detail: `${data?.active_roles || 0} active role${data?.active_roles === 1 ? "" : "s"} ready to work for you`,
      href: "/automation",
      icon: Zap,
    },
  ];
  const focusComplete = focusItems.filter((item) => focusDone[item.id]).length;
  const setupSteps = [
    {
      label: "Complete your profile",
      detail: "Help Candidora understand your direction.",
      done: Boolean(data?.profile_status?.complete),
      href: "/profile",
    },
    {
      label: "Add a resume",
      detail: "Give each role evidence to work with.",
      done: Boolean(data?.resume_status?.count),
      href: "/resumes",
    },
    {
      label: "Create a role",
      detail: "Set the kind of opportunity you want.",
      done: Boolean(roles.data?.length),
      href: "/roles/new",
    },
    {
      label: "Review your first matches",
      detail: "See the opportunities that fit your direction.",
      done: Boolean(data?.jobs_total),
      href: "/jobs",
    },
  ];
  const setupComplete = setupSteps.filter((step) => step.done).length;
  const toggleFocus = (id: string) => {
    const next = { ...focusDone, [id]: !focusDone[id] };
    setFocusDone(next);
    localStorage.setItem(`jobagent-focus-${focusDate}`, JSON.stringify(next));
  };
  const stats = [
    {
      label: "Opportunities found",
      value: data?.jobs_total,
      icon: BriefcaseBusiness,
      tone: "mint",
      note: `${data?.jobs_today || 0} discovered today`,
    },
    {
      label: "Strong matches",
      value: data?.matching_jobs,
      icon: Target,
      tone: "blue",
      note: "Above your role thresholds",
    },
    {
      label: "Applications sent",
      value: data?.applications_sent,
      icon: Send,
      tone: "purple",
      note: `${data?.shortlisted || 0} on your shortlist`,
    },
    {
      label: "Interview stage",
      value: data?.interviews,
      icon: CalendarDays,
      tone: "peach",
      note: `${data?.offers || 0} offers in your pipeline`,
    },
  ];
  return (
    <>
      <PageHeader
        eyebrow="YOUR CAREER, IN MOTION"
        title={`Let’s make your next move, ${user.name.split(" ")[0]}.`}
        description="A little progress every day adds up to something great."
      >
        <Button variant="secondary" onClick={() => window.print()}>
          <ArrowDownToLine size={16} /> Export overview
        </Button>
        <Link className="button primary" to="/roles/new">
          <Plus size={17} /> Add role
        </Link>
      </PageHeader>
      {preferences.data?.demo?.enabled && (
        <div className="demo-banner">
          Demo workspace · All seeded companies, activity, and outcomes are
          illustrative. No seeded application or email was submitted.
        </div>
      )}
      {setupComplete < setupSteps.length && (
        <section className="setup-card" aria-labelledby="setup-title">
          <div className="setup-card-heading">
            <div>
              <div className="eyebrow">A CLEARER FIRST SESSION</div>
              <h2 id="setup-title">Get your workspace ready</h2>
              <p>Four small steps make your matches more useful.</p>
            </div>
            <strong className="setup-progress">{setupComplete}/{setupSteps.length}</strong>
          </div>
          <div className="setup-steps">
            {setupSteps.map((step, index) => (
              <Link className={`setup-step ${step.done ? "done" : ""}`} to={step.href} key={step.label}>
                <span className="setup-step-number">{step.done ? <Check size={15} /> : index + 1}</span>
                <span>
                  <strong>{step.label}</strong>
                  <small>{step.done ? "Complete" : step.detail}</small>
                </span>
                {!step.done && <ChevronRight size={16} />}
              </Link>
            ))}
          </div>
        </section>
      )}
      <div className="metric-grid" aria-label="Workspace overview">
        <article className="metric-card"><span>Profile & resume</span><strong>{data?.profile_status?.complete ? "Ready" : "Needs attention"}</strong><small>{data?.resume_status?.count ?? 0} active resume(s)</small></article>
        <article className="metric-card"><span>Next steps</span><strong>{data?.pending_actions ?? "—"}</strong><small>Pending application actions</small></article>
        <article className="metric-card"><span>Interviews</span><strong>{data?.upcoming_interviews?.length ?? 0}</strong><small>Upcoming · Completed rounds: {data?.completed_rounds?.length ?? 0}</small></article>
        <article className="metric-card"><span>Notifications</span><strong>{data?.notifications_unread ?? 0}</strong><small>Unread updates</small></article>
      </div>
      <LoadState {...query} retry={query.reload}>
        <section className="hero-card">
          <div className="hero-copy">
            <div className="hero-tag">
              <span /> YOUR NEXT CHAPTER
            </div>
            <h2>
              The right opportunity.
              <br />A more intentional search.
            </h2>
            <p>
              Your roles bring everything into focus. Discover better matches
              <br className="desktop-only" /> and turn your next step into a
              clear plan.
            </p>
            <div className="hero-actions">
              <Link to="/jobs" className="button hero-button">
                Explore opportunities <ArrowUpRight size={17} />
              </Link>
              <Link className="hero-link" to="/automation">
                View your automation <ArrowRight size={15} />
              </Link>
            </div>
          </div>
          <div className="hero-visual" aria-hidden="true">
            <div className="orbit orbit-one" />
            <div className="orbit orbit-two" />
            <div className="orbit orbit-three" />
            <div className="orbit-center">
              <Sparkles size={37} strokeWidth={1.4} />
            </div>
            <div className="float-card float-top">
              <span className="float-icon">
                <Target size={17} />
              </span>
              <div>
                <strong>Find your fit</strong>
                <small>Matching, made personal</small>
              </div>
              <Check size={14} />
            </div>
            <div className="float-card float-bottom">
              <span className="float-icon orange">
                <TrendingUp size={17} />
              </span>
              <div>
                <strong>Keep moving forward</strong>
                <small>One opportunity at a time</small>
              </div>
            </div>
            <span className="orbit-spark s1">✦</span>
            <span className="orbit-spark s2">✦</span>
            <div className="visual-label">A LITTLE CLARITY GOES A LONG WAY</div>
          </div>
        </section>
        <div className="stat-grid">
          {stats.map(({ label, value, icon: Icon, tone, note }) => (
            <div className="stat-card" key={label}>
              <div className="stat-top">
                <span>{label}</span>
                <div className={`stat-icon ${tone}`}>
                  <Icon size={18} />
                </div>
              </div>
              <strong>{value ?? 0}</strong>
              <div className="stat-foot">
                <span className="mini-dot" />
                {note}
              </div>
            </div>
          ))}
        </div>
        <section className="focus-strip">
          <div className="focus-intro">
            <div className="focus-kicker"><ListChecks size={15} /> TODAY’S FOCUS</div>
            <h2>A small plan for meaningful momentum.</h2>
            <p>Four useful moves, sized for the time and energy you have today.</p>
            <div className="focus-progress" aria-label={`${focusComplete} of ${focusItems.length} focus items complete`}>
              <span><strong>{focusComplete}/{focusItems.length}</strong> complete</span>
              <i><b style={{ width: `${(focusComplete / focusItems.length) * 100}%` }} /></i>
            </div>
          </div>
          <div className="focus-list">
            {focusItems.map(({ id, label, detail, href, icon: Icon }) => (
              <div className={`focus-item ${focusDone[id] ? "done" : ""}`} key={id}>
                <button
                  className="focus-check"
                  aria-label={`${focusDone[id] ? "Mark incomplete" : "Complete"}: ${label}`}
                  aria-pressed={Boolean(focusDone[id])}
                  onClick={() => toggleFocus(id)}
                >
                  {focusDone[id] ? <CheckCircle2 size={18} /> : <Icon size={17} />}
                </button>
                <Link to={href} className="focus-copy">
                  <strong>{label}</strong>
                  <small>{detail}</small>
                </Link>
                <ArrowRight size={15} className="muted" />
              </div>
            ))}
          </div>
        </section>
        <div className="dashboard-grid">
          <Panel
            title="Your search, in motion"
            subtitle="A clear view of your daily progress."
            action={
              <select
                aria-label="Activity date range"
                value={days}
                onChange={(e) => setDays(Number(e.target.value))}
              >
                <option value={7}>Last 7 days</option>
                <option value={30}>Last 30 days</option>
                <option value={90}>Last 90 days</option>
              </select>
            }
          >
            <div className="chart-legend">
              <span>
                <i className="green-dot" />
                Jobs discovered
              </span>
              <span>
                <i className="orange-dot" />
                Applications
              </span>
            </div>
            <div className="activity-chart">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart
                  data={data?.activity || []}
                  margin={{ left: -22, right: 12, top: 15, bottom: 0 }}
                >
                  <defs>
                    <linearGradient
                      id="activityGreen"
                      x1="0"
                      y1="0"
                      x2="0"
                      y2="1"
                    >
                      <stop
                        offset="0%"
                        stopColor="#26735b"
                        stopOpacity={0.17}
                      />
                      <stop offset="100%" stopColor="#26735b" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid
                    vertical={false}
                    strokeDasharray="4 5"
                    stroke="var(--line)"
                  />
                  <XAxis
                    dataKey="date"
                    tickFormatter={(value) =>
                      new Date(value + "T12:00:00").toLocaleDateString(
                        undefined,
                        {
                          weekday: days === 7 ? "short" : undefined,
                          day: days !== 7 ? "numeric" : undefined,
                        },
                      )
                    }
                    axisLine={false}
                    tickLine={false}
                    tick={{ fontSize: 11, fill: "#8b918b" }}
                    dy={8}
                  />
                  <YAxis
                    allowDecimals={false}
                    axisLine={false}
                    tickLine={false}
                    tick={{ fontSize: 11, fill: "#8b918b" }}
                  />
                  <Tooltip
                    contentStyle={{
                      borderRadius: 10,
                      border: "1px solid #e3e7e3",
                      fontSize: 12,
                    }}
                    labelFormatter={(value) => String(value)}
                  />
                  <Area
                    type="monotone"
                    dataKey="jobs"
                    isAnimationActive={false}
                    name="Jobs discovered"
                    stroke="#26735b"
                    strokeWidth={2.5}
                    fill="url(#activityGreen)"
                  />
                  <Area
                    type="monotone"
                    dataKey="applications"
                    isAnimationActive={false}
                    name="Applications"
                    stroke="#dbaa71"
                    strokeWidth={2}
                    fill="transparent"
                  />
                </AreaChart>
              </ResponsiveContainer>
            </div>
            <div className="chart-footer">
              <TrendingUp size={15} />
              <span>Every step counts. Keep a steady rhythm.</span>
              <span>{data?.active_roles || 0} active roles</span>
            </div>
          </Panel>
          <Panel
            title="Your application journey"
            subtitle="From first match to the next chapter."
            action={<CircleDot size={19} className="muted" />}
          >
            <div className="journey">
              {[
                {
                  label: "Discovered",
                  count: data?.jobs_total,
                  color: "green",
                  icon: SearchIcon,
                },
                {
                  label: "Strong matches",
                  count: data?.matching_jobs,
                  color: "blue",
                  icon: Target,
                },
                {
                  label: "Applications sent",
                  count: data?.applications_sent,
                  color: "purple",
                  icon: Send,
                },
                {
                  label: "Interviews & offers",
                  count: data?.interviews,
                  color: "orange",
                  icon: CalendarDays,
                },
              ].map((stage, index) => (
                <div className="journey-row" key={stage.label}>
                  <div className={`journey-icon ${stage.color}`}>
                    <stage.icon size={17} />
                  </div>
                  <div>
                    <span>{stage.label}</span>
                    <div className="journey-track">
                      <i
                        style={{
                          width: `${Math.max(4, Math.min(100, ((stage.count || 0) / (data?.jobs_total || 1)) * 100))}%`,
                        }}
                      />
                    </div>
                  </div>
                  <strong>{stage.count || 0}</strong>
                  {index < 3 && <div className="journey-connector" />}
                </div>
              ))}
            </div>
            <Link to="/applications" className="panel-bottom-link">
              See your application center <ArrowUpRight size={15} />
            </Link>
          </Panel>
        </div>
        <div className="dashboard-grid lower">
          <Panel
            title="A few opportunities worth a look"
            subtitle="Ranked using your matching preferences. Scores are estimates."
            action={<SectionLink to="/jobs">View all jobs</SectionLink>}
          >
            {data?.top_jobs?.length ? (
              <div className="top-jobs">
                {data.top_jobs.map((job: Row, index: number) => (
                  <Link to={"/jobs/" + job.id} className="top-job" key={job.id}>
                    <span className={`company-avatar c${index % 4}`}>
                      {job.company.substring(0, 1)}
                    </span>
                    <div className="top-job-main">
                      <strong>{job.title}</strong>
                      <span>
                        {job.company}
                        <i>·</i>
                        {job.location || "Location not listed"}
                      </span>
                    </div>
                    <Score value={job.score} />
                    <ChevronRight size={17} className="muted" />
                  </Link>
                ))}
              </div>
            ) : (
              <Empty
                title="Your next opportunity starts here"
                text="Create a role and connect a public job board, or import a job to see your first match."
              >
                <Link to="/sources" className="button secondary">
                  Set up job sources <ArrowRight size={15} />
                </Link>
              </Empty>
            )}
          </Panel>
          <Panel
            title="Roles that work for you"
            subtitle="Independent searches. A shared goal."
            action={
              <Link
                to="/roles/new"
                className="icon-button"
                aria-label="Add role"
              >
                <Plus size={18} />
              </Link>
            }
          >
            <div className="dashboard-roles">
              {roles.data?.length ? (
                roles.data.slice(0, 3).map((role, index) => (
                  <div className="dashboard-role" key={role.id}>
                    <div className={`role-glyph c${index % 4}`}>
                      <Target size={18} />
                    </div>
                    <div>
                      <Link to={"/roles/" + role.id}>{role.name}</Link>
                      <small>
                        {role.config.work_mode} <i>·</i>{" "}
                        {role.config.application_mode === "manual"
                          ? "Manual review"
                          : "Assisted applications"}
                      </small>
                    </div>
                    <span
                      className={`status-dot ${role.enabled ? "on" : ""}`}
                    />
                    <button
                      className="icon-button"
                      aria-label={"Run " + role.name}
                      disabled={busy || !role.enabled}
                      onClick={() =>
                        act(async () => {
                          await send(`/roles/${role.id}/run`);
                          query.reload();
                        }, "Search queued. Follow progress in Automation.")
                      }
                    >
                      <Zap size={15} />
                    </button>
                  </div>
                ))
              ) : (
                <div className="compact-empty">
                  Define a role to bring your search into focus.
                </div>
              )}
            </div>
            <Link to="/roles" className="panel-bottom-link">
              Manage your roles <ArrowUpRight size={15} />
            </Link>
            <div className="review-callout">
              <div>
                <Clock3 size={17} />
                <strong>
                  {data?.pending_actions || 0} actions need a look
                </strong>
              </div>
              <p>A quick review can keep your search moving.</p>
              <Link to="/applications?actions=1">
                Review pending actions <ArrowRight size={14} />
              </Link>
            </div>
          </Panel>
        </div>
        <Panel title="Application pulse" subtitle="Your most recent application updates." action={<SectionLink to="/applications">Open applications</SectionLink>}>
          {data?.application_timeline?.length ? <div className="timeline dashboard-timeline">
            {data.application_timeline.slice(0, 5).map((item: Row) => <Link to={`/applications/${item.id}`} className="timeline-item" key={item.id}>
              <span className="timeline-dot" /><div><strong>{item.job_title}</strong><small>{item.company} · {String(item.status).replaceAll("_", " ")}</small></div><time>{date(item.updated_at, true)}</time>
            </Link>)}
          </div> : <Empty title="No applications yet" text="Shortlist a job to start tracking your application journey." />}
        </Panel>
        <Panel
          title="Behind the scenes"
          subtitle="Your latest automation runs, all in one place."
          action={<SectionLink to="/automation">Run history</SectionLink>}
        >
          {data?.recent_runs?.length ? (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Run</th>
                    <th>Started</th>
                    <th>Jobs found</th>
                    <th>Matched</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {data.recent_runs.map((run: Row) => (
                    <tr key={run.id}>
                      <td>
                        <Link to="/automation">
                          {roles.data?.find((r) => r.id === run.role_id)
                            ?.name || "Role search"}
                        </Link>
                      </td>
                      <td>{date(run.created_at, true)}</td>
                      <td>{run.counters.found || 0}</td>
                      <td>{run.counters.matched || 0}</td>
                      <td>
                        <Badge>{run.status}</Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="quiet-empty">
              <Zap size={17} />
              <span>
                Your first run will appear here. Run a role whenever you’re
                ready.
              </span>
            </div>
          )}
        </Panel>
      </LoadState>
    </>
  );
}
const SearchIcon = BriefcaseBusiness;
