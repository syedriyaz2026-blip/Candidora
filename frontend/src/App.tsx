import { Component, lazy, Suspense, useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import {
  NavLink,
  Navigate,
  Route,
  Routes,
  useLocation,
  useNavigate,
} from "react-router-dom";
import {
  Activity,
  ArrowLeft,
  ArrowUpRight,
  ArrowRight,
  Bell,
  BookOpen,
  BriefcaseBusiness,
  Building2,
  CalendarClock,
  CheckCircle2,
  ChevronDown,
  CircleHelp,
  Command,
  CreditCard,
  Download,
  Eye,
  EyeOff,
  FileText,
  FileCheck2,
  Globe2,
  LayoutDashboard,
  Layers3,
  Link2,
  LogOut,
  Mail,
  Menu,
  Moon,
  Search,
  Settings2,
  ShieldCheck,
  Sparkles,
  Sun,
  Target,
  UserRound,
  UsersRound,
  Workflow,
  X,
  Zap,
} from "lucide-react";
import { api, send, setCsrf } from "./api";
import type { User } from "./api";
const LeadCRM = lazy(() => import("./pages/LeadCRM").then(m => ({ default: m.LeadCRM })));
const ServiceCatalogue = lazy(() => import("./pages/ServiceCatalogue").then(m => ({ default: m.ServiceCatalogue })));
const AdminRecordDetails = lazy(() => import("./pages/AdminRecordDetails").then(m => ({ default: m.AdminRecordDetails })));
import { canOpenWorkspacePath, isPlatformOperator, workspacePath } from "./access";
import { AppContext, Button, Field } from "./ui";
import { WebSocketProvider } from "./context/WebSocketContext";
import { MarketingSite, PublicJobDetail, PublicJobs, PublicNotFound, isMarketingPath, marketingPathToKey } from "./pages/Marketing";
import { SEO, privateSeo } from "./seo";
const Dashboard = lazy(() => import("./pages/Dashboard").then((m) => ({ default: m.Dashboard })));
const RoleEditor = lazy(() => import("./pages/Roles").then((m) => ({ default: m.RoleEditor })));
const Roles = lazy(() => import("./pages/Roles").then((m) => ({ default: m.Roles })));
const ApplicationDetail = lazy(() => import("./pages/Jobs").then((m) => ({ default: m.ApplicationDetail })));
const Applications = lazy(() => import("./pages/Jobs").then((m) => ({ default: m.Applications })));
const JobDetail = lazy(() => import("./pages/Jobs").then((m) => ({ default: m.JobDetail })));
const Jobs = lazy(() => import("./pages/Jobs").then((m) => ({ default: m.Jobs })));
const Profile = lazy(() => import("./pages/Workspace").then((m) => ({ default: m.Profile })));
const Resumes = lazy(() => import("./pages/Workspace").then((m) => ({ default: m.Resumes })));
const Sources = lazy(() => import("./pages/Workspace").then((m) => ({ default: m.Sources })));
const Connections = lazy(() => import("./pages/Workspace").then((m) => ({ default: m.Connections })));
const Billing = lazy(() => import("./pages/Billing").then((m) => ({ default: m.Billing })));
const Contacts = lazy(() => import("./pages/Outreach").then((m) => ({ default: m.Contacts })));
const EmailTemplates = lazy(() => import("./pages/Outreach").then((m) => ({ default: m.EmailTemplates })));
const AnswerBank = lazy(() => import("./pages/Outreach").then((m) => ({ default: m.AnswerBank })));
const Emails = lazy(() => import("./pages/Outreach").then((m) => ({ default: m.Emails })));
const Admin = lazy(() => import("./pages/Operations").then((m) => ({ default: m.Admin })));
const Automation = lazy(() => import("./pages/Operations").then((m) => ({ default: m.Automation })));
const Companies = lazy(() => import("./pages/Operations").then((m) => ({ default: m.Companies })));
const Health = lazy(() => import("./pages/Operations").then((m) => ({ default: m.Health })));
const Notifications = lazy(() => import("./pages/Operations").then((m) => ({ default: m.Notifications })));
const Scheduler = lazy(() => import("./pages/Operations").then((m) => ({ default: m.Scheduler })));
const Settings = lazy(() => import("./pages/Operations").then((m) => ({ default: m.Settings })));
const AgencyDashboard = lazy(() => import("./pages/Agency").then((m) => ({ default: m.AgencyDashboard })));
const AgencyInvitation = lazy(() => import("./pages/Agency").then((m) => ({ default: m.AgencyInvitation })));
const CompanyDashboard = lazy(() => import("./pages/Company").then((m) => ({ default: m.CompanyDashboard })));
const HRWorkspace = lazy(() => import("./pages/HR").then((m) => ({ default: m.HRWorkspace })));
const EmployeeSelfService = lazy(() => import("./pages/EmployeeSelfService").then((m) => ({ default: m.EmployeeSelfService })));
const SupportDesk = lazy(() => import("./support/SupportDesk").then((m) => ({ default: m.SupportDesk })));
const Messages = lazy(() => import("./pages/Messages").then((m) => ({ default: m.Messages })));
const CandidatePortal = lazy(() => import("./pages/CandidatePortal").then((m) => ({ default: m.CandidatePortal })));
const PlatformAdministration = lazy(() => import("./pages/PlatformAdministration").then((m) => ({ default: m.PlatformAdministration })));
const PlatformSecurity = lazy(() => import("./pages/PlatformModules").then((m) => ({ default: m.PlatformSecurity })));
const PlatformOperations = lazy(() => import("./pages/PlatformModules").then((m) => ({ default: m.PlatformOperations })));
const PlatformPrivacy = lazy(() => import("./pages/PlatformModules").then((m) => ({ default: m.PlatformPrivacy })));
const PlatformWorkflows = lazy(() => import("./pages/PlatformModules").then((m) => ({ default: m.PlatformWorkflows })));
const PlatformUsage = lazy(() => import("./pages/PlatformModules").then((m) => ({ default: m.PlatformUsage })));
const PlatformStorage = lazy(() => import("./pages/PlatformModules").then((m) => ({ default: m.PlatformStorage })));
const PlatformAssessment = lazy(() => import("./pages/PlatformModules").then((m) => ({ default: m.PlatformAssessment })));

const navigation = [
  {
    section: "WORKSPACE",
    items: [
      ["/dashboard", "Overview", LayoutDashboard],
      ["/jobs", "Discover jobs", Search],
      ["/roles", "Job roles", Target],
      ["/applications", "Applications", BriefcaseBusiness],
      ["/messages", "Messages", Mail],
      ["/automation", "Automation", Workflow],
    ],
  },
  {
    section: "YOUR TOOLKIT",
    items: [
      ["/resumes", "Resumes", FileText],
      ["/sources", "Job sources", Globe2],
      ["/contacts", "Contacts", UsersRound],
      ["/emails", "Email outreach", Mail],
      ["/scheduler", "Schedules", CalendarClock],
    ],
  },
  {
    section: "MANAGE",
    items: [
      ["/profile", "My profile", UserRound],
      ["/connections", "Connections", Link2],
      ["/billing", "Billing & Subscription", CreditCard],
      ["/settings", "Settings", Settings2],
    ],
  },
] as const;

const candidateNavigation = [
  ...navigation,
  {
    section: "CANDIDATE JOURNEY",
    items: [
      ["/candidate", "Lifecycle", CheckCircle2],
      ["/candidate/onboarding", "Onboarding", FileCheck2],
      ["/candidate/privacy", "Privacy & sharing", ShieldCheck],
    ] as const,
  },
] as const;

type LoginPortal = "candidate" | "agency" | "company";

const loginPortals: Array<{ id: LoginPortal; label: string; description: string; icon: typeof UserRound }> = [
  { id: "candidate", label: "Candidate portal", description: "Find roles, apply, and manage interviews.", icon: UserRound },
  { id: "agency", label: "Agency portal", description: "Coordinate recruiters, clients, and placements.", icon: BriefcaseBusiness },
  { id: "company", label: "Company portal", description: "Hire, onboard, and run people operations.", icon: Building2 },
];

function Login({ onLogin }: { onLogin: (data: any) => void }) {
  const [selectedPortal, setSelectedPortal] = useState<LoginPortal | null>(null);
  const [register, setRegister] = useState(false);
  const [recovery, setRecovery] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [mfaChallenge, setMfaChallenge] = useState("");
  const [mfaCode, setMfaCode] = useState("");
  const [otpMode, setOtpMode] = useState(false);
  const [otpRequested, setOtpRequested] = useState(false);
  const [otpCode, setOtpCode] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [form, setForm] = useState({ email: "", password: "", name: "", account_type: "candidate" });
  const activePortal = loginPortals.find((portal) => portal.id === selectedPortal) ?? null;
  const selectPortal = (portal: LoginPortal) => {
    setSelectedPortal(portal);
    setRegister(false);
    setRecovery(false);
    setOtpMode(false);
    setOtpRequested(false);
    setMfaChallenge("");
    setMfaCode("");
    setError("");
    setForm((current) => ({ ...current, account_type: portal }));
  };
  const backToPortals = () => {
    setSelectedPortal(null);
    setRegister(false);
    setRecovery(false);
    setOtpMode(false);
    setOtpRequested(false);
    setMfaChallenge("");
    setMfaCode("");
    setError("");
  };
  return (
    <>
    <SEO title="Sign in | Candidora" description="Sign in to your private Candidora workspace." robots="noindex,nofollow,noarchive" canonicalPath="/login" />
    <main className="login-screen">
      <section className="login-story">
        <div className="brand">
          <span className="brand-symbol">
            <Zap size={23} fill="currentColor" />
          </span>
          candidora<span className="brand-dot">.</span>
        </div>
        <div>
          <span className="eyebrow">YOUR NEXT CHAPTER STARTS HERE</span>
          <h1>
            A little more focus.
            <br />A lot more possibility.
          </h1>
          <p>
            Bring your job search together. Find the right opportunities,
            personalize every application, and keep your next move in sight.
          </p>
          <div className="login-pills">
            <span>
              <Target size={16} /> Find your fit
            </span>
            <span>
              <Workflow size={16} /> Build your routine
            </span>
            <span>
              <CheckCircle2 size={16} /> Track every step
            </span>
          </div>
        </div>
        <div className="login-footer">
          Thoughtful automation. You’re always in control.
        </div>
      </section>
      <section className="login-form">
        <div className="login-form-inner">
          <div className="small-icon">
            {activePortal ? (() => { const Icon = activePortal.icon; return <Icon size={25} />; })() : <BriefcaseBusiness size={25} />}
          </div>
          {selectedPortal && <button type="button" className="login-back" onClick={backToPortals}><ArrowLeft size={15} /> Choose another portal</button>}
          <h2>{!selectedPortal ? "Choose your portal." : recovery ? "Get back in." : register ? `Create your ${activePortal?.label.replace(" portal", "").toLowerCase()} workspace.` : `Sign in to your ${activePortal?.label.replace(" portal", "").toLowerCase()} workspace.`}</h2>
          <p className="muted">
            {!selectedPortal
              ? "Start by choosing the workspace that matches how you use Candidora."
              : recovery
              ? "We’ll send a short-lived password recovery link if the account exists."
              : register
              ? selectedPortal === "candidate" ? "Create your candidate workspace to apply, prepare, and follow every interview." : "Create your workspace and continue with your team."
              : activePortal?.description}
          </p>
          {!selectedPortal ? (
            <div className="login-portal-picker" aria-label="Available portals">
              {loginPortals.map((portal) => { const Icon = portal.icon; return <button key={portal.id} type="button" className="login-portal-button" onClick={() => selectPortal(portal.id)}><span className="login-portal-icon"><Icon size={17} /></span><span><strong>{portal.label}</strong><small>{portal.description}</small></span><ArrowUpRight size={16} /></button>; })}
            </div>
          ) : (
          <>
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              setBusy(true);
              setError("");
              try {
                const result = recovery
                  ? await send("/auth/password/recovery", { email: form.email })
                  : otpMode
                  ? await send(otpRequested ? "/auth/otp/sign-in" : "/auth/otp/request", otpRequested ? { email: form.email, code: otpCode } : { email: form.email })
                  : await send(
                      mfaChallenge ? "/auth/mfa/verify" : "/auth/" + (register ? "register" : "login"),
                      mfaChallenge ? { challenge: mfaChallenge, code: mfaCode } : register ? form : { email: form.email, password: form.password },
                    );
                if (recovery) {
                  setError(result.message || "Check your email for recovery instructions.");
                  return;
                }
                if (otpMode && !otpRequested) {
                  setOtpRequested(true);
                  setError(result.message || "Check your local notifications for the sign-in code.");
                  return;
                }
                if (result.mfa_required) {
                  setMfaChallenge(result.challenge);
                  return;
                }
                onLogin(result);
              } catch (err) {
                setError((err as Error).message);
              } finally {
                setBusy(false);
              }
            }}
          >
            {register && !recovery && (
              <>
                <Field label="Full name">
                  <input
                    autoComplete="name"
                    required
                    minLength={2}
                    value={form.name}
                    onChange={(e) => setForm({ ...form, name: e.target.value })}
                  />
                </Field>
                <Field label="I am joining as">
                  <select
                    value={form.account_type}
                    onChange={(e) => setForm({ ...form, account_type: e.target.value })}
                  >
                    <option value="candidate">Candidate — register and apply for jobs</option>
                    <option value="agency">Agency administrator — manage agency recruitment</option>
                    <option value="company">Company administrator — manage HR and employees</option>
                  </select>
                </Field>
              </>
            )}
            <Field label="Email address">
              <input
                type="email"
                autoComplete="email"
                required
                placeholder="you@example.com"
                value={form.email}
                onChange={(e) => setForm({ ...form, email: e.target.value })}
              />
            </Field>
            {!register && !recovery && mfaChallenge && <Field label="Authenticator code" hint="Enter the 6-digit code from your authenticator app."><input inputMode="numeric" pattern="[0-9]{6}" autoComplete="one-time-code" required value={mfaCode} onChange={(e) => setMfaCode(e.target.value)} /></Field>}
            {otpMode && otpRequested && <Field label="ESS sign-in code" hint="Use the code delivered in your local notifications."><input inputMode="numeric" pattern="[0-9]{6}" autoComplete="one-time-code" required value={otpCode} onChange={(e) => setOtpCode(e.target.value)} /></Field>}
            {!recovery && !otpMode && <Field
              label="Password"
              hint={register ? "At least 10 characters." : undefined}
            >
              <div className="login-password-field">
                <input
                  type={showPassword ? "text" : "password"}
                  aria-label="Password"
                  autoComplete={register ? "new-password" : "current-password"}
                  required
                  minLength={10}
                  maxLength={128}
                  value={form.password}
                  onChange={(e) => setForm({ ...form, password: e.target.value })}
                />
                <button type="button" className="login-password-toggle" aria-label={showPassword ? "Hide password" : "Show password"} title={showPassword ? "Hide password" : "Show password"} onClick={() => setShowPassword((visible) => !visible)}>{showPassword ? <EyeOff size={17} /> : <Eye size={17} />}</button>
              </div>
            </Field>}
            {error && (
              <p className="form-error" role="alert">
                {error}
              </p>
            )}
            <Button type="submit" busy={busy} className="full-width">
              {recovery ? "Email recovery link" : register ? "Create workspace" : otpMode && !otpRequested ? "Send ESS code" : otpMode ? "Sign in with ESS code" : "Sign in"}
              <ArrowUpRight size={17} />
            </Button>
          </form>
          {!recovery && !register && <><button className="text-button" onClick={() => { setRecovery(true); setError(""); }}>Forgot password?</button><button className="text-button" onClick={() => { setOtpMode(!otpMode); setOtpRequested(false); setError(""); }}>{otpMode ? "Use password instead" : "Sign in with ESS code"}</button></>}
          <p className="auth-switch">
            {recovery ? "Remembered your password?" : register ? "Already have an account?" : "New here?"}{" "}
            <button
              onClick={() => {
                setRecovery(false);
                setRegister(recovery ? false : !register);
                setError("");
              }}
            >
              {register ? "Sign in" : "Create an account"}
            </button>
          </p>
          </>
          )}
          <div className="login-trust">
            <ShieldCheck size={16} /> Your credentials and resumes are
            encrypted.
          </div>
        </div>
      </section>
    </main>
    </>
  );
}

function ResetPassword({ onComplete }: { onComplete: () => void }) {
  const [password, setPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const token = new URLSearchParams(window.location.search).get("token") || "";
  return <><SEO title="Reset password | Candidora" description="Reset your private Candidora workspace password." robots="noindex,nofollow,noarchive" canonicalPath="/reset-password" /><main className="login-screen"><section className="login-story"><div className="brand"><span className="brand-symbol"><Zap size={23} fill="currentColor" /></span>candidora<span className="brand-dot">.</span></div><div><span className="eyebrow">A FRESH START</span><h1>Choose a new password.</h1><p>Secure your workspace, then sign in with the new password.</p></div></section><section className="login-form"><div className="login-form-inner"><div className="small-icon"><ShieldCheck size={25} /></div><h2>Reset password</h2><p className="muted">Use at least 10 characters.</p><form onSubmit={async (event) => { event.preventDefault(); setMessage(""); if (!token || password !== confirmation) { setMessage("The recovery link is invalid or the passwords do not match."); return; } setBusy(true); try { await send("/auth/password/recovery/reset", { token, new_password: password }); setMessage("Password updated. You can sign in now."); setTimeout(onComplete, 700); } catch (error) { setMessage((error as Error).message); } finally { setBusy(false); } }}><Field label="New password"><input type="password" autoComplete="new-password" minLength={10} required value={password} onChange={(event) => setPassword(event.target.value)} /></Field><Field label="Confirm password"><input type="password" autoComplete="new-password" minLength={10} required value={confirmation} onChange={(event) => setConfirmation(event.target.value)} /></Field>{message && <p className="form-error" role="alert">{message}</p>}<Button type="submit" busy={busy} className="full-width">Update password <ArrowUpRight size={17} /></Button></form><button className="text-button" onClick={onComplete}>Back to sign in</button></div></section></main></>;
}

export function VerifyEmail({ onComplete, signedIn = false }: { onComplete: () => void; signedIn?: boolean }) {
  const [message, setMessage] = useState("Confirming your email…");
  const confirmedToken = useRef<string | null>(null);
  useEffect(() => {
    const token = new URLSearchParams(window.location.search).get("token") || "";
    if (confirmedToken.current === token) return;
    confirmedToken.current = token;
    if (!token) {
      setMessage("Verification link is invalid or missing.");
      return;
    }
    send("/auth/email-verification/confirm", { token }, "POST")
      .then(() => setMessage(signedIn ? "Email verified. You can return to your workspace." : "Email verified. You can sign in now."))
      .catch((error) => setMessage((error as Error).message));
  }, [signedIn]);
  return <><SEO title="Verify email | Candidora" description="Verify your Candidora account email." robots="noindex,nofollow,noarchive" canonicalPath="/verify-email" /><main className="login-screen"><section className="login-story"><div className="brand"><span className="brand-symbol"><Zap size={23} fill="currentColor" /></span>candidora<span className="brand-dot">.</span></div><div><span className="eyebrow">ACCOUNT SECURITY</span><h1>One less thing to worry about.</h1><p>Confirming your email helps protect account recovery.</p></div></section><section className="login-form"><div className="login-form-inner"><div className="small-icon"><ShieldCheck size={25} /></div><h2>Email verification</h2><p className="muted" role="status">{message}</p><Button className="full-width" onClick={onComplete}>{signedIn ? "Continue to workspace" : "Continue to sign in"} <ArrowUpRight size={17} /></Button></div></section></main></>;
}

function CommandPalette({ onClose, user }: { onClose: () => void; user: User }) {
  const navigate = useNavigate();
  const location = useLocation();
  const [query, setQuery] = useState("");
  const [activeIndex, setActiveIndex] = useState(0);

  const baseItems = [
    { label: "Overview", hint: "Dashboard", path: "/dashboard", icon: LayoutDashboard },
    { label: "Discover jobs", hint: "Search opportunities", path: "/jobs", icon: Search },
    { label: "Applications", hint: "Review your pipeline", path: "/applications", icon: BriefcaseBusiness },
    { label: "Job roles", hint: "Tune your searches", path: "/roles", icon: Target },
    { label: "Automation", hint: "Run history and schedules", path: "/automation", icon: Workflow },
    { label: "Notifications", hint: "See what needs attention", path: "/notifications", icon: Bell },
    { label: "Profile", hint: "Keep your story current", path: "/profile", icon: UserRound },
  ];

  const adminItems = [
    { label: "User Management", hint: "Manage users and roles", path: "/admin/users", icon: UsersRound },
    { label: "Organizations", hint: "Manage organizations", path: "/admin/organizations", icon: Building2 },
    { label: "Agencies", hint: "Manage agencies", path: "/admin/agencies", icon: BriefcaseBusiness },
    { label: "Audit Logs", hint: "View system audit logs", path: "/admin/audit-logs", icon: FileText },
    { label: "CRM Leads", hint: "Manage website enquiries", path: "/admin/leads", icon: UsersRound },
  ];
  const systemHealthItem = { label: "System Health", hint: "Monitor system health", path: "/system-health", icon: Activity };

  const agencyItems = [
    { label: "Agency Workspace", hint: "Agency dashboard", path: "/agency", icon: Building2 },
    { label: "Agency Jobs", hint: "Manage agency jobs", path: "/agency/jobs", icon: BriefcaseBusiness },
    { label: "Agency Applications", hint: "Review applications", path: "/agency/applications", icon: UsersRound },
  ];

  const employeeItems = [
    { label: "My employee workspace", hint: "Employee self-service", path: "/people/self-service", icon: UsersRound },
    { label: "Notifications", hint: "See what needs attention", path: "/notifications", icon: Bell },
    { label: "Profile", hint: "Keep your details current", path: "/profile", icon: UserRound },
  ];

  const isSuperAdminUser = isSuperAdmin(user);
  const isAdminUser = isAdmin(user);
  const isAgency = !isAdminUser && isAgencyUser(user);
  const isEmployeeAccount = hasRole(user, "employee");

  const roleItems = isEmployeeAccount
    ? employeeItems
    : isAgency
      ? [...agencyItems, ...baseItems.filter((item) => ["/profile", "/notifications"].includes(item.path))]
      : isAdminUser
        ? [
            ...baseItems.filter((item) => ["/dashboard", "/jobs", "/applications", "/profile", "/notifications"].includes(item.path)),
            ...adminItems,
            ...(isSuperAdminUser ? [systemHealthItem] : []),
          ]
        : isPlatformOperator(user)
          ? [{ label: "Platform control center", hint: "Your administration modules", path: "/admin/platform", icon: ShieldCheck }, ...adminItems, systemHealthItem]
          : isCompanyUser(user)
            ? [{ label: "Hiring workspace", hint: "Company hiring", path: "/company", icon: Building2 }, { label: "HR workspace", hint: "People and approvals", path: "/hr", icon: UsersRound }, { label: "My employee workspace", hint: "Self-service", path: "/people/self-service", icon: UserRound }]
            : baseItems;
  const allItems = [...roleItems, { label: "Service catalogue", hint: "Explore available services", path: "/service-catalog", icon: Layers3 }, { label: "Account settings", hint: "Security and preferences", path: "/settings", icon: Settings2 }].filter(item => canOpenWorkspacePath(user, item.path));

  const filtered = allItems.filter((item) =>
    `${item.label} ${item.hint}`.toLowerCase().includes(query.toLowerCase()),
  );
  useEffect(() => setActiveIndex(0), [query]);
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
      if (event.key === "ArrowDown") {
        event.preventDefault();
        setActiveIndex((index) => (filtered.length ? (index + 1) % filtered.length : 0));
      }
      if (event.key === "ArrowUp") {
        event.preventDefault();
        setActiveIndex((index) => (filtered.length ? (index - 1 + filtered.length) % filtered.length : 0));
      }
      if (event.key === "Enter" && filtered[activeIndex]) {
        event.preventDefault();
        navigate(filtered[activeIndex].path);
        onClose();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [activeIndex, filtered, navigate, onClose]);
  useEffect(() => {
    document.body.classList.add("modal-open");
    return () => document.body.classList.remove("modal-open");
  }, []);
  return (
    <div className="command-backdrop" role="presentation" onMouseDown={onClose}>
      <section
        className="command-palette"
        role="dialog"
        aria-modal="true"
        aria-label="Command palette"
        onMouseDown={(event) => event.stopPropagation()}
      >
        <div className="command-search">
          <Command size={18} />
          <input
            autoFocus
            aria-label="Search commands"
            placeholder="Jump to a page or action…"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
          <kbd>ESC</kbd>
        </div>
        <div className="command-list">
          {filtered.length ? (
            filtered.map(({ label, hint, path, icon: Icon }, index) => (
              <button
                className={`command-item ${location.pathname === path ? "current" : ""} ${activeIndex === index ? "active" : ""}`}
                key={path}
                onMouseEnter={() => setActiveIndex(index)}
                onClick={() => {
                  navigate(path);
                  onClose();
                }}
              >
                <span className="command-icon"><Icon size={17} /></span>
                <span><strong>{label}</strong><small>{hint}</small></span>
                <ArrowRight size={15} className="muted" />
              </button>
            ))
          ) : (
            <div className="command-empty">No matching destination. Try “jobs”, “roles”, or “applications”.</div>
          )}
        </div>
        <div className="command-footer"><span><kbd>↑↓</kbd> Navigate</span><span><kbd>↵</kbd> Open</span><span><kbd>ESC</kbd> Close</span></div>
      </section>
    </div>
  );
}

import { hasRole, isSuperAdmin, isAdmin, isCompanyUser, isAgencyUser } from "./api";

type BeforeInstallPromptEvent = Event & {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
};

function RoleGate({ user, allowed, children }: { user: User; allowed: Array<"super_admin" | "admin" | "platform_operations_admin" | "security_admin" | "billing_admin" | "support_admin" | "assessment_admin" | "company_user" | "company_admin" | "hr_admin" | "manager" | "employee" | "agency_user" | "agency_admin" | "agency_recruiter" | "candidate">; children: ReactNode }) {
  const hasAccess = allowed.some(r => {
    if (r === "super_admin") return isSuperAdmin(user);
    if (r === "admin") return isAdmin(user);
    if (r === "company_user") return isCompanyUser(user);
    if (r === "manager") return hasRole(user, "manager");
    if (r === "agency_user") return isAgencyUser(user);
    if (r === "candidate") return user.account_type === "candidate" || hasRole(user, "candidate");
    return hasRole(user, r);
  });
  if (!hasAccess) {
    if (hasRole(user, "employee")) return <Navigate to="/people/self-service" replace />;
    if (isAgencyUser(user)) return <Navigate to="/agency" replace />;
    if (isAdmin(user)) return <Navigate to="/admin" replace />;
    if (hasRole(user, "assessment_admin")) return <Navigate to="/admin/platform" replace />;
    return <Navigate to={workspacePath(user)} replace />;
  }
  return <>{children}</>;
}

function PermissionGate({ user, path, children }: { user: User; path: string; children: ReactNode }) {
  if (!canOpenWorkspacePath(user, path)) return <section className="panel" role="status"><h1>Access unavailable</h1><p>Your role does not have access to this workspace.</p><NavLink to={workspacePath(user)}>Return to your workspace</NavLink></section>;
  return <>{children}</>;
}

class AppErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return (
      <>
        <SEO title="Temporary error | Candidora" description="Candidora could not render this page." robots="noindex,nofollow,noarchive" canonicalPath="/" />
        <div className="app-loading" role="alert">
          <h1>We hit a temporary problem</h1>
          <p>Reload this workspace to continue. Your saved data is still protected.</p>
          <button className="button primary" onClick={() => window.location.reload()}>Reload workspace</button>
        </div>
      </>
    );
  }
}

export default function App() {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const [mobile, setMobile] = useState(false);
  const [dark, setDark] = useState(
    localStorage.getItem("jobagent-theme") === "dark",
  );
  const [toast, setToast] = useState<{ text: string; error: boolean } | null>(
    null,
  );
  const [search, setSearch] = useState("");
  const [commandOpen, setCommandOpen] = useState(false);
  const [installPrompt, setInstallPrompt] = useState<BeforeInstallPromptEvent | null>(null);
  const location = useLocation();
  const navigate = useNavigate();
  const login = (data: { user: User; csrf: string }) => {
    setCsrf(data.csrf);
    setUser(data.user);
  };
  const refreshUser = () => {
    api("/auth/me")
      .then(login)
      .catch(() => setUser(null))
      .finally(() => setLoading(false));
  };
  useEffect(refreshUser, []);
  useEffect(() => {
    const onExpired = () => {
      setCsrf("");
      setUser(null);
      navigate("/", { replace: true });
    };
    window.addEventListener("jobagent:session-expired", onExpired);
    return () => window.removeEventListener("jobagent:session-expired", onExpired);
  }, [navigate]);
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    localStorage.setItem("jobagent-theme", dark ? "dark" : "light");
  }, [dark]);
  useEffect(() => {
    setMobile(false);
  }, [location.pathname]);
  useEffect(() => {
    if (toast) {
      const timer = setTimeout(() => setToast(null), 5000);
      return () => clearTimeout(timer);
    }
  }, [toast]);
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setCommandOpen((open) => !open);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);
  useEffect(() => {
    const onBeforeInstall = (event: Event) => {
      event.preventDefault();
      setInstallPrompt(event as BeforeInstallPromptEvent);
    };
    window.addEventListener("beforeinstallprompt", onBeforeInstall);
    return () => window.removeEventListener("beforeinstallprompt", onBeforeInstall);
  }, []);
  const marketingPage = isMarketingPath(location.pathname)
    ? marketingPathToKey[location.pathname]
    : null;
  const publicJobPath = location.pathname.startsWith("/jobs/");
  const publicJobRef = location.pathname.slice("/jobs/".length);
  const isLegacyJobId = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(publicJobRef);
  if (marketingPage) return <AppErrorBoundary><MarketingSite page={marketingPage} /></AppErrorBoundary>;
  if (publicJobPath && !isLegacyJobId) return <AppErrorBoundary><PublicJobDetail /></AppErrorBoundary>;
  if (loading)
    return (
      <div className="app-loading">
        <span className="brand-symbol">
          <Zap size={24} />
        </span>
        <p>Opening your workspace…</p>
      </div>
    );
  if (location.pathname === "/verify-email")
    return <VerifyEmail signedIn={Boolean(user)} onComplete={() => navigate(user ? workspacePath(user) : "/")} />;
  if (!user && location.pathname === "/reset-password")
    return <ResetPassword onComplete={() => navigate("/")} />;
  if (!user && location.pathname === "/jobs") return <PublicJobs />;
  if (!user && publicJobPath) return <PublicJobDetail />;
  const knownPrivatePath = [
    "/login", "/reset-password", "/verify-email", "/dashboard", "/candidate", "/roles", "/applications",
    "/messages", "/profile", "/resumes", "/sources", "/connections", "/billing", "/contacts", "/emails",
    "/email-templates", "/answer-bank", "/scheduler", "/automation", "/companies", "/notifications", "/agency",
    "/company", "/hr", "/people", "/settings", "/admin", "/system-health", "/service-catalog", "/support",
  ].some((prefix) => location.pathname === prefix || location.pathname.startsWith(prefix + "/"));
  if (!user && !knownPrivatePath) return <PublicNotFound />;
  if (!user)
    return (
      <Login
        onLogin={(data) => {
          login(data);
          navigate(workspacePath(data.user));
        }}
      />
    );
  const isSuperAdminUser = isSuperAdmin(user);
  const isAdminUser = isAdmin(user);
  const isPlatformAdminUser = isPlatformOperator(user);
  const isCompany = isCompanyUser(user);
  const isAgency = isAgencyUser(user);
  const isEmployeeAccount = hasRole(user, "employee");
  const isManager = hasRole(user, "manager");

  const roleNavigation = isSuperAdminUser
    ? [
        { section: "PLATFORM", items: [["/admin", "Super Admin", ShieldCheck], ["/system-health", "System health", Activity]] as const },
        { section: "ADMIN", items: [["/admin/users", "User Management", UsersRound], ["/admin/organizations", "Organizations", Building2], ["/admin/agencies", "Agencies", BriefcaseBusiness], ["/admin/leads", "CRM Leads", UsersRound], ["/admin/audit-logs", "Audit Logs", FileText]] as const },
      ]
    : isAdminUser
    ? [
        { section: "ADMIN", items: [["/admin/users", "User Management", UsersRound], ["/admin/organizations", "Organizations", Building2], ["/admin/agencies", "Agencies", BriefcaseBusiness], ["/admin/leads", "CRM Leads", UsersRound], ["/admin/audit-logs", "Audit Logs", FileText]] as const },
        { section: "WORKSPACE", items: [["/dashboard", "Overview", LayoutDashboard], ["/jobs", "Discover jobs", Search], ["/applications", "Applications", BriefcaseBusiness]] as const },
      ]
    : isPlatformAdminUser
    ? [{ section: "PLATFORM", items: [["/admin/platform", "Platform control center", ShieldCheck], ["/admin/platform/assessment", "Assessment content", BookOpen], ["/system-health", "System health", Activity]] as const }, { section: "ADMIN", items: [["/admin/users", "User Management", UsersRound], ["/admin/leads", "CRM Leads", UsersRound], ["/admin/audit-logs", "Audit Logs", FileText]] as const }]
    : isAgency
    ? [
        { section: "AGENCY", items: [["/agency", "Agency workspace", Building2], ["/agency/jobs", "Jobs", BriefcaseBusiness], ["/agency/applications", "Applications", UsersRound]] as const },
        { section: "ACCOUNT", items: [["/billing", "Subscription & invoices", FileText], ["/notifications", "Notifications", Bell], ["/settings", "Settings", Settings2]] as const },
      ]
    : isEmployeeAccount
    ? [{ section: "EMPLOYEE", items: [["/people/self-service", "My employee workspace", UsersRound], ["/profile", "My profile", UserRound], ["/notifications", "Notifications", Bell]] as const }, { section: "CANDIDATE JOURNEY", items: [["/candidate", "Candidate history", CheckCircle2], ["/candidate/privacy", "Privacy & sharing", ShieldCheck]] as const }]
    : isManager
    ? [{ section: "TEAM", items: [["/hr", "Team approvals", UsersRound], ["/people/self-service", "My employee workspace", UserRound], ["/notifications", "Notifications", Bell], ["/settings", "Settings", Settings2]] as const }]
    : isCompany
    ? [{ section: "COMPANY", items: [["/company", "Hiring workspace", Building2], ["/company/jobs", "Job postings", BriefcaseBusiness], ["/company/applications", "Applications", UsersRound], ["/hr", "HR command center", UsersRound]] as const }, ...navigation]
    : hasRole(user, "employee") ? [...candidateNavigation, { section: "EMPLOYEE", items: [["/people/self-service", "Onboarding workspace", UsersRound]] as const }] : candidateNavigation;

  const visibleNavigation = [...roleNavigation, { section: "SUPPORT", items: [["/support", "My support tickets", Mail], ["/admin/support", "Support queue", UsersRound]] as const }, { section: "SERVICES", items: [["/service-catalog", "Service catalogue", Layers3]] as const }].map(group => ({ ...group, items: group.items.filter(([path]) => canOpenWorkspacePath(user, path)) })).filter(group => group.items.length);
  const allNav = visibleNavigation.flatMap((group) => [...group.items]);
  const title = allNav.reduce(
    (current, [path, name]) =>
      (location.pathname === path || location.pathname.startsWith(path + "/")) &&
      path.length > current.path.length
        ? { path, name }
        : current,
    { path: "", name: "Workspace" },
  ).name;
  return (
    <>
      <SEO {...privateSeo(location.pathname)} />
    <WebSocketProvider>
      <AppContext.Provider
        value={{
          user,
          toast: (text, error = false) => setToast({ text, error }),
          refreshUser,
        }}
      >
        <div className="app-shell">
          <a className="skip-link" href="#main-content">
            Skip to main content
          </a>
          {mobile && (
            <button
              aria-label="Close menu"
              className="sidebar-scrim"
              onClick={() => setMobile(false)}
            />
          )}
          <aside className={`sidebar ${mobile ? "open" : ""}`}>
          <NavLink to={workspacePath(user)} className="brand">
            <span className="brand-symbol">
              <Zap size={21} fill="currentColor" />
            </span>
            candidora<span className="brand-dot">.</span>
          </NavLink>
          <div className="workspace-picker">
            <span className="workspace-avatar">{user.name.charAt(0)}</span>
            <div>
              <strong>{isPlatformAdminUser ? "Platform administration" : isAgency ? "Agency workspace" : isCompany ? "Company workspace" : isEmployeeAccount ? "Employee workspace" : "Candidate workspace"}</strong>
              <small>{user.name}</small>
            </div>
            <ChevronDown size={14} />
          </div>
          <nav aria-label="Main navigation">
            {visibleNavigation.map((group) => (
              <div className="nav-group" key={group.section}>
                <div className="nav-label">{group.section}</div>
                {group.items.map(([path, name, Icon]) => (
                  <NavLink
                    to={path}
                    key={path}
                    end={path === "/admin"}
                    onClick={() => setMobile(false)}
                    className={({ isActive }) =>
                      "nav-item" + (isActive ? " active" : "")
                    }
                  >
                    <Icon size={18} strokeWidth={1.7} />
                    <span>{name}</span>
                    {path === "/automation" && (
                      <span className="nav-new">AUTO</span>
                    )}
                  </NavLink>
                ))}
              </div>
            ))}
          </nav>
          <div className="sidebar-bottom">
            {!isPlatformAdminUser && !isCompany && !isAgency && !isEmployeeAccount && <div className="sidebar-tip">
              <Sparkles size={18} />
              <strong>A search that works for you.</strong>
              <p>
                Set your roles. Find your rhythm.
                <br />
                Make your next move count.
              </p>
              <NavLink to="/roles">
                Fine-tune your roles <ArrowUpRight size={14} />
              </NavLink>
            </div>}
            {isSuperAdminUser && (
              <NavLink to="/system-health" className="help-link">
                <Activity size={16} /> System health <ArrowUpRight size={14} />
              </NavLink>
            )}
          </div>
        </aside>
        <div className="main-shell">
          <header className="topbar">
            <div className="breadcrumb">
              <button
                aria-label="Open menu"
                className="icon-button mobile-only"
                onClick={() => setMobile(true)}
              >
                <Menu size={20} />
              </button>
              <span>Workspace</span>
              <span>/</span>
              <strong>{title}</strong>
            </div>
            <div className="topbar-actions">
              {installPrompt && (
                <button
                  className="button ghost install-button"
                  onClick={async () => {
                    await installPrompt.prompt();
                    setInstallPrompt(null);
                  }}
                >
                  <Download size={16} /> Install app
                </button>
              )}
              {!isPlatformAdminUser && !isAgency && !isEmployeeAccount && !isManager && <form
                className="global-search"
                onSubmit={(e) => {
                  e.preventDefault();
                  navigate("/jobs?q=" + encodeURIComponent(search));
                }}
              >
                <Search size={16} />
                <input
                  aria-label="Search workspace jobs"
                  placeholder="Search opportunities…"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                />
                <kbd>Ctrl K</kbd>
              </form>}
              <button
                aria-label={
                  dark ? "Switch to light mode" : "Switch to dark mode"
                }
                className="icon-button"
                onClick={() => setDark(!dark)}
              >
                {dark ? <Sun size={19} /> : <Moon size={19} />}
              </button>
              <NavLink
                to="/notifications"
                className="icon-button"
                aria-label="Notifications"
              >
                <Bell size={19} />
              </NavLink>
              <div className="topbar-divider" />
              <NavLink to={isEmployeeAccount || isManager ? "/people/self-service" : isAgency || isPlatformAdminUser ? "/settings" : "/profile"} className="user-avatar" title={user.name}>
                {user.name
                  .split(" ")
                  .map((v) => v[0])
                  .slice(0, 2)
                  .join("")}
              </NavLink>
              <button
                className="icon-button"
                title="Sign out"
                aria-label="Sign out"
                onClick={async () => {
                  try {
                    await send("/auth/logout");
                    setUser(null);
                    setCsrf("");
                  } catch (err) {
                    setToast({ text: (err as Error).message, error: true });
                  }
                }}
              >
                <LogOut size={17} />
              </button>
            </div>
          </header>
          <main id="main-content" className="page-content" tabIndex={-1}>
            <AppErrorBoundary>
            <Suspense
              fallback={
                <div className="app-loading" role="status">
                  <span className="brand-symbol">
                    <Zap size={24} />
                  </span>
                  <p>Loading workspace…</p>
                </div>
              }
            >
              <Routes>
              <Route path="/" element={<Navigate to={workspacePath(user)} replace />} />
              <Route
                path="/login"
                element={<Navigate to={workspacePath(user)} replace />}
              />
              <Route path="/dashboard" element={<RoleGate user={user} allowed={["candidate", "company_user", "admin", "super_admin"]}><Dashboard /></RoleGate>} />
              <Route path="/candidate" element={<RoleGate user={user} allowed={["candidate"]}><CandidatePortal /></RoleGate>} />
              <Route path="/candidate/onboarding" element={<RoleGate user={user} allowed={["candidate"]}><CandidatePortal section="onboarding" /></RoleGate>} />
              <Route path="/candidate/privacy" element={<RoleGate user={user} allowed={["candidate"]}><CandidatePortal section="privacy" /></RoleGate>} />
              <Route path="/roles" element={<RoleGate user={user} allowed={["candidate", "company_user"]}><Roles /></RoleGate>} />
              <Route path="/roles/new" element={<RoleGate user={user} allowed={["candidate", "company_user"]}><RoleEditor /></RoleGate>} />
              <Route path="/roles/:id" element={<RoleGate user={user} allowed={["candidate", "company_user"]}><RoleEditor /></RoleGate>} />
              <Route path="/jobs" element={<RoleGate user={user} allowed={["candidate", "company_user", "agency_user", "admin", "super_admin"]}><Jobs /></RoleGate>} />
              <Route path="/jobs/:id" element={<RoleGate user={user} allowed={["candidate", "company_user", "agency_user", "admin", "super_admin"]}><JobDetail /></RoleGate>} />
              <Route path="/applications" element={<RoleGate user={user} allowed={["candidate", "company_user", "agency_user", "admin", "super_admin"]}><Applications /></RoleGate>} />
              <Route path="/applications/:id" element={<RoleGate user={user} allowed={["candidate", "company_user", "agency_user", "admin", "super_admin"]}><ApplicationDetail /></RoleGate>} />
              <Route path="/messages" element={<RoleGate user={user} allowed={["candidate", "employee", "company_user", "agency_user", "admin", "super_admin"]}><Messages /></RoleGate>} />
              <Route path="/profile" element={<RoleGate user={user} allowed={["candidate", "employee", "company_user", "admin", "super_admin"]}><Profile /></RoleGate>} />
              <Route path="/resumes" element={<RoleGate user={user} allowed={["candidate", "company_user"]}><Resumes /></RoleGate>} />
              <Route path="/sources" element={<RoleGate user={user} allowed={["candidate", "company_user"]}><Sources /></RoleGate>} />
              <Route path="/connections" element={<RoleGate user={user} allowed={["candidate", "company_user"]}><Connections /></RoleGate>} />
              <Route path="/billing" element={<Billing />} />
              <Route path="/service-catalog" element={<ServiceCatalogue />} />
              <Route path="/support" element={<SupportDesk />} />
              <Route path="/support/:ticketId" element={<SupportDesk />} />
              <Route path="/admin/support" element={<PermissionGate user={user} path="/admin/support"><SupportDesk managing /></PermissionGate>} />
              <Route path="/admin/support/:ticketId" element={<PermissionGate user={user} path="/admin/support"><SupportDesk managing /></PermissionGate>} />
              <Route path="/service-catalog/:slug" element={<ServiceCatalogue />} />
              <Route path="/contacts" element={<RoleGate user={user} allowed={["candidate", "company_user", "agency_user", "admin", "super_admin"]}><Contacts /></RoleGate>} />
              <Route path="/emails" element={<RoleGate user={user} allowed={["candidate", "company_user", "agency_user", "admin", "super_admin"]}><Emails /></RoleGate>} />
              <Route path="/email-templates" element={<RoleGate user={user} allowed={["candidate", "company_user", "agency_user", "admin", "super_admin"]}><EmailTemplates /></RoleGate>} />
              <Route path="/answer-bank" element={<RoleGate user={user} allowed={["candidate", "company_user"]}><AnswerBank /></RoleGate>} />
              <Route path="/scheduler" element={<RoleGate user={user} allowed={["candidate", "company_user"]}><Scheduler /></RoleGate>} />
              <Route path="/automation" element={<RoleGate user={user} allowed={["candidate", "company_user"]}><Automation /></RoleGate>} />
              <Route path="/companies" element={<RoleGate user={user} allowed={["company_user", "agency_user", "admin", "super_admin"]}><Companies /></RoleGate>} />
              <Route path="/notifications" element={<Notifications />} />
              <Route path="/agency" element={<RoleGate user={user} allowed={["agency_user", "admin", "super_admin"]}><AgencyDashboard /></RoleGate>} />
              <Route path="/agency/jobs" element={<RoleGate user={user} allowed={["agency_user", "admin", "super_admin"]}><AgencyDashboard defaultTab="jobs" /></RoleGate>} />
              <Route path="/agency/applications" element={<RoleGate user={user} allowed={["agency_user", "admin", "super_admin"]}><AgencyDashboard defaultTab="applications" /></RoleGate>} />
              <Route path="/agency/invitations/:token" element={<RoleGate user={user} allowed={["agency_user", "admin", "super_admin"]}><AgencyInvitation /></RoleGate>} />
              <Route path="/company" element={<RoleGate user={user} allowed={["company_user"]}><CompanyDashboard /></RoleGate>} />
              <Route path="/company/jobs" element={<RoleGate user={user} allowed={["company_user"]}><CompanyDashboard /></RoleGate>} />
              <Route path="/company/applications" element={<RoleGate user={user} allowed={["company_user"]}><CompanyDashboard /></RoleGate>} />
              <Route path="/hr" element={<RoleGate user={user} allowed={["company_user", "manager", "admin", "super_admin"]}><HRWorkspace /></RoleGate>} />
              <Route path="/people/self-service" element={<RoleGate user={user} allowed={["employee", "company_admin", "hr_admin", "manager"]}><EmployeeSelfService /></RoleGate>} />
              <Route
                path="/settings"
                element={<Settings dark={dark} setDark={setDark} />}
              />
              <Route path="/admin" element={<RoleGate user={user} allowed={["super_admin", "admin"]}><Admin /></RoleGate>} />
              <Route path="/admin/users" element={<PermissionGate user={user} path="/admin/users"><Admin /></PermissionGate>} />
              <Route path="/admin/users/:id" element={<PermissionGate user={user} path="/admin/users"><AdminRecordDetails kind="users" /></PermissionGate>} />
              <Route path="/admin/organizations" element={<PermissionGate user={user} path="/admin/organizations"><Admin /></PermissionGate>} />
              <Route path="/admin/organizations/:id" element={<PermissionGate user={user} path="/admin/organizations"><AdminRecordDetails kind="organizations" /></PermissionGate>} />
              <Route path="/admin/agencies" element={<PermissionGate user={user} path="/admin/agencies"><Admin /></PermissionGate>} />
              <Route path="/admin/agencies/:id" element={<PermissionGate user={user} path="/admin/agencies"><AdminRecordDetails kind="agencies" /></PermissionGate>} />
              <Route path="/admin/audit-logs" element={<PermissionGate user={user} path="/admin/audit-logs"><Admin /></PermissionGate>} />
              <Route path="/admin/leads" element={<PermissionGate user={user} path="/admin/leads"><LeadCRM /></PermissionGate>} />
              <Route path="/admin/workflows" element={<PermissionGate user={user} path="/admin/workflows"><Admin /></PermissionGate>} />
              <Route path="/admin/platform" element={<RoleGate user={user} allowed={["super_admin", "admin", "platform_operations_admin", "security_admin", "billing_admin", "support_admin", "assessment_admin"]}><PlatformAdministration /></RoleGate>} />
              <Route path="/admin/platform/security" element={<PermissionGate user={user} path="/admin/platform/security"><PlatformSecurity /></PermissionGate>} />
              <Route path="/admin/platform/operations" element={<PermissionGate user={user} path="/admin/platform/operations"><PlatformOperations /></PermissionGate>} />
              <Route path="/admin/platform/privacy" element={<PermissionGate user={user} path="/admin/platform/privacy"><PlatformPrivacy /></PermissionGate>} />
              <Route path="/admin/platform/workflows" element={<PermissionGate user={user} path="/admin/platform/workflows"><PlatformWorkflows /></PermissionGate>} />
              <Route path="/admin/platform/usage" element={<PermissionGate user={user} path="/admin/platform/usage"><PlatformUsage /></PermissionGate>} />
              <Route path="/admin/platform/storage" element={<PermissionGate user={user} path="/admin/platform/storage"><PlatformStorage /></PermissionGate>} />
              <Route path="/admin/platform/assessment" element={<PermissionGate user={user} path="/admin/platform/assessment"><PlatformAssessment /></PermissionGate>} />
              <Route path="/system-health" element={<PermissionGate user={user} path="/system-health"><Health /></PermissionGate>} />
              <Route
                path="*"
                element={
                  <div className="empty">
                    <CircleHelp size={30} />
                    <h2>Page not found</h2>
                    <NavLink to="/dashboard">Return to overview</NavLink>
                  </div>
                }
              />
              </Routes>
            </Suspense>
            </AppErrorBoundary>
            <footer className="page-footer">
              <span>Built around your next chapter.</span>
              <div>
                {!isPlatformAdminUser && !isCompany && !isAgency && !isEmployeeAccount && <NavLink to="/answer-bank">
                  <BookOpen size={13} /> Answer bank
                </NavLink>}
                {(isCompany || isAgency || isAdminUser) && <NavLink to="/companies">
                  <Building2 size={13} /> Companies
                </NavLink>}
                {isAdmin(user) && (
                  <NavLink to="/admin">
                    <ShieldCheck size={13} /> Admin
                  </NavLink>
                )}
              </div>
            </footer>
          </main>
        </div>
      </div>
      {toast && (
        <div
          className={`toast ${toast.error ? "error" : ""}`}
          role={toast.error ? "alert" : "status"}
        >
          <CheckCircle2 size={19} />
          <span>{toast.text}</span>
          <button
            aria-label="Dismiss notification"
            onClick={() => setToast(null)}
          >
            <X size={16} />
          </button>
        </div>
      )}
      {commandOpen && <CommandPalette onClose={() => setCommandOpen(false)} user={user} />}
    </AppContext.Provider>
    </WebSocketProvider>
    </>
  );
}
