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
import { contactHref, publicPlatformModuleGroups, publicPlatformSurfaces, siteConfig } from "../siteConfig";
import {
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
    title: "A connected platform for hiring and people operations | Candidora",
    description: "Candidora connects candidate work, recruitment, employee operations, payroll preparation, and compliance in one permissioned platform.",
    path: "/",
  },
  candidates: {
    title: "A clearer job search, from profile to offer | Candidora",
    description: "Manage your profile, resume versions, interview preparation, applications, and next steps in one candidate workspace.",
    path: "/for-candidates",
  },
  companies: {
    title: "Hiring workflows that carry context into HR | Candidora",
    description: "Align job requirements, candidate review, interview feedback, approvals, offers, and the handoff into employee operations.",
    path: "/for-companies",
  },
  agencies: {
    title: "Recruitment agency workflows from sourcing to placement | Candidora",
    description: "Manage sourcing, consent, client submissions, interview coordination, placements, and agency delivery in one workspace.",
    path: "/for-agencies",
  },
  hr: {
    title: "Employee operations from onboarding to payroll | Candidora",
    description: "Manage onboarding, employee records, attendance, leave, payroll preparation, and everyday HR requests with clear controls.",
    path: "/hr-platform",
  },
  payroll: {
    title: "Payroll preparation and statutory compliance, with evidence | Candidora",
    description: "Coordinate payroll inputs, approvals, documents, statutory work, and compliance evidence with role-based access.",
    path: "/payroll-compliance",
  },
  features: {
    title: "Candidora platform capabilities for hiring and people operations | Candidora",
    description: "See how Candidora connects candidate, recruitment, agency, HR, payroll, compliance, and governance workflows.",
    path: "/features",
  },
  pricing: {
    title: "Plans for candidate, hiring, and HR workflows | Candidora",
    description: "Choose a starting point for candidate work, recruitment operations, agency delivery, or HR and payroll workflows.",
    path: "/pricing",
  },
  about: {
    title: "About Candidora | Connected work for hiring and people operations",
    description: "Learn how Candidora connects candidates, companies, agencies, recruiters, and HR teams while keeping sensitive records private.",
    path: "/about",
  },
  contact: {
    title: "Contact Candidora | Plan your hiring or people operations workflow",
    description: "Talk with Candidora about candidate acquisition, recruitment, agency delivery, employee operations, payroll, or compliance.",
    path: "/contact",
  },
  resources: {
    title: "Hiring and people operations resources | Candidora",
    description: "Practical guidance for candidates, recruiters, companies, agencies, and HR teams managing connected workflows.",
    path: "/resources",
  },
  faq: {
    title: "Candidora FAQs | Candidate, recruitment, HR, payroll, and compliance",
    description: "Answers about Candidora’s candidate, recruitment, agency, HR, payroll, compliance, privacy, and public job workflows.",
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
        <div><Brand /><p>Connect candidate work, hiring decisions, and employee operations without losing the detail that matters.</p></div>
        <div><strong>Explore</strong><Link to="/for-candidates">For candidates</Link><Link to="/for-companies">For companies</Link><Link to="/for-agencies">For agencies</Link><Link to="/hr-platform">HR platform</Link></div>
        <div><strong>Learn</strong><Link to="/features">Features</Link><Link to="/resources">Resources</Link><Link to="/faq">FAQ</Link><Link to="/jobs">Public jobs</Link></div>
        <div><strong>Company</strong><Link to="/about">About</Link><Link to="/contact">Contact</Link><Link to="/privacy">Privacy</Link><Link to="/terms">Terms</Link></div>
      </div>
      <div className="marketing-container marketing-footer-bottom"><span>© {new Date().getFullYear()} Candidora</span><span>Built for accountable people operations.</span></div>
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
  return <div className="marketing-site"><MarketingHeader /><main key={location.pathname} className="marketing-page-transition">{children}</main><MarketingFooter /><MarketingConsentBanner /></div>;
}

function CTA({ href = "/login", children = "Open a workspace" }: { href?: string; children?: React.ReactNode }) {
  return <Link className="button primary marketing-cta" to={href} onClick={() => trackMarketingEvent(href === "/login" ? "candidate_registration_click" : "cta_click", { target: href })}>{children}<ArrowUpRight size={16} /></Link>;
}

function FeatureGrid({ items }: { items: Array<{ icon: React.ReactNode; title: string; text: string }> }) {
  return <div className="marketing-feature-grid">{items.map((item) => <article className="marketing-card" key={item.title}><span className="marketing-icon">{item.icon}</span><h3>{item.title}</h3><p>{item.text}</p></article>)}</div>;
}

type StoryStageId = "candidate" | "decision" | "employee";

const storyStages: Array<{ id: StoryStageId; eyebrow: string; title: string; detail: string; metric: string }> = [
  { id: "candidate", eyebrow: "01 / DISCOVER", title: "A candidate record should do more than store a resume.", detail: "Keep skills, experience, preferences, consent, and application context together so the candidate and hiring team know what happens next.", metric: "PROFILE READY" },
  { id: "decision", eyebrow: "02 / DECIDE", title: "A hiring decision is stronger when the evidence stays together.", detail: "Connect role requirements, interview feedback, approvals, and the next action in one reviewable decision.", metric: "DECISION TRACEABLE" },
  { id: "employee", eyebrow: "03 / RUN", title: "A hire should arrive in HR with its context intact.", detail: "Carry approved offer and onboarding details into employee records, attendance, payroll preparation, and compliance—without re-keying the same information.", metric: "HANDOFF COMPLETE" },
];

const illustrativeEmployeeRecords = [
  { name: "Maya Rao", id: "EMP-024", detail: "Product designer · Bengaluru", status: "Joining workflow · active", modules: ["Onboarding", "Attendance", "Compliance", "Payroll prep"] },
  { name: "Asha Menon", id: "EMP-041", detail: "People operations · Chennai", status: "Probation review · due soon", modules: ["Documents", "Leave balance", "Payroll prep", "Manager review"] },
  { name: "Vikram Shah", id: "EMP-118", detail: "Backend engineer · Pune", status: "Transfer workflow · ready", modules: ["Branch transfer", "Timesheets", "Compliance", "Salary context"] },
  { name: "Nisha Iyer", id: "EMP-203", detail: "Customer success · Hyderabad", status: "Onboarding checklist · 3 left", modules: ["Policy sign-off", "Shift plan", "PF / ESI", "Payroll prep"] },
];

const storyMotionFrames = [
  { p: 0, x: 67, y: 34, scale: 0.82, rotate: -8 },
  { p: 0.14, x: 68, y: 60, scale: 0.98, rotate: -3 },
  { p: 0.36, x: 51, y: 49, scale: 1.04, rotate: 2 },
  { p: 0.63, x: 47, y: 54, scale: 0.98, rotate: -1 },
  { p: 0.84, x: 50, y: 57, scale: 1.03, rotate: 1 },
  { p: 1, x: 50, y: 59, scale: 1.05, rotate: 0 },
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
              {activeStage === "candidate" && <div className="story-record story-record-candidate"><div className="story-record-person"><span className="story-person-mark">MR</span><div><small>CANDIDATE PROFILE</small><strong>Maya Rao</strong><span>Product designer · Bengaluru</span></div></div><div className="story-record-rule" /><div className="story-data-grid"><div><small>EXPERIENCE</small><b>4.5 years</b></div><div><small>AVAILABLE</small><b>15 days</b></div><div><small>ROLE FIT</small><b>86 / 100</b></div></div><div className="story-record-tags"><span>Portfolio</span><span>Interview ready</span><span>Consent</span></div><div className="story-record-footer"><span>Next step</span><b>Review next</b></div><div className="story-record-meter"><span /></div></div>}
              {activeStage === "decision" && <div className="story-record story-record-decision"><div className="story-record-title"><small>HIRING DECISION</small><strong>Product designer</strong><span>Interview loop · 3 reviewers</span></div><div className="story-decision-score"><span>ALIGNMENT</span><b>92</b><em>/100</em></div><div className="story-decision-lines"><span><CheckCircle2 size={14} /><b>Skills match</b><em>Strong</em></span><span><CheckCircle2 size={14} /><b>Panel feedback</b><em>Complete</em></span><span><CheckCircle2 size={14} /><b>Approval route</b><em>Ready</em></span></div><div className="story-record-footer"><span>Next action</span><b>Send offer for review</b></div></div>}
              {activeStage === "employee" && <div className="story-record story-record-employee" key={employeeRecord.id}><div className="story-record-title"><small>EMPLOYEE OPERATIONS · SAMPLE</small><strong>{employeeRecord.name} · {employeeRecord.id}</strong><span>{employeeRecord.detail} · {employeeRecord.status}</span></div><div className="story-employee-status"><span>HANDOFF STATUS</span><b>4 connected modules</b></div><div className="story-employee-grid"><span><FileText size={14} />{employeeRecord.modules[0]}</span><span><Clock3 size={14} />{employeeRecord.modules[1]}</span><span><ShieldCheck size={14} />{employeeRecord.modules[2]}</span><span><BriefcaseBusiness size={14} />{employeeRecord.modules[3]}</span></div><div className="story-record-footer"><span>Next step</span><b>Continue employee work</b></div></div>}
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

function PlatformModuleIndex() {
  return <section className="marketing-platform-index marketing-container" data-reveal aria-labelledby="platform-index-heading">
    <div className="marketing-platform-index-head"><div><span className="editorial-kicker">THE WORKSPACE, MODULE BY MODULE</span><h2 id="platform-index-heading">See what is inside the platform.</h2><p>Open a section to see the signed-in capabilities it represents. This is a product map, not live tenant data.</p></div><ChevronDown className="marketing-platform-index-cue" size={24} aria-hidden="true" /></div>
    <div className="marketing-platform-accordion">{publicPlatformModuleGroups.map((group, index) => <details className="marketing-platform-accordion-item" key={group.id}><summary><span className="marketing-platform-accordion-number">0{index + 1}</span><span className="marketing-platform-accordion-label"><small>{group.eyebrow}</small><strong>{group.label}</strong></span><ChevronDown className="marketing-platform-accordion-chevron" size={20} aria-hidden="true" /></summary><div id={`platform-module-${group.id}`} className="marketing-platform-accordion-panel"><div><p>{group.description}</p><div className="marketing-platform-module-list" aria-label={`${group.label} modules`}>{group.modules.map((module) => <span key={module}>{module}</span>)}</div><Link className="text-link" to={group.href}>View the {group.label.toLowerCase()} overview <ArrowRight size={15} /></Link></div></div></details>)}</div>
  </section>;
}

function ConnectedHandoffPreview() {
  return <section className="editorial-live-flow marketing-container" data-reveal aria-labelledby="handoff-preview-heading">
    <div className="editorial-live-flow-heading"><span className="editorial-kicker">A CONNECTED WORKFLOW, IN PRACTICE</span><h2 id="handoff-preview-heading">From a decision to a working record.</h2><p>The platform keeps the approved context visible as work moves from candidate review into onboarding and employee operations.</p></div>
    <div className="editorial-flow-stage">
      <article className="editorial-mirror-card"><div className="editorial-card-top"><span><UsersRound size={15} /> CANDIDATE WORKSPACE</span><small>ILLUSTRATIVE</small></div><div className="editorial-card-person"><span className="editorial-card-avatar"><UsersRound size={19} /></span><div><small>Maya Rao</small><strong>Product designer</strong><span>Application ready · consent captured</span></div></div><div className="editorial-card-progress"><span style={{ width: "86%" }} /></div><div className="editorial-card-meta"><span>Profile readiness</span><strong>86%</strong></div></article>
      <div className="editorial-flow-connector"><ArrowRight size={21} /><span>approved context</span><ArrowRight size={18} /></div>
      <article className="editorial-mirror-card editorial-mirror-card-dark"><div className="editorial-card-top"><span><BriefcaseBusiness size={15} /> EMPLOYEE OPERATIONS</span><small>CONNECTED</small></div><div className="editorial-card-person"><span className="editorial-card-avatar"><BriefcaseBusiness size={19} /></span><div><small>Maya Rao · EMP-024</small><strong>Onboarding review</strong><span>Attendance · payroll prep · compliance</span></div></div><div className="editorial-card-checks"><span><CheckCircle2 size={14} />Offer context carried forward</span><span><CheckCircle2 size={14} />Documents ready for review</span><span><CheckCircle2 size={14} />Access remains permissioned</span></div><div className="editorial-card-meta"><span>Next owner</span><strong>HR team</strong></div></article>
    </div>
  </section>;
}

function HomePage() {
  const meta = pageMeta.home;
  const platformIcons = [Search, BriefcaseBusiness, UsersRound, Building2, ShieldCheck, Workflow] as const;
  const audienceViews = [
    { id: "candidate", label: "Candidates", kicker: "FOR CANDIDATES", statement: "Manage every application from one place.", detail: "Find public roles, keep resume versions ready, prepare for interviews, and see the status of every application.", href: "/for-candidates", action: "Explore candidate work" },
    { id: "company", label: "Companies", kicker: "FOR COMPANIES", statement: "Give hiring teams one place to decide.", detail: "Keep job requirements, candidate review, interview feedback, approvals, offers, and the HR handoff connected.", href: "/for-companies", action: "Explore company work" },
    { id: "agency", label: "Agencies", kicker: "FOR AGENCIES", statement: "Move candidates from source to placement with proof.", detail: "Manage consent, client submissions, interview coordination, placement progress, and billing context.", href: "/for-agencies", action: "Explore agency work" },
    { id: "hr", label: "HR teams", kicker: "FOR HR TEAMS", statement: "Turn a successful hire into organised employee work.", detail: "Start with the approved hiring record, then manage onboarding, attendance, leave, payroll preparation, and compliance in one controlled workspace.", href: "/hr-platform", action: "Explore HR work" },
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
      <div className="candidora-proof-intro"><span className="editorial-kicker">WHAT THE PLATFORM HOLDS TOGETHER</span><h2 id="proof-heading">A system people can pick up and trust.</h2><p>Every workflow has an owner, a next action, and an appropriate boundary.</p></div>
      <div className="candidora-proof-grid"><article><span className="candidora-proof-number">01</span><Sparkles size={20} /><h3>Keep the person and work together.</h3><p>See the candidate, role, decision, and consent without flattening the human context.</p></article><article><span className="candidora-proof-number">02</span><Workflow size={20} /><h3>Make the next action unambiguous.</h3><p>Carry owners, approvals, evidence, and deadlines from one stage to the next.</p></article><article><span className="candidora-proof-number">03</span><ShieldCheck size={20} /><h3>Keep sensitive work permissioned.</h3><p>Separate public discovery from private candidate, employee, payroll, and compliance records.</p></article></div>
    </section>
    <section className="editorial-audience marketing-container" data-reveal aria-labelledby="audience-heading">
      <div className="editorial-audience-intro"><span className="editorial-kicker">CHOOSE YOUR VIEW</span><h2 id="audience-heading">The same system, shaped around your next move.</h2></div>
      <div className="editorial-audience-tabs" role="tablist" aria-label="Choose a Candidora view">{audienceViews.map((view) => <button key={view.id} type="button" role="tab" aria-selected={audience === view.id} className={audience === view.id ? "active" : ""} onClick={() => setAudience(view.id)}>{view.label}<ArrowUpRight size={15} /></button>)}</div>
      <article key={activeAudience.id} className="editorial-audience-panel" role="tabpanel" aria-live="polite"><span>{activeAudience.kicker}</span><h3>{activeAudience.statement}</h3><p>{activeAudience.detail}</p><Link className="text-link" to={activeAudience.href}>{activeAudience.action} <ArrowRight size={15} /></Link></article>
    </section>
    <ConnectedHandoffPreview />
    <section className="marketing-platform-readout marketing-container" data-reveal aria-labelledby="platform-readout-heading">
      <div className="marketing-platform-readout-head"><div><span className="editorial-kicker">THE PLATFORM IN VIEW</span><h2 id="platform-readout-heading">The platform, in plain view.</h2><p>The same capability map powers this overview and the signed-in workspace. Public pages describe the workflows; private records stay behind authentication and role-based access.</p></div><Link className="text-link" to="/features">See every capability <ArrowUpRight size={15} /></Link></div>
      <div className="marketing-platform-readout-grid">{publicPlatformSurfaces.map((surface, index) => { const Icon = platformIcons[index]; return <Link className="marketing-platform-readout-card" to={surface.href} key={surface.id}><div className="marketing-platform-readout-card-top"><span className="marketing-platform-readout-icon"><Icon size={19} /></span><span>{surface.status}</span></div><span className="editorial-kicker">{surface.kicker}</span><h3>{surface.label}</h3><p>{surface.summary}</p><ArrowUpRight className="marketing-platform-readout-arrow" size={17} /></Link>; })}</div>
    </section>
    <section className="editorial-capability-strip" data-reveal aria-label="Candidora capabilities"><div className="marketing-container"><span>RECRUIT</span><ArrowRight aria-hidden="true" /><span>HIRE</span><ArrowRight aria-hidden="true" /><span>AGENCY</span><ArrowRight aria-hidden="true" /><span>HR OPS</span><ArrowRight aria-hidden="true" /><span>PAYROLL</span><ArrowRight aria-hidden="true" /><span>COMPLIANCE</span></div></section>
    <PlatformModuleIndex />
    <section className="editorial-closing marketing-container" data-reveal><div><span className="editorial-kicker">READY TO CONNECT THE WORK</span><h2>Bring hiring and people operations into focus.</h2></div><CTA href="/contact">Talk to our team</CTA></section>
  </MarketingLayout>;
}

const rolePages: Record<Exclude<MarketingKey, "home" | "faq" | "privacy" | "terms" | "resources" | "pricing" | "about" | "contact" | "features">, { eyebrow: string; h1: string; intro: string; items: Array<{ title: string; text: string }>; links: Array<[string, string]> }> = {
  candidates: { eyebrow: "FOR CANDIDATES", h1: "A job search you can manage from one place.", intro: "Candidora gives candidates a focused workspace for public roles, resume versions, interview preparation, applications, and the decisions between them.", items: [{ title: "Keep your profile ready", text: "Maintain the experience, skills, preferences, and resume versions you want to use for each role." }, { title: "Prepare for the conversation", text: "Organise interview preparation and reusable answers around the role you are pursuing." }, { title: "Track the application", text: "See what has happened, what needs your attention, and what the next step is." }, { title: "Stay in control", text: "Your workspace remains private, and any external application step is clear and explicit." }], links: [["/jobs", "Browse public jobs"], ["/features", "See candidate capabilities"]] },
  companies: { eyebrow: "FOR COMPANIES", h1: "Hiring decisions with the context your team needs.", intro: "Give hiring teams one controlled view of job requirements, candidates, interviews, approvals, offers, and the handoff into HR.", items: [{ title: "Define the role", text: "Keep responsibilities, qualifications, skills, hiring mode, and approval context together." }, { title: "Review with evidence", text: "Use consistent stages, interview panels, scorecards, and structured feedback." }, { title: "Collaborate safely", text: "Keep private candidate and employee information inside permissioned workspaces." }, { title: "Hand off once", text: "Carry approved offer and hiring context into onboarding and employee operations." }], links: [["/hr-platform", "See employee operations"], ["/contact", "Talk with our team"]] },
  agencies: { eyebrow: "FOR AGENCIES & RECRUITERS", h1: "From candidate sourcing to placement, keep the pipeline accountable.", intro: "Coordinate the work between recruiters, candidates, and client companies with clear consent, submissions, interview steps, placements, and billing context.", items: [{ title: "Source with structure", text: "Keep candidate records, skills, consent, and role context ready before a submission." }, { title: "Submit to the right client", text: "Respect approved contracts, company visibility, and candidate permissions." }, { title: "Coordinate every round", text: "Manage recruiter assignments, interviews, panel feedback, and next actions." }, { title: "Close the loop", text: "Track placements, invoices, and the handoff from agency delivery into the client workflow." }], links: [["/for-companies", "See company workflows"], ["/contact", "Discuss agency delivery"]] },
  hr: { eyebrow: "HR & EMPLOYEE MANAGEMENT", h1: "Start with the hire. Keep the employee record moving.", intro: "Candidora gives HR teams a controlled workspace for onboarding, employee records, attendance, leave, performance, payroll preparation, compliance, and exit work.", items: [{ title: "Start with a clean handoff", text: "Carry approved hiring and offer context into onboarding without exposing unrelated candidate data." }, { title: "Run employee operations", text: "Manage organization structure, documents, attendance, leave, shifts, requests, and employee self-service." }, { title: "Support managers", text: "Keep approvals, performance reviews, team updates, and operational reports in one place." }, { title: "Keep controls visible", text: "Use role-based access, audit history, and policy boundaries for sensitive HR work." }], links: [["/payroll-compliance", "Explore payroll and compliance"], ["/contact", "Talk with HR specialists"]] },
  payroll: { eyebrow: "PAYROLL & COMPLIANCE", h1: "Payroll preparation with the evidence and approvals in reach.", intro: "Coordinate salary structures, payroll runs, employee inputs, statutory records, tax documents, and compliance reviews in a controlled workflow.", items: [{ title: "Prepare the salary record", text: "Bring salary components, effective dates, attendance, leave, and adjustments into the payroll process." }, { title: "Keep approvals traceable", text: "Review calculations, advances, loans, proofs, and changes before they move forward." }, { title: "Manage statutory work", text: "Keep PF, ESI, tax, compliance documents, and review queues tied to the employee record." }, { title: "Respect sensitive data", text: "Payroll and employee information remains inside authenticated, permissioned areas." }], links: [["/hr-platform", "See HR workflows"], ["/contact", "Discuss your requirements"]] },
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
  return <MarketingLayout><SEO {...meta} structuredData={webPageSchema({ name: meta.title, description: meta.description, path: meta.path })} /><section className="marketing-container marketing-inner-hero"><span className="eyebrow">THE CANDIDORA PLATFORM</span><h1>A connected platform for the work around a hire.</h1><p>Start with candidate and recruitment workflows, then carry approved context into employee operations, payroll preparation, and compliance.</p><CTA>Open a workspace</CTA></section><section className="marketing-container marketing-section"><FeatureGrid items={publicPlatformSurfaces.map((surface, index) => ({ icon: (() => { const Icon = platformIcons[index]; return <Icon />; })(), title: surface.label, text: surface.summary }))} /></section><PlatformModuleIndex /></MarketingLayout>;
}

function PricingPage() {
  const meta = pageMeta.pricing;
  useEffect(() => { trackMarketingEvent("pricing_view", { page: "/pricing" }); }, []);
  const plans = [{ name: "Candidate", description: "For individuals managing a focused, accountable job search.", items: ["Public job discovery", "Profile and resume versions", "Application tracking", "Interview preparation"] }, { name: "Team", description: "For companies and hiring teams that need a consistent path from role to offer.", items: ["Job and recruitment workflow", "Candidate collaboration", "Interview and offer approvals", "Employee handoff"] }, { name: "Operations", description: "For agencies and HR teams coordinating several connected workflows.", items: ["Agency pipelines and placements", "Employee operations", "Payroll and compliance workflows", "Role-based controls"] }];
  return <MarketingLayout><SEO {...meta} structuredData={webPageSchema({ name: meta.title, description: meta.description, path: meta.path })} /><section className="marketing-container marketing-inner-hero"><span className="eyebrow">PLANS FOR THE WORK YOU RUN</span><h1>Choose a starting point. Add the workflows you need.</h1><p>Whether you are searching for a role, hiring a team, or running HR operations, we can shape the rollout around your team, permissions, and priorities. Contact us for current availability and pricing.</p><CTA href="/contact">Talk about your plan</CTA></section><section className="marketing-container pricing-grid">{plans.map((plan) => <article className="pricing-card" key={plan.name}><span className="marketing-icon"><CheckCircle2 /></span><h2>{plan.name}</h2><p>{plan.description}</p><ul>{plan.items.map((item) => <li key={item}><CheckCircle2 size={15} />{item}</li>)}</ul><Link to="/contact">Discuss this workflow <ArrowRight size={15} /></Link></article>)}</section></MarketingLayout>;
}

function AboutPage() {
  const meta = pageMeta.about;
  return <MarketingLayout><SEO {...meta} structuredData={webPageSchema({ name: meta.title, description: meta.description, path: meta.path, type: "AboutPage" })} /><section className="marketing-container marketing-inner-hero"><span className="eyebrow">ABOUT CANDIDORA</span><h1>Candidora connects the work between a candidate, a hire, and an employee.</h1><p>Candidates, companies, agencies, and HR teams often use separate tools for each stage. Candidora brings the relevant context together while keeping sensitive records private.</p></section><section className="marketing-container marketing-split-section"><div><h2>Useful context, at the moment it matters.</h2><p>We build around the handoffs that tend to lose detail: candidate to hiring team, agency to client, accepted offer to onboarding, and employee inputs to payroll and compliance.</p></div><div className="marketing-quote"><Sparkles size={22} /><p>The best workflow is the one the next person can trust.</p></div></section><section className="marketing-container marketing-link-panel"><h2>See the platform in practice</h2><div><Link className="marketing-card-link" to="/features">Explore the platform <ArrowUpRight size={15} /></Link><Link className="marketing-card-link" to="/contact">Talk with our team <ArrowUpRight size={15} /></Link></div></section></MarketingLayout>;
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
  return <MarketingLayout><SEO {...meta} structuredData={webPageSchema({ name: meta.title, description: meta.description, path: meta.path, type: "ContactPage" })} /><section className="marketing-container marketing-inner-hero"><span className="eyebrow">LET’S TALK</span><h1>Tell us which part of the people workflow you want to improve.</h1><p>We can talk through candidate acquisition, recruitment operations, agency delivery, employee management, payroll preparation, or statutory compliance.</p>{siteConfig.contactEmail && <a className="button secondary marketing-cta" href={contactHref()} onClick={() => trackMarketingEvent("company_contact_click", { audience: "general" })}>Email our team <Mail size={16} /></a>}</section><section className="marketing-container contact-grid"><article className="marketing-card"><Mail className="marketing-icon" /><h2>Send an enquiry</h2><form className="marketing-contact-form" onSubmit={(event) => void submit(event)}><label htmlFor="contact-name">Name</label><input id="contact-name" name="name" required maxLength={160} autoComplete="name" /><label htmlFor="contact-email">Work or personal email</label><input id="contact-email" name="email" type="email" required maxLength={254} autoComplete="email" /><label htmlFor="contact-phone">Phone (optional)</label><input id="contact-phone" name="phone" maxLength={40} autoComplete="tel" /><label htmlFor="contact-company">Company (optional)</label><input id="contact-company" name="company_name" maxLength={160} autoComplete="organization" /><label htmlFor="contact-audience">I’m asking about</label><select id="contact-audience" name="audience" defaultValue="general"><option value="general">Getting started</option><option value="company">Company hiring and HR workflows</option><option value="agency">Agency delivery</option><option value="candidate">Candidate workspace</option><option value="hr">Payroll and compliance</option></select><label htmlFor="contact-message">Message</label><textarea id="contact-message" name="message" required minLength={10} rows={5} placeholder="Tell us about your team, workflow, or rollout goals." /><label className="marketing-consent-check"><input name="consent" type="checkbox" required /> I agree that Candidora may use these details to respond to this request.</label>{error && <p className="error-box" role="alert">{error}</p>}{sent && <p className="form-success" role="status">Thanks — your enquiry is recorded and our team can follow up.</p>}<button className="button primary" type="submit" disabled={submitting}>{submitting ? "Sending…" : "Send enquiry"} <ArrowUpRight size={15} /></button></form></article><article className="marketing-card"><Building2 className="marketing-icon" /><h2>Company and HR teams</h2><p>Tell us about your team size, hiring plans, and the employee workflows you want to bring into one controlled workspace.</p></article><article className="marketing-card"><UsersRound className="marketing-icon" /><h2>Agency delivery</h2><p>Tell us how your recruiters source, submit, coordinate interviews, and report placements today.</p></article></section></MarketingLayout>;
}

function ResourcesPage() {
  const meta = pageMeta.resources;
  const resources = [{ title: "What candidates should see between applications", text: "A practical look at profiles, resume versions, preparation, and the next action after an application.", href: "/for-candidates" }, { title: "A hiring workflow that survives handoffs", text: "How role requirements, interview evidence, approvals, offers, and onboarding can stay connected.", href: "/for-companies" }, { title: "The link between offer, onboarding, and payroll", text: "Why employee operations are stronger when the accepted hiring record arrives with the right context.", href: "/hr-platform" }];
  return <MarketingLayout><SEO {...meta} structuredData={webPageSchema({ name: meta.title, description: meta.description, path: meta.path })} /><section className="marketing-container marketing-inner-hero"><span className="eyebrow">RESOURCES</span><h1>Practical guidance for the work around hiring and HR.</h1><p>Explore how Candidora approaches candidate journeys, recruitment handoffs, agency delivery, and employee operations.</p></section><section className="marketing-container resource-grid">{resources.map((resource) => <article className="resource-card" key={resource.title}><span className="marketing-icon"><FileText /></span><h2>{resource.title}</h2><p>{resource.text}</p><Link to={resource.href}>Read the overview <ArrowRight size={15} /></Link></article>)}</section></MarketingLayout>;
}

const faqs = [
  ["What is Candidora?", "Candidora is a role-based platform for candidates, companies, recruitment agencies, recruiters, and HR teams. It connects candidate work, hiring decisions, employee operations, payroll preparation, and compliance without making private records public."],
  ["Can candidates browse jobs without signing in?", "Yes. Active public job postings are available in the jobs area. A candidate workspace is required to save roles, manage profile details, prepare applications, and track progress."],
  ["Are private candidate and employee records public?", "No. Profiles, resumes, applications, messages, payroll records, employee information, and internal dashboards stay behind authentication and role-based permissions."],
  ["Does Candidora submit job applications automatically?", "No. Candidora helps candidates prepare and track their work, but the external application step remains explicit so the candidate stays in control."],
  ["Can companies manage HR workflows too?", "Yes. Company hiring can continue into onboarding, employee records, attendance, leave, performance, payroll preparation, statutory work, and exit management through the HR workspace."],
  ["How do I get started?", "Create a candidate workspace or contact our team to discuss company hiring, agency delivery, HR operations, payroll preparation, or compliance requirements."],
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
  return <MarketingLayout><SEO {...meta} robots="index,follow" structuredData={webPageSchema({ name: meta.title, description: meta.description, path: meta.path })} /><section className="marketing-container legal-page"><span className="eyebrow">{privacy ? "PRIVACY" : "TERMS OF USE"}</span><h1>{privacy ? "Private records deserve a clear boundary." : "Use Candidora with care for the people and records in your workflow."}</h1><p className="legal-lede">{privacy ? "This overview explains how public pages and authenticated workspaces are intended to behave. The deployed privacy policy and account-specific notices govern your use of the service." : "These plain-language points explain the responsibilities that come with using Candidora. The deployed terms presented at account creation govern your agreement with the service."}</p><h2>{privacy ? "Public and private by design" : "Responsible use"}</h2><p>{privacy ? "Public marketing pages and eligible public jobs may be discovered by search engines. Candidate profiles, resumes, applications, messages, employee information, payroll data, and internal company or agency records belong in authenticated, permissioned workflows." : "Only upload information you are authorized to use. Do not bypass access controls, misrepresent a role or candidate, or expose another person’s private data."}</p><h2>{privacy ? "Data minimization" : "Your account"}</h2><p>{privacy ? "We aim to collect and expose only the information needed for the workflow. Public job projections omit internal applications, recruiter notes, employee records, payroll details, and account information." : "Keep your credentials secure, review the permissions attached to your workspace, and keep the information you provide accurate."}</p><h2>{privacy ? "Questions and requests" : "Questions"}</h2><p>{emailForLegal()}</p></section></MarketingLayout>;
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
  return <div className="public-jobs-search"><Search size={18} /><input aria-label="Search public jobs" placeholder="Search by title, company, or location" value={query} onChange={(event) => setQuery(event.target.value)} /><Link className="button primary" to="/login">Create a candidate workspace <ArrowUpRight size={15} /></Link></div>;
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
  return <MarketingLayout><SEO title="Public jobs | Candidora" description="Browse active public roles from companies and agencies using Candidora." canonicalPath="/jobs" structuredData={schema} /><section className="marketing-container marketing-inner-hero public-jobs-hero"><span className="eyebrow">PUBLIC JOBS</span><h1>Find your next role with the details in view.</h1><p>Browse active public roles. Create a candidate workspace to save opportunities, prepare your application, and track your progress.</p><form onSubmit={submitQuery}><PublicJobsHeader query={query} setQuery={setQuery} /></form></section><section className="marketing-container public-jobs-section"><div className="public-jobs-toolbar"><strong>{total} active roles</strong><select aria-label="Filter by work mode" value={workMode} onChange={(event) => { const next = new URLSearchParams(params); if (event.target.value) next.set("work_mode", event.target.value); else next.delete("work_mode"); setParams(next); }}><option value="">All work modes</option><option value="Remote">Remote</option><option value="Hybrid">Hybrid</option><option value="Onsite">On-site</option></select></div>{loading ? <div className="public-jobs-empty">Loading public roles…</div> : error ? <div className="public-jobs-empty" role="alert">{error}</div> : rows.length ? <div className="public-job-grid">{rows.map((job) => <article className="public-job-card" key={job.id}><div className="public-job-card-top"><span className="marketing-icon"><BriefcaseBusiness size={19} /></span><small>{job.company}</small></div><h2><Link to={job.canonical_path}>{job.title}</Link></h2><p className="public-job-meta">{job.location || "Location not listed"} · {job.details?.work_mode || "Work mode not listed"}</p><p>{job.description}</p><div className="public-job-card-bottom"><span>{job.details?.employment_type || "Role"}</span><Link to={job.canonical_path}>View role <ArrowRight size={15} /></Link></div></article>)}</div> : <div className="public-jobs-empty"><CircleHelp size={26} /><h2>No roles match your search.</h2><p>Try a broader title, company, or location.</p></div>}</section></MarketingLayout>;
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
