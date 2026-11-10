import { type CSSProperties, useEffect, useMemo, useRef, useState } from "react";
import { Link, useLocation, useParams, useSearchParams } from "react-router-dom";
import {
  ArrowRight,
  ArrowUpRight,
  BriefcaseBusiness,
  Building2,
  CheckCircle2,
  ChevronDown,
  Clock3,
  CircleHelp,
  FileText,
  Mail,
  Menu,
  Search,
  ShieldCheck,
  Sparkles,
  UsersRound,
  Workflow,
  X,
} from "lucide-react";
import { api, date, money } from "../api";
import type { Row } from "../api";
import { getAnalyticsConsent, setAnalyticsConsent, trackMarketingEvent } from "../analytics";
import { contactHref, publicPlatformSurfaces, siteConfig } from "../siteConfig";
import {
  DEFAULT_DESCRIPTION,
  SEO,
  breadcrumbSchema,
  organizationSchema,
  websiteSchema,
  webPageSchema,
} from "../seo";

type MarketingKey =
  | "home"
  | "candidates"
  | "companies"
  | "agencies"
  | "hr"
  | "payroll"
  | "features"
  | "pricing"
  | "about"
  | "contact"
  | "resources"
  | "faq"
  | "privacy"
  | "terms";

const pageMeta: Record<MarketingKey, { title: string; description: string; path: string }> = {
  home: {
    title: "Hiring and career growth, in focus | Candidora",
    description: DEFAULT_DESCRIPTION,
    path: "/",
  },
  candidates: {
    title: "Job search, resumes, and interview preparation | Candidora",
    description: "Organize your job search, improve your resume, prepare for interviews, and keep every application moving.",
    path: "/for-candidates",
  },
  companies: {
    title: "Recruitment management for growing teams | Candidora",
    description: "Bring hiring workflows, candidate review, and employee handoff into one recruitment management platform.",
    path: "/for-companies",
  },
  agencies: {
    title: "Recruitment agency software for candidate pipelines | Candidora",
    description: "Source candidates, manage submissions, coordinate interviews, and keep agency-to-company work traceable.",
    path: "/for-agencies",
  },
  hr: {
    title: "HR and employee management platform | Candidora",
    description: "Give HR teams a clearer way to manage employee records, leave, attendance, onboarding, and everyday workflows.",
    path: "/hr-platform",
  },
  payroll: {
    title: "Payroll and compliance workflows | Candidora",
    description: "Coordinate payroll preparation, statutory workflows, documents, and approvals with privacy-aware controls.",
    path: "/payroll-compliance",
  },
  features: {
    title: "Platform features for hiring and HR | Candidora",
    description: "Explore the candidate, recruitment, agency, HR, payroll, and workflow features available in Candidora.",
    path: "/features",
  },
  pricing: {
    title: "Simple plans for hiring and HR teams | Candidora",
    description: "Choose a Candidora plan that fits your stage, with room for focused job search, recruitment, and HR workflows.",
    path: "/pricing",
  },
  about: {
    title: "About Candidora | A clearer way to move work forward",
    description: "Learn how Candidora brings candidates, companies, agencies, recruiters, and HR teams into one connected platform.",
    path: "/about",
  },
  contact: {
    title: "Contact Candidora | Talk through your workflow",
    description: "Contact Candidora about candidate workspaces, recruitment operations, agency collaboration, or HR platform needs.",
    path: "/contact",
  },
  resources: {
    title: "Resources for better hiring and career decisions | Candidora",
    description: "Practical guidance for job seekers, recruiters, companies, agencies, and HR teams building more consistent workflows.",
    path: "/resources",
  },
  faq: {
    title: "Frequently asked questions | Candidora",
    description: "Find answers about Candidora’s candidate, recruitment, agency, HR, payroll, privacy, and public job workflows.",
    path: "/faq",
  },
  privacy: {
    title: "Privacy | Candidora",
    description: "Understand the privacy principles and data boundaries used across the Candidora platform.",
    path: "/privacy",
  },
  terms: {
    title: "Terms of use | Candidora",
    description: "Review the terms that govern use of the Candidora website and platform.",
    path: "/terms",
  },
};

export const marketingPathToKey: Record<string, MarketingKey> = {
  "/": "home",
  "/for-candidates": "candidates",
  "/for-companies": "companies",
  "/for-agencies": "agencies",
  "/hr-platform": "hr",
  "/payroll-compliance": "payroll",
  "/features": "features",
  "/pricing": "pricing",
  "/about": "about",
  "/contact": "contact",
  "/resources": "resources",
  "/faq": "faq",
  "/privacy": "privacy",
  "/terms": "terms",
};

export function isMarketingPath(pathname: string) {
  return pathname in marketingPathToKey;
}

function Brand() {
  return (
    <Link to="/" className="marketing-brand" aria-label="Candidora home">
      <span className="brand-symbol" aria-hidden="true">C</span>
      candidora<span className="brand-dot">.</span>
    </Link>
  );
}

function MarketingHeader() {
  const [open, setOpen] = useState(false);
  const nav = [
    ["/features", "Platform"],
    ["/for-companies", "Solutions"],
    ["/resources", "Resources"],
  ];
  return (
    <header className="marketing-header">
      <div className="marketing-container marketing-header-inner">
        <Brand />
        <button className="marketing-menu" aria-label={open ? "Close navigation" : "Open navigation"} aria-expanded={open} aria-controls="marketing-navigation" onClick={() => setOpen(!open)}>
          {open ? <X size={20} /> : <Menu size={20} />}
        </button>
        <nav id="marketing-navigation" className={`marketing-nav ${open ? "open" : ""}`} aria-label="Marketing navigation">
          {nav.map(([href, label]) => <Link key={href} to={href} onClick={() => setOpen(false)}>{label}</Link>)}
          <Link to="/jobs" onClick={() => setOpen(false)}>Public jobs</Link>
          <Link className="marketing-nav-cta marketing-nav-cta-primary" to="/features" onClick={() => setOpen(false)}>See the operating model <ArrowUpRight size={15} /></Link>
          <Link className="marketing-nav-cta" to="/contact" onClick={() => setOpen(false)}>Talk to an expert <ArrowUpRight size={15} /></Link>
        </nav>
      </div>
    </header>
  );
}

function MarketingFooter() {
  return (
    <footer className="marketing-footer">
      <div className="marketing-container marketing-footer-grid">
        <div><Brand /><p>Work with more clarity across the next career move, hire, placement, or employee chapter.</p></div>
        <div><strong>Explore</strong><Link to="/for-candidates">For candidates</Link><Link to="/for-companies">For companies</Link><Link to="/for-agencies">For agencies</Link><Link to="/hr-platform">HR platform</Link></div>
        <div><strong>Learn</strong><Link to="/features">Features</Link><Link to="/resources">Resources</Link><Link to="/faq">FAQ</Link><Link to="/jobs">Public jobs</Link></div>
        <div><strong>Company</strong><Link to="/about">About</Link><Link to="/contact">Contact</Link><Link to="/privacy">Privacy</Link><Link to="/terms">Terms</Link></div>
      </div>
      <div className="marketing-container marketing-footer-bottom"><span>© {new Date().getFullYear()} Candidora</span><span>Built for thoughtful, traceable work.</span></div>
    </footer>
  );
}

function MarketingConsentBanner() {
  const [consent, setConsent] = useState<ReturnType<typeof getAnalyticsConsent>>("unset");
  useEffect(() => setConsent(getAnalyticsConsent()), []);
  if (consent !== "unset") return null;
  return (
    <aside className="marketing-consent" aria-label="Analytics consent">
      <div><strong>Help us improve Candidora?</strong><p>Optional, privacy-safe page and conversion events. We never send resumes, payroll, employee records, messages, or application details.</p></div>
      <div className="marketing-consent-actions"><button className="button secondary" onClick={() => { setAnalyticsConsent("denied"); setConsent("denied"); }}>Continue without analytics</button><button className="button primary" onClick={() => { setAnalyticsConsent("granted"); setConsent("granted"); trackMarketingEvent("marketing_page_view", { page: "consent_granted" }); }}>Allow analytics</button></div>
    </aside>
  );
}

function MarketingLayout({ children }: { children: React.ReactNode }) {
  const location = useLocation();
  useEffect(() => { trackMarketingEvent("marketing_page_view", { page: location.pathname }); }, [location.pathname]);
  return <div className="marketing-site"><MarketingHeader /><main>{children}</main><MarketingFooter /><MarketingConsentBanner /></div>;
}

function CTA({ href = "/login", children = "Open a workspace" }: { href?: string; children?: React.ReactNode }) {
  return <Link className="button primary marketing-cta" to={href} onClick={() => trackMarketingEvent(href === "/login" ? "candidate_registration_click" : "cta_click", { target: href })}>{children}<ArrowUpRight size={16} /></Link>;
}

function FeatureGrid({ items }: { items: Array<{ icon: React.ReactNode; title: string; text: string }> }) {
  return <div className="marketing-feature-grid">{items.map((item) => <article className="marketing-card" key={item.title}><span className="marketing-icon">{item.icon}</span><h3>{item.title}</h3><p>{item.text}</p></article>)}</div>;
}

type StoryStageId = "candidate" | "decision" | "employee";

const storyStages: Array<{ id: StoryStageId; eyebrow: string; title: string; detail: string; metric: string }> = [
  { id: "candidate", eyebrow: "01 / DISCOVER", title: "The story starts with a person.", detail: "A candidate profile holds the signal behind the next career move—skills, context, conversations, and consent in one considered view.", metric: "PROFILE READY" },
  { id: "decision", eyebrow: "02 / DECIDE", title: "The right context meets the right team.", detail: "Role requirements, interview notes, approvals, and the next action stay connected so decisions can move without the usual blind spots.", metric: "DECISION TRACEABLE" },
  { id: "employee", eyebrow: "03 / RUN", title: "Then the work keeps moving.", detail: "When the decision becomes a hire, the record carries forward into onboarding, attendance, payroll preparation, and compliance workflows.", metric: "HANDOFF COMPLETE" },
];

const illustrativeEmployeeRecords = [
  { name: "Maya Rao", id: "EMP-024", detail: "Product designer · Bengaluru", status: "Joining workflow · active", modules: ["Onboarding", "Attendance", "Compliance", "Payroll prep"] },
  { name: "Asha Menon", id: "EMP-041", detail: "People operations · Chennai", status: "Probation review · due soon", modules: ["Documents", "Leave balance", "Payroll prep", "Manager review"] },
  { name: "Vikram Shah", id: "EMP-118", detail: "Backend engineer · Pune", status: "Transfer workflow · ready", modules: ["Branch transfer", "Timesheets", "Compliance", "Salary context"] },
  { name: "Nisha Iyer", id: "EMP-203", detail: "Customer success · Hyderabad", status: "Onboarding checklist · 3 left", modules: ["Policy sign-off", "Shift plan", "PF / ESI", "Payroll prep"] },
];

const storyMotionFrames = [
  { p: 0, x: 67, y: 34, scale: 0.68, rotate: -8 },
  { p: 0.14, x: 68, y: 60, scale: 0.94, rotate: -3 },
  { p: 0.36, x: 51, y: 49, scale: 1.03, rotate: 2 },
  { p: 0.63, x: 47, y: 54, scale: 0.95, rotate: -1 },
  { p: 0.84, x: 50, y: 57, scale: 1.02, rotate: 1 },
  { p: 1, x: 50, y: 59, scale: 1.06, rotate: 0 },
];

function interpolateStoryFrame(progress: number) {
  const bounded = Math.min(1, Math.max(0, progress));
  const right = storyMotionFrames.findIndex((frame) => frame.p >= bounded);
  const nextIndex = right <= 0 ? 1 : right;
  const previous = storyMotionFrames[nextIndex - 1];
  const next = storyMotionFrames[nextIndex] ?? storyMotionFrames[storyMotionFrames.length - 1];
  const span = next.p - previous.p || 1;
  const local = Math.min(1, Math.max(0, (bounded - previous.p) / span));
  const ease = local * local * (3 - 2 * local);
  return {
    x: previous.x + (next.x - previous.x) * ease,
    y: previous.y + (next.y - previous.y) * ease,
    scale: previous.scale + (next.scale - previous.scale) * ease,
    rotate: previous.rotate + (next.rotate - previous.rotate) * ease,
  };
}

function CandidoraScrollStory() {
  const trackRef = useRef<HTMLElement | null>(null);
  const [progress, setProgress] = useState(0);
  const [employeeRecordIndex, setEmployeeRecordIndex] = useState(0);
  const reducedMotionRef = useRef(false);
  const frame = interpolateStoryFrame(progress);
  const activeStage: StoryStageId = progress < 0.3 ? "candidate" : progress < 0.67 ? "decision" : "employee";
  const stage = storyStages.find((item) => item.id === activeStage) ?? storyStages[0];
  const employeeRecord = illustrativeEmployeeRecords[employeeRecordIndex] ?? illustrativeEmployeeRecords[0];
  const artifactStyle = {
    "--story-x": `${frame.x}%`,
    "--story-y": `${frame.y}%`,
    "--story-scale": frame.scale,
    "--story-rotate": `${frame.rotate}deg`,
  } as CSSProperties;

  useEffect(() => {
    reducedMotionRef.current = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let raf = 0;
    let smoothed = 0;
    const update = () => {
      const node = trackRef.current;
      if (node) {
        const rect = node.getBoundingClientRect();
        const distance = Math.max(1, node.offsetHeight - window.innerHeight);
        const target = Math.min(1, Math.max(0, -rect.top / distance));
        smoothed = reducedMotionRef.current ? target : smoothed + (target - smoothed) * 0.075;
        setProgress(smoothed);
      }
      raf = window.requestAnimationFrame(update);
    };
    raf = window.requestAnimationFrame(update);
    return () => window.cancelAnimationFrame(raf);
  }, []);

  useEffect(() => {
    setEmployeeRecordIndex(Math.floor(Math.random() * illustrativeEmployeeRecords.length));
  }, []);

  useEffect(() => {
    if (activeStage !== "employee") return undefined;
    const interval = window.setInterval(() => {
      setEmployeeRecordIndex((current) => (current + 1) % illustrativeEmployeeRecords.length);
    }, 3200);
    return () => window.clearInterval(interval);
  }, [activeStage]);

  return (
    <section ref={trackRef} className="candidora-story" aria-labelledby="story-heading">
      <div className={`candidora-story-sticky is-${activeStage}`}>
        <div className="candidora-story-progress" aria-hidden="true"><span style={{ width: `${progress * 100}%` }} /></div>
        <div className="candidora-story-topline marketing-container"><span>THE CANDIDORA METHOD</span><span>SCROLL TO FOLLOW THE WORK <b>{String(Math.round(progress * 100)).padStart(2, "0")}</b></span></div>
        <div className="candidora-story-layout marketing-container">
          <div className="candidora-story-copy" aria-live="polite">
            <span className="candidora-story-eyebrow">{stage.eyebrow}</span>
            <h1 id="story-heading">{stage.title}</h1>
            <p>{stage.detail}</p>
            <div className="candidora-story-metric"><span className="candidora-story-metric-dot" />{stage.metric}</div>
            <div className="candidora-story-actions"><CTA href="/features">Explore the platform</CTA><Link className="candidora-story-link" to="/contact">Talk to an expert <ArrowRight size={15} /></Link></div>
          </div>
          <div className="candidora-story-stage" aria-hidden="true">
            <div className="story-stage-glow" />
            <div className="story-stage-grid" />
            <div className="story-stage-ring story-stage-ring-one" />
            <div className="story-stage-ring story-stage-ring-two" />
            <div className="story-stage-label story-stage-label-top">{activeStage === "candidate" ? "CANDIDORA / PROFILE 01" : activeStage === "decision" ? "CANDIDORA / DECISION 02" : "CANDIDORA / OPERATIONS 03"}</div>
            <div className="story-stage-label story-stage-label-bottom">{activeStage === "candidate" ? "PROFILE / READY" : activeStage === "decision" ? "REVIEW / IN MOTION" : "OPERATIONS / CONNECTED"}</div>
            <div className="story-orbit-chip story-orbit-chip-one"><UsersRound size={15} /><span>human signal</span></div>
            <div className="story-orbit-chip story-orbit-chip-two"><BriefcaseBusiness size={15} /><span>role context</span></div>
            <div className="story-orbit-chip story-orbit-chip-three"><ShieldCheck size={15} /><span>protected flow</span></div>
            <div className="story-artifact" style={artifactStyle}>
              <div className="story-artifact-bar"><span className="story-artifact-brand">C</span><span>{activeStage === "employee" ? "ILLUSTRATIVE RECORD" : "WORKSPACE RECORD"}</span><strong>SYNCED</strong></div>
              {activeStage === "candidate" && <div className="story-record story-record-candidate"><div className="story-record-person"><span className="story-person-mark">MR</span><div><small>CANDIDATE</small><strong>Maya Rao</strong><span>Product designer · Bengaluru</span></div></div><div className="story-record-rule" /><div className="story-record-tags"><span>Portfolio</span><span>Interview ready</span><span>Consent captured</span></div><div className="story-record-footer"><span>Profile completeness</span><b>86%</b></div><div className="story-record-meter"><span /></div></div>}
              {activeStage === "decision" && <div className="story-record story-record-decision"><div className="story-record-title"><small>HIRING DECISION</small><strong>Product designer</strong><span>Interview loop · 3 reviewers</span></div><div className="story-decision-score"><span>ALIGNMENT</span><b>92</b><em>/100</em></div><div className="story-decision-lines"><span><CheckCircle2 size={14} />Skills match</span><span><CheckCircle2 size={14} />Panel feedback</span><span><CheckCircle2 size={14} />Approval route</span></div><div className="story-record-footer"><span>Next action</span><b>Send offer for review</b></div></div>}
              {activeStage === "employee" && <div className="story-record story-record-employee" key={employeeRecord.id}><div className="story-record-title"><small>EMPLOYEE OPERATIONS · SAMPLE</small><strong>{employeeRecord.name} · {employeeRecord.id}</strong><span>{employeeRecord.detail} · {employeeRecord.status}</span></div><div className="story-employee-grid"><span><FileText size={14} />{employeeRecord.modules[0]}</span><span><Clock3 size={14} />{employeeRecord.modules[1]}</span><span><ShieldCheck size={14} />{employeeRecord.modules[2]}</span><span><BriefcaseBusiness size={14} />{employeeRecord.modules[3]}</span></div><div className="story-record-footer"><span>Context carried forward</span><b>{employeeRecord.modules.length} / 4 modules</b></div></div>}
              <div className="story-artifact-foot"><span>LAST UPDATED JUST NOW</span><span>•••</span></div>
            </div>
            <div className="story-stage-shadow" style={{ opacity: 0.16 + progress * 0.42 }} />
          </div>
        </div>
        <div className="candidora-story-bottom marketing-container"><div className="candidora-story-stages" role="list" aria-label="Workforce journey stages">{storyStages.map((item, index) => <div key={item.id} className={item.id === activeStage ? "active" : ""} role="listitem"><span>0{index + 1}</span><strong>{item.id === "candidate" ? "Discover" : item.id === "decision" ? "Decide" : "Run"}</strong></div>)}</div><span className="candidora-story-scroll-note">ONE RECORD · MANY RIGHT MOMENTS</span></div>
      </div>
    </section>
  );
}

function HomePage() {
  const meta = pageMeta.home;
  const platformIcons = [Search, BriefcaseBusiness, UsersRound, Building2, ShieldCheck, Workflow] as const;
  const audienceViews = [
    { id: "candidate", label: "Candidates", kicker: "FOR CANDIDATES", statement: "Keep your next opportunity in view.", detail: "Discover public roles, shape your resume, prepare for interviews, and track the work between applications.", href: "/for-candidates", action: "Explore candidate work" },
    { id: "company", label: "Companies", kicker: "FOR COMPANIES", statement: "Give every hiring decision a place to land.", detail: "Align role context, candidate review, interview coordination, approvals, and the handoff into employee work.", href: "/for-companies", action: "Explore company work" },
    { id: "agency", label: "Agencies", kicker: "FOR AGENCIES", statement: "Move every submission with context.", detail: "Source, submit, coordinate, and keep agency-to-company work traceable from introduction through placement.", href: "/for-agencies", action: "Explore agency work" },
    { id: "hr", label: "HR teams", kicker: "FOR HR TEAMS", statement: "Carry the right context into employee life.", detail: "Connect onboarding, employee self-service, leave, attendance, payroll preparation, and compliance operations.", href: "/hr-platform", action: "Explore HR work" },
  ] as const;
  const [audience, setAudience] = useState<(typeof audienceViews)[number]["id"]>("candidate");
  const activeAudience = audienceViews.find((view) => view.id === audience) ?? audienceViews[0];
  useEffect(() => {
    const root = document.documentElement;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    root.classList.add("motion-ready");
    const revealNodes = Array.from(document.querySelectorAll<HTMLElement>("[data-reveal]"));
    const observer = new IntersectionObserver((entries) => entries.forEach((entry) => {
      if (entry.isIntersecting) observer.unobserve(entry.target);
      entry.target.classList.toggle("is-visible", entry.isIntersecting);
    }), { threshold: 0.14 });
    revealNodes.forEach((node) => observer.observe(node));
    return () => { observer.disconnect(); root.classList.remove("motion-ready"); };
  }, []);
  return <MarketingLayout><SEO {...meta} structuredData={[organizationSchema(), websiteSchema(), webPageSchema({ name: meta.title, description: meta.description, path: meta.path })]} />
    <CandidoraScrollStory />
    <section className="candidora-story-proof marketing-container" data-reveal aria-labelledby="proof-heading">
      <div className="candidora-proof-intro"><span className="editorial-kicker">WHAT STAYS CONNECTED</span><h2 id="proof-heading">A calmer operating rhythm for people work.</h2><p>The details change from team to team. The need for a trustworthy next step does not.</p></div>
      <div className="candidora-proof-grid"><article><span className="candidora-proof-number">01</span><Sparkles size={20} /><h3>Human signal</h3><p>Keep the person, role, decision, and consent visible together.</p></article><article><span className="candidora-proof-number">02</span><Workflow size={20} /><h3>Traceable movement</h3><p>Make ownership, approvals, and next actions easier to pick up.</p></article><article><span className="candidora-proof-number">03</span><ShieldCheck size={20} /><h3>Protected context</h3><p>Carry forward what matters while respecting role-based access.</p></article></div>
    </section>
    <section className="editorial-audience marketing-container" data-reveal aria-labelledby="audience-heading">
      <div className="editorial-audience-intro"><span className="editorial-kicker">CHOOSE YOUR VIEW</span><h2 id="audience-heading">The same system, shaped around your next move.</h2></div>
      <div className="editorial-audience-tabs" role="tablist" aria-label="Choose a Candidora view">{audienceViews.map((view) => <button key={view.id} type="button" role="tab" aria-selected={audience === view.id} className={audience === view.id ? "active" : ""} onClick={() => setAudience(view.id)}>{view.label}<ArrowUpRight size={15} /></button>)}</div>
      <article key={activeAudience.id} className="editorial-audience-panel" role="tabpanel" aria-live="polite"><span>{activeAudience.kicker}</span><h3>{activeAudience.statement}</h3><p>{activeAudience.detail}</p><Link className="text-link" to={activeAudience.href}>{activeAudience.action} <ArrowRight size={15} /></Link></article>
    </section>
    <section className="marketing-platform-readout marketing-container" data-reveal aria-labelledby="platform-readout-heading">
      <div className="marketing-platform-readout-head"><div><span className="editorial-kicker">THE PLATFORM IN VIEW</span><h2 id="platform-readout-heading">One public map of the work behind the workspace.</h2><p>This capability map is shared with the platform feature overview. Private candidates, employees, payroll records, and tenant operations remain inside authenticated workspaces.</p></div><Link className="text-link" to="/features">See every capability <ArrowUpRight size={15} /></Link></div>
      <div className="marketing-platform-readout-grid">{publicPlatformSurfaces.map((surface, index) => { const Icon = platformIcons[index]; return <Link className="marketing-platform-readout-card" to={surface.href} key={surface.id}><div className="marketing-platform-readout-card-top"><span className="marketing-platform-readout-icon"><Icon size={19} /></span><span>{surface.status}</span></div><span className="editorial-kicker">{surface.kicker}</span><h3>{surface.label}</h3><p>{surface.summary}</p><ArrowUpRight className="marketing-platform-readout-arrow" size={17} /></Link>; })}</div>
    </section>
    <section className="editorial-capability-strip" data-reveal aria-label="Candidora capabilities"><div className="marketing-container"><span>RECRUIT</span><ArrowRight aria-hidden="true" /><span>HIRE</span><ArrowRight aria-hidden="true" /><span>AGENCY</span><ArrowRight aria-hidden="true" /><span>HR OPS</span><ArrowRight aria-hidden="true" /><span>PAYROLL</span><ArrowRight aria-hidden="true" /><span>COMPLIANCE</span></div></section>
    <section className="editorial-closing marketing-container" data-reveal><div><span className="editorial-kicker">READY TO CONNECT THE WORK</span><h2>Make the next handoff the best one yet.</h2></div><CTA href="/contact">Talk through your workflow</CTA></section>
  </MarketingLayout>;
}

const rolePages: Record<Exclude<MarketingKey, "home" | "faq" | "privacy" | "terms" | "resources" | "pricing" | "about" | "contact" | "features">, { eyebrow: string; h1: string; intro: string; items: Array<{ title: string; text: string }>; links: Array<[string, string]> }> = {
  candidates: { eyebrow: "FOR CANDIDATES", h1: "A job search you can actually keep in view.", intro: "Candidora gives candidates a focused place to discover roles, build a stronger story, prepare thoughtfully, and track the work between applications.", items: [{ title: "Shape your resume", text: "Keep your resume versions and profile details ready for the opportunities that fit." }, { title: "Prepare with context", text: "Use interview preparation and reusable answers to make each conversation more focused." }, { title: "Track every step", text: "See what is next, what needs evidence, and where an application stands." }, { title: "Move with control", text: "Your workspace stays yours. External applications remain clear and explicit." }], links: [["/jobs", "Browse public jobs"], ["/features", "Explore candidate features"]] },
  companies: { eyebrow: "FOR COMPANIES", h1: "Recruitment workflows that keep the whole team aligned.", intro: "Give hiring teams a shared view of roles, candidates, decisions, and handoffs without losing the detail that makes a process trustworthy.", items: [{ title: "Define better roles", text: "Keep responsibilities, qualifications, skills, and approval context together." }, { title: "Review candidates", text: "Create consistent stages for review, interview coordination, and decisions." }, { title: "Collaborate safely", text: "Keep private candidate and employee information inside permissioned workspaces." }, { title: "Handoff with context", text: "Connect a successful hire to the HR workflows that follow." }], links: [["/hr-platform", "See the HR platform"], ["/contact", "Talk with our team"]] },
  agencies: { eyebrow: "FOR AGENCIES & RECRUITERS", h1: "Keep candidate pipelines moving from source to placement.", intro: "Coordinate the work between candidate sourcing and company hiring teams with a pipeline designed for traceability and clear handoffs.", items: [{ title: "Source with structure", text: "Organize candidate records and role context before making a submission." }, { title: "Submit with confidence", text: "Keep company collaboration, permissions, and candidate consent in the right place." }, { title: "Coordinate the next step", text: "Manage interviews, recruiter decisions, and follow-up without losing the thread." }, { title: "See the full journey", text: "Understand progress from candidate introduction through placement and handoff." }], links: [["/for-companies", "See company workflows"], ["/contact", "Discuss agency needs"]] },
  hr: { eyebrow: "HR & EMPLOYEE MANAGEMENT", h1: "Extend hiring into a better employee experience.", intro: "Once a candidate becomes an employee, the work continues. Candidora gives HR teams a connected place for onboarding, employee self-service, and everyday people operations.", items: [{ title: "Start with a clean handoff", text: "Carry forward the right hiring and offer context without exposing unrelated candidate data." }, { title: "Support self-service", text: "Give employees clear access to their own tasks, documents, leave, and updates." }, { title: "Manage the rhythm", text: "Coordinate attendance, leave, forms, and employee changes in one workspace." }, { title: "Keep controls visible", text: "Use role-based access and auditable actions for sensitive HR workflows." }], links: [["/payroll-compliance", "Explore payroll and compliance"], ["/contact", "Talk with HR specialists"]] },
  payroll: { eyebrow: "PAYROLL & COMPLIANCE", h1: "Payroll work with fewer loose ends.", intro: "Coordinate payroll preparation and statutory workflows with the approvals, documents, and access boundaries your team needs to work responsibly.", items: [{ title: "Prepare with context", text: "Bring employee and payroll inputs into a consistent workflow for review." }, { title: "Keep evidence close", text: "Make approvals, adjustments, and supporting documents easier to find." }, { title: "Respect sensitive data", text: "Payroll and employee information stays in authenticated, permissioned areas." }, { title: "Build repeatable operations", text: "Create a dependable rhythm for recurring payroll and compliance work." }], links: [["/hr-platform", "See HR workflows"], ["/contact", "Discuss your requirements"]] },
};

function RolePage({ kind }: { kind: keyof typeof rolePages }) {
  const meta = pageMeta[kind];
  const content = rolePages[kind];
  return <MarketingLayout><SEO {...meta} structuredData={[webPageSchema({ name: meta.title, description: meta.description, path: meta.path }), { "@context": "https://schema.org", "@type": "Service", name: meta.title, description: meta.description, provider: { "@type": "Organization", name: "Candidora" } }]} />
    <section className="marketing-container marketing-inner-hero"><span className="eyebrow">{content.eyebrow}</span><h1>{content.h1}</h1><p>{content.intro}</p><div className="marketing-actions"><CTA>Open a workspace</CTA><Link className="text-link" to={content.links[0][0]}>{content.links[0][1]} <ArrowRight size={15} /></Link></div></section>
    <section className="marketing-container marketing-section"><FeatureGrid items={content.items.map((item, index) => ({ ...item, icon: [<Sparkles />, <Workflow />, <ShieldCheck />, <CheckCircle2 />][index] }))} /></section>
    <section className="marketing-container marketing-link-panel"><h2>Keep exploring</h2><div>{content.links.map(([href, label]) => <Link className="marketing-card-link" key={href} to={href}>{label}<ArrowUpRight size={15} /></Link>)}</div></section>
  </MarketingLayout>;
}

function FeaturesPage() {
  const meta = pageMeta.features;
  const platformIcons = [Search, BriefcaseBusiness, UsersRound, Building2, ShieldCheck, Workflow] as const;
  return <MarketingLayout><SEO {...meta} structuredData={webPageSchema({ name: meta.title, description: meta.description, path: meta.path })} /><section className="marketing-container marketing-inner-hero"><span className="eyebrow">THE CANDIDORA PLATFORM</span><h1>One connected system for the work around hiring.</h1><p>Use only what you need now, then add the next workflow when the work calls for it.</p><CTA>Open a workspace</CTA></section><section className="marketing-container marketing-section"><FeatureGrid items={publicPlatformSurfaces.map((surface, index) => ({ icon: (() => { const Icon = platformIcons[index]; return <Icon />; })(), title: surface.label, text: surface.summary }))} /></section></MarketingLayout>;
}

function PricingPage() {
  const meta = pageMeta.pricing;
  useEffect(() => { trackMarketingEvent("pricing_view", { page: "/pricing" }); }, []);
  const plans = [{ name: "Candidate", description: "For an organized individual job search.", items: ["Job discovery", "Resume and profile workspace", "Application tracking", "Interview preparation"] }, { name: "Team", description: "For companies and recruiting teams building a repeatable process.", items: ["Recruitment workflow", "Candidate collaboration", "Approval and review context", "Employee handoff"] }, { name: "Operations", description: "For agencies and HR teams coordinating more of the journey.", items: ["Agency pipelines", "HR and employee workflows", "Payroll and compliance operations", "Role-based controls"] }];
  return <MarketingLayout><SEO {...meta} structuredData={webPageSchema({ name: meta.title, description: meta.description, path: meta.path })} /><section className="marketing-container marketing-inner-hero"><span className="eyebrow">PLANS THAT FOLLOW THE WORK</span><h1>Start focused. Grow into the workflows you need.</h1><p>Plans and availability depend on your workflow, team size, and rollout needs. Contact us for current details and a useful conversation.</p><CTA href="/contact">Talk about your plan</CTA></section><section className="marketing-container pricing-grid">{plans.map((plan) => <article className="pricing-card" key={plan.name}><span className="marketing-icon"><CheckCircle2 /></span><h2>{plan.name}</h2><p>{plan.description}</p><ul>{plan.items.map((item) => <li key={item}><CheckCircle2 size={15} />{item}</li>)}</ul><Link to="/contact">Discuss this workflow <ArrowRight size={15} /></Link></article>)}</section></MarketingLayout>;
}

function AboutPage() {
  const meta = pageMeta.about;
  return <MarketingLayout><SEO {...meta} structuredData={webPageSchema({ name: meta.title, description: meta.description, path: meta.path, type: "AboutPage" })} /><section className="marketing-container marketing-inner-hero"><span className="eyebrow">ABOUT CANDIDORA</span><h1>Good work gets easier when the next step is visible.</h1><p>Candidora is built around a simple idea: job search, hiring, agency work, and HR operations should feel connected without making people or their data feel exposed.</p></section><section className="marketing-container marketing-split-section"><div><h2>Clarity without losing the human part.</h2><p>We design workflows to hold context, evidence, consent, and ownership together. That helps people make better decisions while keeping private information where it belongs.</p></div><div className="marketing-quote"><Sparkles size={22} /><p>Every role, application, candidate, and employee chapter deserves a thoughtful next step.</p></div></section><section className="marketing-container marketing-link-panel"><h2>See what that means in practice</h2><div><Link className="marketing-card-link" to="/features">Explore the platform <ArrowUpRight size={15} /></Link><Link className="marketing-card-link" to="/contact">Talk with Candidora <ArrowUpRight size={15} /></Link></div></section></MarketingLayout>;
}

function ContactPage() {
  const meta = pageMeta.contact;
  const [sent, setSent] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const submit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    const audience = String(form.get("audience") || "general");
    const leadType = ({ company: "COMPANY", agency: "AGENCY", candidate: "CANDIDATE", hr: "HR", general: "GENERAL" } as Record<string, string>)[audience] || "GENERAL";
    const contactEvent = audience === "company" ? "company_contact_click" : audience === "agency" ? "agency_contact_click" : "contact_form_submission";
    trackMarketingEvent(contactEvent, { audience });
    setSubmitting(true);
    setError("");
    try {
      await api("/public/marketing-leads", {
        method: "POST",
        body: JSON.stringify({
          email: String(form.get("email") || ""),
          name: String(form.get("name") || ""),
          phone: String(form.get("phone") || ""),
          company_name: String(form.get("company_name") || ""),
          lead_type: leadType,
          interested_in: audience,
          source: "website-contact",
          landing_path: typeof window === "undefined" ? "/contact" : window.location.pathname,
          message: String(form.get("message") || ""),
          consent: form.get("consent") === "on",
        }),
      });
      setSent(true);
      formElement.reset();
    } catch (submissionError) {
      setError(submissionError instanceof Error ? submissionError.message : "We could not record your request. Please try again.");
    } finally {
      setSubmitting(false);
    }
  };
  return <MarketingLayout><SEO {...meta} structuredData={webPageSchema({ name: meta.title, description: meta.description, path: meta.path, type: "ContactPage" })} /><section className="marketing-container marketing-inner-hero"><span className="eyebrow">LET’S TALK</span><h1>Bring us the workflow you want to make clearer.</h1><p>Tell us whether you are exploring candidate tools, recruitment operations, agency collaboration, or HR and payroll workflows.</p>{siteConfig.contactEmail && <a className="button secondary marketing-cta" href={contactHref()} onClick={() => trackMarketingEvent("company_contact_click", { audience: "general" })}>Email Candidora <Mail size={16} /></a>}</section><section className="marketing-container contact-grid"><article className="marketing-card"><Mail className="marketing-icon" /><h2>Send a message</h2><form className="marketing-contact-form" onSubmit={(event) => void submit(event)}><label htmlFor="contact-name">Name</label><input id="contact-name" name="name" required maxLength={160} autoComplete="name" /><label htmlFor="contact-email">Work or personal email</label><input id="contact-email" name="email" type="email" required maxLength={254} autoComplete="email" /><label htmlFor="contact-phone">Phone (optional)</label><input id="contact-phone" name="phone" maxLength={40} autoComplete="tel" /><label htmlFor="contact-company">Company (optional)</label><input id="contact-company" name="company_name" maxLength={160} autoComplete="organization" /><label htmlFor="contact-audience">I’m asking about</label><select id="contact-audience" name="audience" defaultValue="general"><option value="general">Getting started</option><option value="company">Company hiring and HR workflows</option><option value="agency">Agency partnerships</option><option value="candidate">Candidate workspace</option><option value="hr">Payroll and compliance</option></select><label htmlFor="contact-message">Message</label><textarea id="contact-message" name="message" required minLength={10} rows={5} placeholder="Tell us what you want to make clearer." /><label className="marketing-consent-check"><input name="consent" type="checkbox" required /> I agree that Candidora may use these details to respond to this request.</label>{error && <p className="error-box" role="alert">{error}</p>}{sent && <p className="form-success" role="status">Thanks — your request is recorded and our team can follow up.</p>}<button className="button primary" type="submit" disabled={submitting}>{submitting ? "Sending…" : "Send request"} <ArrowUpRight size={15} /></button></form></article><article className="marketing-card"><Building2 className="marketing-icon" /><h2>Company and HR teams</h2><p>Share the size of your team and the workflow you want to connect so we can point you in the right direction.</p></article><article className="marketing-card"><UsersRound className="marketing-icon" /><h2>Agency partnerships</h2><p>Tell us how your recruiters source, submit, and coordinate today. We will start from that reality.</p></article></section></MarketingLayout>;
}

function ResourcesPage() {
  const meta = pageMeta.resources;
  const resources = [{ title: "A calmer job search starts with a visible next step", text: "Practical ideas for keeping role research, resume work, and applications moving together.", href: "/for-candidates" }, { title: "What a useful recruitment workflow keeps in view", text: "A plain-language look at role context, candidate review, and hiring handoffs.", href: "/for-companies" }, { title: "From placement to employee: why the handoff matters", text: "How agencies, companies, and HR teams can reduce dropped context between stages.", href: "/hr-platform" }];
  return <MarketingLayout><SEO {...meta} structuredData={webPageSchema({ name: meta.title, description: meta.description, path: meta.path })} /><section className="marketing-container marketing-inner-hero"><span className="eyebrow">RESOURCES</span><h1>Useful thinking for the work between the milestones.</h1><p>Guidance for candidates, recruiters, companies, agencies, and HR teams. Start with the question closest to your day-to-day work.</p></section><section className="marketing-container resource-grid">{resources.map((resource) => <article className="resource-card" key={resource.title}><span className="marketing-icon"><FileText /></span><h2>{resource.title}</h2><p>{resource.text}</p><Link to={resource.href}>Read the overview <ArrowRight size={15} /></Link></article>)}</section></MarketingLayout>;
}

const faqs = [
  ["What is Candidora?", "Candidora is a platform for candidates, companies, agencies, recruiters, and HR teams. It connects the workflows around job discovery, hiring, placement, employee management, and compliance."],
  ["Can candidates browse jobs without signing in?", "Yes. Active, public job postings can be browsed from the public jobs area. Applying or managing a personal workspace requires authentication."],
  ["Are private candidate and employee records public?", "No. Private profiles, resumes, applications, messages, payroll information, employee records, and internal dashboards stay behind authentication and permissions."],
  ["Does Candidora submit job applications automatically?", "The platform can help candidates prepare and track an application, but the external application step remains clear and explicit."],
  ["Can companies manage HR workflows too?", "Yes. Company and HR workflows can extend from recruitment into onboarding, employee self-service, leave, attendance, payroll preparation, and compliance operations."],
  ["How do I get started?", "Open a workspace or contact Candidora if you want to discuss a team, agency, or HR rollout."],
];

function FAQPage() {
  const meta = pageMeta.faq;
  const schema = { "@context": "https://schema.org", "@type": "FAQPage", mainEntity: faqs.map(([question, answer]) => ({ "@type": "Question", name: question, acceptedAnswer: { "@type": "Answer", text: answer } })) };
  return <MarketingLayout><SEO {...meta} structuredData={[webPageSchema({ name: meta.title, description: meta.description, path: meta.path }), schema]} /><section className="marketing-container marketing-inner-hero"><span className="eyebrow">QUESTIONS, ANSWERED</span><h1>Find your footing before you get started.</h1><p>Clear answers about public jobs, private workspaces, recruitment, agencies, HR, and privacy.</p></section><section className="marketing-container faq-list">{faqs.map(([question, answer]) => <details key={question}><summary>{question}<ChevronDown size={18} /></summary><p>{answer}</p></details>)}</section></MarketingLayout>;
}

function emailForLegal() {
  return siteConfig.contactEmail
    ? <>For questions about this overview, contact <a className="text-link" href={contactHref("Legal or privacy question")}>{siteConfig.contactEmail}</a>.</>
    : <>For questions about this overview, use the <Link className="text-link" to="/contact">Candidora contact page</Link>.</>;
}

function LegalPage({ kind }: { kind: "privacy" | "terms" }) {
  const meta = pageMeta[kind];
  const privacy = kind === "privacy";
  return <MarketingLayout><SEO {...meta} robots="index,follow" structuredData={webPageSchema({ name: meta.title, description: meta.description, path: meta.path })} /><section className="marketing-container legal-page"><span className="eyebrow">{privacy ? "PRIVACY" : "TERMS OF USE"}</span><h1>{privacy ? "Your information should have a clear boundary." : "Use Candidora with clarity and care."}</h1><p className="legal-lede">{privacy ? "This overview explains the principles behind Candidora’s public pages and authenticated workspaces. The deployed legal policy and account-specific notices govern your use of the service." : "These plain-language points describe the expected use of Candidora. The deployed terms presented at account creation govern your agreement with the service."}</p><h2>{privacy ? "Public and private by design" : "Responsible use"}</h2><p>{privacy ? "Public marketing pages and eligible public jobs may be discovered by search engines. Candidate profiles, resumes, applications, messages, employee information, payroll data, and internal company or agency records are intended for authenticated, permissioned workflows." : "Do not use Candidora to upload information you are not authorized to use, bypass access controls, misrepresent a role or candidate, or expose another person’s private data."}</p><h2>{privacy ? "Data minimization" : "Your account"}</h2><p>{privacy ? "We aim to collect and expose only the information needed for the workflow. Sensitive records are kept in private areas, and public job projections omit internal application, recruiter, employee, and account details." : "Keep your credentials secure and review the permissions attached to your workspace. You are responsible for activity performed through your account and for the accuracy of information you provide."}</p><h2>{privacy ? "Questions and requests" : "Questions"}</h2><p>{emailForLegal()}</p></section></MarketingLayout>;
}

export function MarketingSite({ page }: { page: MarketingKey }) {
  if (page === "home") return <HomePage />;
  if (page === "features") return <FeaturesPage />;
  if (page === "pricing") return <PricingPage />;
  if (page === "about") return <AboutPage />;
  if (page === "contact") return <ContactPage />;
  if (page === "resources") return <ResourcesPage />;
  if (page === "faq") return <FAQPage />;
  if (page === "privacy" || page === "terms") return <LegalPage kind={page} />;
  return <RolePage kind={page as keyof typeof rolePages} />;
}

type PublicJob = Row & {
  canonical_path: string;
  details: Record<string, any>;
  similar_jobs?: PublicJob[];
};

function jobPostingSchema(job: PublicJob) {
  const details = job.details || {};
  const schema: Record<string, any> = {
    "@context": "https://schema.org",
    "@type": "JobPosting",
    title: job.title,
    description: job.description,
    datePosted: job.posted_at || job.published_at || job.created_at,
    hiringOrganization: { "@type": "Organization", name: job.company },
    employmentType: details.employment_type && details.employment_type !== "Unknown" ? details.employment_type : undefined,
    directApply: false,
    url: typeof window === "undefined" ? job.canonical_path : new URL(job.canonical_path, window.location.origin).toString(),
  };
  const validThrough = job.application_deadline || job.expires_at;
  if (validThrough) schema.validThrough = validThrough;
  if (job.location) schema.jobLocation = { "@type": "Place", address: { "@type": "PostalAddress", addressLocality: job.location } };
  if (details.work_mode === "Remote") {
    schema.jobLocationType = "TELECOMMUTE";
    schema.applicantLocationRequirements = { "@type": "AdministrativeArea", name: "Remote" };
  }
  if (details.salary_min != null || details.salary_max != null) {
    schema.baseSalary = { "@type": "MonetaryAmount", currency: details.currency || "INR", value: { "@type": "QuantitativeValue", ...(details.salary_min != null ? { minValue: details.salary_min } : {}), ...(details.salary_max != null ? { maxValue: details.salary_max } : {}), unitText: "YEAR" } };
  }
  return schema;
}

function PublicJobsHeader({ query, setQuery }: { query: string; setQuery: (value: string) => void }) {
  return <div className="public-jobs-search"><Search size={18} /><input aria-label="Search public jobs" placeholder="Search roles, companies, or locations" value={query} onChange={(event) => setQuery(event.target.value)} /><Link className="button primary" to="/login">Create a workspace <ArrowUpRight size={15} /></Link></div>;
}

export function PublicJobs() {
  const [params, setParams] = useSearchParams();
  const [query, setQuery] = useState(params.get("q") || "");
  const [rows, setRows] = useState<PublicJob[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const q = params.get("q") || "";
  const workMode = params.get("work_mode") || "";
  useEffect(() => {
    setQuery(q);
    let cancelled = false;
    setLoading(true);
    api<{ items: PublicJob[]; total: number }>(`/public/jobs?${new URLSearchParams({ ...(q ? { q } : {}), ...(workMode ? { work_mode: workMode } : {}) }).toString()}`)
      .then((data) => { if (!cancelled) { setRows(data.items); setTotal(data.total); setError(""); } })
      .catch((err) => { if (!cancelled) setError(err instanceof Error ? err.message : "Public jobs are unavailable right now."); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [q, workMode]);
  const submitQuery = (event: React.FormEvent) => { event.preventDefault(); const next = new URLSearchParams(params); if (query.trim()) next.set("q", query.trim()); else next.delete("q"); setParams(next); trackMarketingEvent("job_search", { has_query: Boolean(query.trim()), work_mode: workMode }); };
  const schema = useMemo(() => ({ "@context": "https://schema.org", "@type": "CollectionPage", name: "Public jobs | Candidora", url: typeof window === "undefined" ? "/jobs" : window.location.href, mainEntity: { "@type": "ItemList", numberOfItems: rows.length, itemListElement: rows.map((job, index) => ({ "@type": "ListItem", position: index + 1, url: typeof window === "undefined" ? job.canonical_path : new URL(job.canonical_path, window.location.origin).toString(), name: job.title })) } }), [rows]);
  return <MarketingLayout><SEO title="Public jobs | Candidora" description="Browse active public job postings from companies and agencies using Candidora." canonicalPath="/jobs" structuredData={schema} /><section className="marketing-container marketing-inner-hero public-jobs-hero"><span className="eyebrow">PUBLIC JOBS</span><h1>Find the role that fits your next chapter.</h1><p>Browse active public postings. Create a workspace when you are ready to save opportunities, prepare applications, and keep your search in view.</p><form onSubmit={submitQuery}><PublicJobsHeader query={query} setQuery={setQuery} /></form></section><section className="marketing-container public-jobs-section"><div className="public-jobs-toolbar"><strong>{total} active opportunities</strong><select aria-label="Filter by work mode" value={workMode} onChange={(event) => { const next = new URLSearchParams(params); if (event.target.value) next.set("work_mode", event.target.value); else next.delete("work_mode"); setParams(next); }}><option value="">All work modes</option><option value="Remote">Remote</option><option value="Hybrid">Hybrid</option><option value="Onsite">On-site</option></select></div>{loading ? <div className="public-jobs-empty">Loading public jobs…</div> : error ? <div className="public-jobs-empty" role="alert">{error}</div> : rows.length ? <div className="public-job-grid">{rows.map((job) => <article className="public-job-card" key={job.id}><div className="public-job-card-top"><span className="marketing-icon"><BriefcaseBusiness size={19} /></span><small>{job.company}</small></div><h2><Link to={job.canonical_path}>{job.title}</Link></h2><p className="public-job-meta">{job.location || "Location not listed"} · {job.details?.work_mode || "Work mode not listed"}</p><p>{job.description}</p><div className="public-job-card-bottom"><span>{job.details?.employment_type || "Opportunity"}</span><Link to={job.canonical_path}>View role <ArrowRight size={15} /></Link></div></article>)}</div> : <div className="public-jobs-empty"><CircleHelp size={26} /><h2>No public jobs match that search.</h2><p>Try a broader title, company, or location.</p></div>}</section></MarketingLayout>;
}

export function PublicJobDetail() {
  const params = useParams();
  const jobRef = params.jobRef || params.id || "";
  const [job, setJob] = useState<PublicJob | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    api<PublicJob>(`/public/jobs/${encodeURIComponent(jobRef)}`)
      .then((data) => { if (!cancelled) { setJob(data); setError(""); } })
      .catch((err) => { if (!cancelled) setError(err instanceof Error ? err.message : "This public job is unavailable."); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [jobRef]);
  useEffect(() => { if (job) trackMarketingEvent("job_detail_view", { job_id: job.id }); }, [job]);
  if (loading) return <MarketingLayout><SEO title="Public job | Candidora" description="View a public job posting on Candidora." robots="index,follow" canonicalPath={`/jobs/${jobRef}`} /><div className="marketing-container public-job-state">Loading role details…</div></MarketingLayout>;
  if (error || !job) return <MarketingLayout><SEO title="Job not found | Candidora" description="This public job posting is not available." robots="noindex,nofollow,noarchive" canonicalPath="/jobs" /><div className="marketing-container public-job-state" role="alert"><CircleHelp size={30} /><h1>That public job is no longer available.</h1><p>{error || "It may have closed, expired, or been removed."}</p><Link className="button primary" to="/jobs">Browse active jobs <ArrowRight size={16} /></Link></div></MarketingLayout>;
  const metaTitle = `${job.title} at ${job.company} | Candidora`;
  const metaDescription = `${job.title} at ${job.company}${job.location ? ` in ${job.location}` : ""}. View responsibilities, skills, work mode, and application details.`;
  const schemas = [jobPostingSchema(job), breadcrumbSchema([{ name: "Home", path: "/" }, { name: "Public jobs", path: "/jobs" }, { name: job.title, path: job.canonical_path }])];
  const details = job.details || {};
  return <MarketingLayout><SEO title={metaTitle} description={metaDescription} canonicalPath={job.canonical_path} structuredData={schemas} /><article className="marketing-container public-job-detail"><Link className="back-link" to="/jobs">← Back to public jobs</Link><div className="public-job-detail-header"><div><span className="eyebrow">{job.company}</span><h1>{job.title}</h1><p className="public-job-meta">{job.location || "Location not listed"} · {details.work_mode || "Work mode not listed"} · Posted {date(job.posted_at || job.published_at || job.created_at)}</p></div><a className="button primary" href={job.url} target="_blank" rel="noreferrer" onClick={() => trackMarketingEvent("application_cta", { job_id: job.id })}>Apply on employer site <ArrowUpRight size={16} /></a></div><div className="public-job-detail-grid"><div><section className="public-job-copy"><h2>About the role</h2><p>{job.description}</p></section>{job.responsibilities && <section className="public-job-copy"><h2>Responsibilities</h2><p>{job.responsibilities}</p></section>}{job.required_qualifications && <section className="public-job-copy"><h2>Qualifications</h2><p>{job.required_qualifications}</p></section>}</div><aside className="public-job-aside"><div className="public-job-facts"><h2>Role details</h2>{job.location && <div><small>Location</small><strong>{job.location}</strong></div>}<div><small>Work mode</small><strong>{details.work_mode || "Not listed"}</strong></div>{details.employment_type && <div><small>Employment type</small><strong>{details.employment_type}</strong></div>}{details.experience_min != null && <div><small>Experience</small><strong>{details.experience_min}+ years</strong></div>}{(details.salary_min != null || details.salary_max != null) && <div><small>Salary</small><strong>{money(details.salary_min ?? details.salary_max, details.currency || "INR")}{details.salary_max != null ? ` – ${money(details.salary_max, details.currency || "INR")}` : ""}</strong></div>}{job.application_deadline && <div><small>Application deadline</small><strong>{date(job.application_deadline)}</strong></div>}</div>{job.skills?.length ? <div className="public-job-facts"><h2>Skills</h2><div className="public-job-skills">{job.skills.map((skill: string) => <span key={skill}>{skill}</span>)}</div></div> : null}<Link className="button secondary full-width" to="/login" onClick={() => trackMarketingEvent("candidate_registration_click", { target: "/login" })}>Create a workspace <ArrowUpRight size={16} /></Link></aside></div>{job.similar_jobs?.length ? <section className="public-similar"><h2>Similar public jobs</h2><div className="public-similar-grid">{job.similar_jobs.map((similar) => <Link className="public-similar-card" to={similar.canonical_path} key={similar.id}><strong>{similar.title}</strong><span>{similar.company} · {similar.location || "Location not listed"}</span><ArrowRight size={15} /></Link>)}</div></section> : null}</article></MarketingLayout>;
}

export function PublicNotFound() {
  return <MarketingLayout><SEO title="Page not found | Candidora" description="The page you requested could not be found." robots="noindex,nofollow,noarchive" canonicalPath="/" /><div className="marketing-container public-job-state"><CircleHelp size={30} /><h1>We couldn’t find that page.</h1><p>The link may be out of date, or the page may have moved.</p><div className="marketing-actions"><Link className="button primary" to="/">Go home <ArrowRight size={16} /></Link><Link className="button secondary" to="/jobs">Browse public jobs <ArrowRight size={16} /></Link></div></div></MarketingLayout>;
}
