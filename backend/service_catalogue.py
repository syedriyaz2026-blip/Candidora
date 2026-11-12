"""Authoritative enterprise service catalogue seed and projections.

The catalogue is intentionally capability-level. Operational records remain in
their bounded domain tables, while this layer gives the platform one shared
identity for service discovery, activation, entitlements, and SEO content.
"""

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend import models as m


def _entry(code, name, slug, description, features, customers, *, pricing="CUSTOM", icon="layers", deps=None):
    return {
        "module_code": code,
        "name": name,
        "slug": slug,
        "description": description,
        "features": features,
        "target_customers": customers,
        "pricing_model": pricing,
        "icon": icon,
        "dependencies": deps or [],
    }


CATALOGUE = [
    _entry(
        "M01",
        "Recruitment & Talent Acquisition",
        "recruitment-talent-acquisition",
        "Plan, source, assess, interview, select, and onboard talent through one accountable hiring workflow.",
        [
            "Permanent, contingent, executive, technical, non-technical, campus, remote, and international recruitment",
            "Job requirements, approvals, publishing, sourcing, resume parsing, matching, screening, and duplicate detection",
            "Skills, aptitude, technical, communication, video, and AI-assisted interviews with human review",
            "Offer management, background verification, candidate onboarding, placement tracking, SLA, and recruitment analytics",
        ],
        ["Companies", "Recruiters", "Agencies"],
        icon="briefcase",
        deps=["identity", "workflow-engine"],
    ),
    _entry(
        "M02",
        "Staffing & Workforce Solutions",
        "staffing-workforce-solutions",
        "Manage flexible staffing from client requirement through deployment, allocation, renewal, replacement, and redeployment.",
        [
            "IT, general, non-IT, blue-collar, white-collar, temporary, permanent, contract, and project staffing",
            "Staff augmentation, employee leasing, third-party payroll, remote and virtual workforce models",
            "Deployment, allocation, bench, utilisation, forecasting, replacement, renewal, and redeployment",
        ],
        ["Staffing firms", "Companies", "Workforce managers"],
        pricing="USAGE",
        icon="users",
        deps=["recruitment-talent-acquisition", "payroll-management"],
    ),
    _entry(
        "M03",
        "HRMS & Employee Management",
        "hrms-employee-management",
        "Carry the hire into a structured, self-service employee lifecycle from preboarding to exit.",
        [
            "Employee master, hierarchy, department, designation, location, cost centre, project and client allocation",
            "Preboarding, onboarding, probation, confirmation, promotion, transfers, salary revisions, and contract changes",
            "Resignation, termination, retirement, exit clearance, full and final settlement, and experience letters",
            "Leave, attendance, helpdesk, grievances, documents, policies, announcements, approvals, and employee self-service",
        ],
        ["HR teams", "Employees", "Organisation admins"],
        pricing="PER_EMPLOYEE",
        icon="id-card",
        deps=["recruitment-talent-acquisition", "attendance-workforce-management"],
    ),
    _entry(
        "M04",
        "Payroll Management",
        "payroll-management",
        "Prepare deterministic, traceable payroll across companies, establishments, calendars, and salary structures.",
        [
            "Salary structures, CTC, earnings, deductions, allowances, reimbursements, incentives, bonuses, overtime, and shift allowance",
            "Attendance and leave integration, loss of pay, arrears, loans, advances, tax, TDS, PF, ESI, LWF, gratuity, and leave encashment",
            "Approval, locking, authorised reopening, reconciliation, payslips, reports, bank files, payment tracking, and failed-payment handling",
        ],
        ["Payroll teams", "HR teams", "Finance teams"],
        pricing="PAYROLL_RUN",
        icon="wallet",
        deps=["hrms-employee-management", "attendance-workforce-management", "statutory-compliance"],
    ),
    _entry(
        "M05",
        "Statutory & Labour Law Compliance",
        "statutory-compliance",
        "Coordinate effective-dated compliance rules, obligations, evidence, filings, notices, and risk without inventing legal outcomes.",
        [
            "EPF, ESI, professional tax, LWF, TDS, wages, bonus, gratuity, maternity, working hours, overtime, shops, factories, CLRA, migrant workmen, and labour codes",
            "Company, establishment, state, and rule-version applicability configuration",
            "Due dates, calendars, checklists, challans, returns, filing and payment tracking, acknowledgements, certificates, inspections, notices, risk, penalties, reminders, and escalations",
        ],
        ["Compliance teams", "HR teams", "Principal employers", "Contractors"],
        pricing="PER_ESTABLISHMENT",
        icon="shield-check",
        deps=["payroll-management", "contract-document-management"],
    ),
    _entry(
        "M06",
        "Statutory Register Automation",
        "statutory-register-automation",
        "Generate approved payroll, employee, attendance, wage, leave, contractor, factory, and state-specific registers with processing history.",
        [
            "Excel upload, template management, dynamic and AI-assisted mapping, mandatory validation, and versioned approvals",
            "Company, deputed company, establishment, month, year, and financial-year configuration",
            "Duplicate and missing-value detection, reconciliation, register generation, approval, Excel/PDF export, reprocessing, errors, history, audit, and role-based download",
        ],
        ["Compliance teams", "Payroll teams", "Auditors"],
        pricing="PER_REGISTER",
        icon="table-2",
        deps=["payroll-management", "statutory-compliance"],
    ),
    _entry(
        "M07",
        "Vendor & Contractor Management",
        "vendor-contractor-management",
        "Onboard, verify, monitor, and pay vendors and contractors with evidence-led compliance controls.",
        [
            "Vendor registration, verification, onboarding, agreements, contractor employees, licences, and documentation",
            "Monthly compliance submissions, EPF, ESI, wage and attendance verification",
            "Invoices, payments, performance, risk, ratings, SLAs, expiry notifications, suspension, and reactivation",
        ],
        ["Principal employers", "Procurement", "Compliance teams", "Vendors"],
        pricing="PER_VENDOR",
        icon="building-2",
        deps=["statutory-compliance", "audit-management"],
    ),
    _entry(
        "M08",
        "Audit Management",
        "audit-management",
        "Plan, evidence, review, remediate, and close statutory, labour, payroll, vendor, factory, HR, and client audits.",
        [
            "Audit planning, scheduling, auditor allocation, checklists, document requests, evidence uploads, extraction, and verification",
            "Observations, findings, risk classification, corrective action plans, auditor/vendor/client responses, and re-audits",
            "Final reports, closure, approval-based reopening, submission locks, closure locks, and unlock history",
        ],
        ["Auditors", "Compliance teams", "Clients", "Vendors"],
        pricing="PER_AUDIT",
        icon="clipboard-check",
        deps=["vendor-contractor-management", "statutory-compliance"],
    ),
    _entry(
        "M09",
        "Client & Corporate Account Management",
        "client-corporate-account-management",
        "Keep client organisations, companies, establishments, agreements, pricing, subscriptions, allocations, and profitability connected.",
        [
            "Registration, verification, corporate profiles, hierarchy, companies, branches, locations, contacts, and onboarding",
            "MSA, SOW, SLA, pricing, subscriptions, activation, client configurations, headcount and employee allocation",
            "Client payroll, compliance, invoices, renewals, profitability, support, and satisfaction",
        ],
        ["Service providers", "Enterprise clients", "Account managers"],
        pricing="CUSTOM",
        icon="landmark",
        deps=["contract-document-management", "finance-accounting-billing"],
    ),
    _entry(
        "M10",
        "Agency & Recruitment Partner Management",
        "agency-recruitment-partner-management",
        "Give recruitment partners a governed route from verification and assignment to consented submission, placement, and billing.",
        [
            "Agency onboarding, verification, subscriptions, recruiter accounts, assignments, and job distribution",
            "Candidate submissions, ownership, duplicate checks, interviews, placements, commission, invoices, and payments",
            "Agency ratings, performance, SLA, agreements, renewal, and client collaboration",
        ],
        ["Recruitment agencies", "Recruiters", "Companies"],
        pricing="PER_RECRUITER",
        icon="network",
        deps=["recruitment-talent-acquisition", "client-corporate-account-management"],
    ),
    _entry(
        "M11",
        "GCC & Nano-GCC Management",
        "gcc-nano-gcc-management",
        "Move from GCC consultation and feasibility through setup, staffing, operations, cost management, and BOT transition.",
        [
            "Consultation, feasibility, India market research, location strategy, planning, establishment, and infrastructure",
            "Leadership hiring, workforce planning, talent mapping, staffing, payroll, HR operations, and statutory compliance",
            "Cost management, performance reporting, Nano-GCC as a Service, BOT, international expansion, and cross-border workforce",
        ],
        ["Global companies", "GCC leaders", "Founders", "Investors"],
        pricing="PROJECT",
        icon="globe-2",
        deps=["client-corporate-account-management", "global-recruitment"],
    ),
    _entry(
        "M12",
        "Global & International Recruitment",
        "global-recruitment",
        "Support country-aware recruitment, mobility, immigration documents, relocation, and expatriate assignments.",
        [
            "Overseas sourcing, country-wise jobs and rules, global talent databases, Japan-focused and bilingual recruitment",
            "Visa, work permit, immigration documents, international onboarding, employment workflows, and relocation",
            "Expatriate management, assignment tracking, contracts, and language proficiency assessment",
        ],
        ["Global employers", "Mobility teams", "Candidates"],
        pricing="PER_PLACEMENT",
        icon="plane",
        deps=["recruitment-talent-acquisition", "contract-document-management"],
    ),
    _entry(
        "M13",
        "Training & Learning Management",
        "training-learning-management",
        "Build skills with catalogues, courses, learning paths, assessments, attendance, certification, and effectiveness reporting.",
        [
            "Training catalogues, programmes, technical, soft-skills, leadership, compliance, online, video, and learning paths",
            "AI-assisted recommendations, skill assessments, trainer management, attendance, completion, and certificates",
            "Employee learning history, cost management, and training effectiveness reporting",
        ],
        ["L&D teams", "Employees", "Managers"],
        pricing="PER_EMPLOYEE",
        icon="graduation-cap",
        deps=["hrms-employee-management", "performance-talent-management"],
    ),
    _entry(
        "M14",
        "Apprenticeship Management",
        "apprenticeship-management",
        "Manage NAPS, NATS, apprentice sourcing, eligibility, agreements, training, stipends, reimbursements, and completion.",
        [
            "Apprentice sourcing, registration, eligibility, agreements, training plans, attendance, and evaluation",
            "Stipend calculation and processing, reimbursement tracking, assessment, certification, and completion",
            "Apprentice conversion and officially authorised government portal integration",
        ],
        ["Employers", "Training teams", "Apprentices"],
        pricing="PER_APPRENTICE",
        icon="book-open",
        deps=["training-learning-management", "attendance-workforce-management"],
    ),
    _entry(
        "M15",
        "Attendance & Workforce Management",
        "attendance-workforce-management",
        "Capture attendance and workforce time through configured devices, shifts, leave, timesheets, and analytics.",
        [
            "Biometric, mobile, GPS, geofencing, QR, web, shift scheduling, rotation, holidays, and weekly offs",
            "Overtime, late arrivals, early departures, missing punches, regularisation, leave, and timesheets",
            "Project/client attendance, workforce scheduling, utilisation, and attendance analytics",
        ],
        ["Workforce teams", "HR teams", "Employees", "Managers"],
        pricing="PER_EMPLOYEE",
        icon="clock-3",
        deps=["hrms-employee-management"],
    ),
    _entry(
        "M16",
        "Performance & Talent Management",
        "performance-talent-management",
        "Make goals, reviews, competency, career, succession, and promotion decisions visible and evidence-led.",
        [
            "KPI, OKR, employee goals, annual, quarterly, 360-degree, self, manager, and competency assessments",
            "Performance improvement plans, skill-gap analysis, career and succession planning",
            "Promotion, increment workflows, talent analytics, and review history",
        ],
        ["HR teams", "Managers", "Employees"],
        pricing="PER_EMPLOYEE",
        icon="trending-up",
        deps=["hrms-employee-management", "training-learning-management"],
    ),
    _entry(
        "M17",
        "Employee Benefits & Insurance",
        "employee-benefits-insurance",
        "Administer benefit eligibility, enrolment, renewals, claims, reimbursements, and utilisation across the employee journey.",
        [
            "Medical, life, accident, dependent, enrolment, renewals, claims, and reimbursements",
            "Meal, transport, travel, flexible benefits, gratuity administration, eligibility, and utilisation",
        ],
        ["HR teams", "Employees", "Benefits providers"],
        pricing="PER_EMPLOYEE",
        icon="heart-pulse",
        deps=["hrms-employee-management", "payroll-management"],
    ),
    _entry(
        "M18",
        "Finance, Accounting & Billing",
        "finance-accounting-billing",
        "Connect service pricing, placement and staffing fees, payroll/compliance/GCC billing, invoices, payments, and profitability.",
        [
            "Client, recruitment, staffing, payroll service, compliance, GCC, project, and recurring billing",
            "GST, credit/debit notes, receivables, payables, vendor invoices, expenses, POs, bank reconciliation, and payment tracking",
            "Cost centres, P&L, client/service profitability, revenue forecasting, cash flow, and accounting integrations",
        ],
        ["Finance teams", "Account managers", "Service providers"],
        pricing="TRANSACTION",
        icon="receipt",
        deps=["client-corporate-account-management", "contract-document-management"],
    ),
    _entry(
        "M19",
        "Contract & Document Management",
        "contract-document-management",
        "Keep agreements, evidence, signatures, versions, expiry, notices, cases, and repositories controlled and searchable.",
        [
            "Employment, client, vendor, agency, contractor agreements, NDAs, MSA, and SOW",
            "Renewals, digital signatures, e-signatures, verification, versioning, and expiry tracking",
            "Legal notices, case management, document repository, retention, and access history",
        ],
        ["All enterprise users", "Legal teams", "Operations"],
        pricing="PER_DOCUMENT",
        icon="file-signature",
        deps=["identity", "audit-management"],
    ),
    _entry(
        "M20",
        "IT, Offshore & Managed Services",
        "it-offshore-managed-services",
        "Deliver technology staffing, offshore development, managed operations, support, assets, SLAs, and project billing.",
        [
            "IT staffing, resource augmentation, offshore development, managed technology, and project management",
            "Application, infrastructure, cloud, helpdesk, incident, problem, change, and asset management",
            "Technology resource allocation, SLA management, and project billing",
        ],
        ["Technology leaders", "GCCs", "Product teams"],
        pricing="PROJECT",
        icon="server-cog",
        deps=["staffing-workforce-solutions", "finance-accounting-billing"],
    ),
    _entry(
        "M21",
        "Outplacement & Career Transition",
        "outplacement-career-transition",
        "Support people through career transition with skills, coaching, matching, applications, connections, and placement tracking.",
        [
            "Career transition, resume building, AI enhancement, career assessment, counselling, and mock interviews",
            "Skill-gap analysis, job matching, application tracking, employer connections, and placement tracking",
            "Transition reports and outcome visibility",
        ],
        ["Employers", "Candidates", "Career coaches"],
        pricing="PER_CANDIDATE",
        icon="route",
        deps=["recruitment-talent-acquisition", "training-learning-management"],
    ),
    _entry(
        "M22",
        "Patient Support Programme",
        "patient-support-programme",
        "Coordinate patient enrolment, cases, communication, appointments, adherence, education, documents, and reporting.",
        [
            "Patient enrolment, programme management, support cases, communication, and appointment coordination",
            "Treatment adherence reminders, patient education, document management, and programme reporting",
        ],
        ["Healthcare teams", "Programme operators", "Patients"],
        pricing="PER_CASE",
        icon="heart-handshake",
        deps=["contract-document-management", "customer-support-knowledge-management"],
    ),
    _entry(
        "M23",
        "Zoho Consulting & Business Applications",
        "zoho-consulting-business-applications",
        "Plan, implement, integrate, and operate Zoho applications across CRM, HR, recruiting, finance, support, analytics, and workflow.",
        [
            "Zoho CRM, CRM Plus, People, Recruit, Payroll where supported, Expense, Desk, Analytics, Books, Creator, Projects, People Plus, and Zoho One",
            "Discovery, configuration, migration, integration, training, governance, and managed support",
        ],
        ["SMBs", "Operations teams", "Digital transformation leaders"],
        pricing="PROJECT",
        icon="blocks",
        deps=["crm-sales-business-development", "it-offshore-managed-services"],
    ),
    _entry(
        "M24",
        "CRM, Sales & Business Development",
        "crm-sales-business-development",
        "Turn enquiries into governed sales pipelines with follow-ups, proposals, contracts, renewals, and service recommendations.",
        [
            "Lead acquisition, enquiry, prospect, pipeline, sales activities, follow-ups, email, and calls",
            "Proposal and quotation generation, service recommendations, contract conversion, and commissions",
            "Forecasting, retention, and renewal opportunities",
        ],
        ["Sales teams", "Account managers", "Service providers"],
        pricing="PER_USER",
        icon="funnel",
        deps=["client-corporate-account-management", "finance-accounting-billing"],
    ),
    _entry(
        "M25",
        "Customer Support & Knowledge Management",
        "customer-support-knowledge-management",
        "Resolve client, employee, candidate, vendor, agency, payroll, HR, compliance, and recruitment questions with SLA visibility.",
        [
            "Tickets, categorisation, automatic assignment, escalation, SLA, resolution, and feedback",
            "AI chatbot and voice assistant with human escalation",
            "Knowledge base and FAQ management",
        ],
        ["Support teams", "Clients", "Employees", "Candidates"],
        pricing="PER_USER",
        icon="headphones",
        deps=["crm-sales-business-development", "ai-agents-autonomous-operations"],
    ),
    _entry(
        "M26",
        "Business Intelligence & Analytics",
        "business-intelligence-analytics",
        "Give leaders governed insight across recruitment, staffing, HR, payroll, compliance, finance, GCC, learning, sales, and support.",
        [
            "Recruitment, staffing, HR, payroll, compliance, registers, vendors, audits, finance, GCC, training, apprenticeships, sales, clients, agencies, performance, and support",
            "Real-time KPIs, historical, scheduled, custom, Excel/PDF, trend, cost, forecast, exception, and executive dashboards",
            "AI-generated summaries with source and permission boundaries",
        ],
        ["Executives", "Operations teams", "Analysts"],
        pricing="CUSTOM",
        icon="bar-chart-3",
        deps=["workflow-engine", "contract-document-management"],
    ),
    _entry(
        "M27",
        "AI Agents & Autonomous Business Operations",
        "ai-agents-autonomous-operations",
        "Automate bounded business tasks with explicit tools, approvals, validations, logs, usage limits, and execution history.",
        [
            "Defined responsibilities, allowed tools, restricted permissions, input/output validation, logging, and error handling",
            "Human approval configuration, usage limits, execution history, and performance metrics",
            "AI assistance for documents, support, matching, recommendations, and reports; restricted operations always remain approval-gated",
        ],
        ["Operations teams", "Admins", "Executives"],
        pricing="USAGE",
        icon="bot",
        deps=["workflow-engine", "business-intelligence-analytics"],
    ),
]


SERVICE_RELATIONSHIP_TYPES = {"CONNECTED_TO", "DEPENDS_ON"}

RELATIONSHIP_NOTICE = (
    "Catalogue relationships describe discovery and declared dependencies only. "
    "They do not verify operational integration, data exchange, or provider availability."
)
ACTIVATION_NOTICE = (
    "Activation records a service entitlement only. It does not provision a workspace, "
    "connect providers, execute workflows, or grant domain permissions."
)


class ActivationInput(BaseModel):
    """Only preferences are accepted; tenant, permission and billing scope are server-owned."""

    model_config = ConfigDict(extra="forbid")
    region: str | None = Field(
        default=None,
        min_length=2,
        max_length=2,
        pattern=r"^[A-Za-z]{2}$",
        description="Optional two-letter region preference; does not configure statutory rules or providers.",
    )

    @field_validator("region")
    @classmethod
    def normalize_region(cls, value):
        return value.upper() if value else value


def _availability(summary, gap, *screens, api_only=False):
    return {
        "status": "PARTIAL_UI" if screens else "API_ONLY" if api_only else "CATALOGUE_ONLY",
        "summary": summary,
        "gap": gap,
        "screens": [{"label": label, "path": path} for label, path in screens],
    }


# Explicit inventory of implemented React screens and bounded APIs, independent
# of the seeded capability graph. Keep this evidence list in sync with routes.
# HR tabs currently use local state, so links open /hr rather than invented URLs.
MODULE_AVAILABILITY = {
    "M01": _availability(
        "Jobs, applications, company hiring and agency recruitment screens.",
        "The full catalogue scope, including external background verification, is not implemented by activation.",
        ("Jobs", "/jobs"),
        ("Company hiring", "/company"),
        ("Agency recruitment", "/agency"),
    ),
    "M02": _availability(
        "Employee project allocations, transfers and release records in HR.",
        "No complete staffing deployment, bench, forecasting or redeployment workspace.",
        ("HR workspace — People", "/hr"),
    ),
    "M03": _availability(
        "Employee records, organisation, documents, approvals, exits and self-service.",
        "The full lifecycle capability list is broader than these screens.",
        ("HR workspace — People", "/hr"),
        ("Employee self-service", "/people/self-service"),
    ),
    "M04": _availability(
        "Salary structures, payroll calculation, review and exports.",
        "Payment-provider execution and the full payroll catalogue scope are not supplied by activation.",
        ("HR workspace — Salary & payroll", "/hr"),
    ),
    "M05": _availability(
        "Statutory configuration, law details, locations, holidays, compliance reviews and PF batches/downloads.",
        "No verified government portal filing integration; coverage remains bounded to implemented rules and records.",
        ("HR workspace — Compliance", "/hr"),
        ("HR workspace — Salary & payroll", "/hr"),
    ),
    "M06": _availability(
        "Register and upload-template configuration, payroll register and report catalogue screens; statutory preview/export APIs.",
        "No complete register mapping, approval and reprocessing UI for every declared register.",
        ("HR workspace — Compliance", "/hr"),
        ("HR workspace — Salary & payroll", "/hr"),
        ("HR workspace — Reports", "/hr"),
    ),
    "M07": _availability(
        "Vendor audit register with vendor creation, review, finalization, activities and comments.",
        "No complete contractor workforce, vendor invoicing or payment workspace.",
        ("HR workspace — Audit", "/hr"),
    ),
    "M08": _availability(
        "Vendor review, audit activities, decisions, comments and finalization; separate HR audit logs.",
        "No complete audit planning, scheduling, CAPA and re-audit workspace for every audit type.",
        ("HR workspace — Audit", "/hr"),
    ),
    "M09": _availability(
        "Company profiles, hiring and agency client contracts.",
        "No complete corporate account profitability, establishment and service-delivery workspace.",
        ("Company workspace", "/company"),
        ("Companies", "/companies"),
    ),
    "M10": _availability(
        "Agency members, assignments, submissions, placements, contracts and invoices.",
        "Catalogue activation does not verify payment-provider settlement.",
        ("Agency workspace", "/agency"),
    ),
    "M11": _availability("Catalogue definition.", "No GCC feasibility, setup or BOT transition workspace."),
    "M12": _availability(
        "Catalogue definition; general recruitment exists separately.",
        "No dedicated mobility, visa, immigration or expatriate operations workspace.",
    ),
    "M13": _availability(
        "Catalogue definition; hiring assessments exist separately.",
        "No course delivery, learning paths or training certification workspace.",
    ),
    "M14": _availability(
        "Catalogue definition.", "No apprenticeship agreements, stipend or government reimbursement workspace."
    ),
    "M15": _availability(
        "Attendance import, shifts, time tracking, self-service clocking, leave policies and requests.",
        "No verified biometric/device, GPS or geofencing integration.",
        ("HR workspace — Attendance & leave", "/hr"),
        ("Employee self-service", "/people/self-service"),
    ),
    "M16": _availability(
        "Performance cycles and employee reviews.",
        "No complete OKR, succession planning or talent analytics suite.",
        ("HR workspace — Performance", "/hr"),
    ),
    "M17": _availability(
        "Employee insurance coverage, family details and local insurance finalization.",
        "No verified insurer integration or full claims and renewal workspace.",
        ("HR workspace — People / Benefits", "/hr"),
    ),
    "M18": _availability(
        "Platform subscriptions and invoices, agency billing records and HR purchase orders.",
        "No general ledger, full accounting suite or verified paid checkout.",
        ("Billing & subscription", "/billing"),
        ("Agency invoices", "/agency"),
        ("HR workspace — People / Purchase orders", "/hr"),
    ),
    "M19": _availability(
        "Employee documents and company/agency contract records.",
        "No verified e-signature provider or complete legal case management.",
        ("HR workspace — Documents", "/hr"),
        ("Company contracts", "/company"),
        ("Agency contracts", "/agency"),
    ),
    "M20": _availability(
        "Catalogue definition.", "No managed-services project, asset, incident or change-management workspace."
    ),
    "M21": _availability(
        "Resume, job discovery and application tracking tools.",
        "No dedicated employer outplacement programme or coaching workflow.",
        ("Resumes", "/resumes"),
        ("Applications", "/applications"),
    ),
    "M22": _availability("Catalogue definition.", "No patient enrolment, adherence or clinical programme workspace."),
    "M23": _availability("Catalogue definition.", "No verified Zoho connector or consulting delivery workspace."),
    "M24": _availability(
        "Administrative lead capture, follow-up and conversion records.",
        "No complete opportunity pipeline, quotations or sales forecasting suite.",
        ("Lead administration", "/admin/leads"),
    ),
    "M25": _availability(
        "Candidate and employee support tickets, replies, scoped administration, assignment, status transitions and audit history.",
        "No SLA automation, escalation, knowledge-base publishing, feedback or voice assistant.",
        ("My support tickets", "/support"),
        ("Support queue", "/admin/support"),
    ),
    "M26": _availability(
        "Recruitment dashboards, HR workforce reports and platform metrics.",
        "No unified BI coverage across all 27 modules.",
        ("Dashboard", "/dashboard"),
        ("HR workspace — Reports", "/hr"),
        ("Platform dashboard", "/admin/platform"),
    ),
    "M27": _availability(
        "Bounded job automation, schedules and workflow inspection.",
        "No autonomous execution of every catalogue service; provider availability is separately controlled.",
        ("Automation", "/automation"),
        ("Schedules", "/scheduler"),
        ("Workflow governance", "/admin/platform/workflows"),
    ),
}


def _relationship_values(source, target, relationship_type, *, rationale, metadata=None):
    return {
        "source_service_id": source.id,
        "target_service_id": target.id,
        "relationship_type": relationship_type,
        "status": "ACTIVE",
        "rationale": rationale,
        "metadata_json": metadata or {},
    }


def catalogue_nodes():
    for entry in CATALOGUE:
        category_slug = f"module-{entry['module_code'].lower()}"
        yield (
            {
                "node_type": "CATEGORY",
                "parent_id": None,
                "slug": category_slug,
                "name": entry["name"],
                "module_code": entry["module_code"],
                "description": entry["description"],
                "icon": entry["icon"],
                "public_path": f"/services/{entry['slug']}",
                "features": [],
                "target_customers": entry["target_customers"],
                "pricing_model": entry["pricing_model"],
                "is_public": True,
                "sort_order": int(entry["module_code"][1:]),
            },
            entry,
        )


def seed_service_catalogue(db: Session) -> dict:
    created = 0
    node_count = 0
    relationship_created = 0
    relationship_count = 0

    def upsert(values):
        nonlocal created, node_count
        row = db.scalar(
            select(m.ServiceCatalogueItem).where(
                m.ServiceCatalogueItem.node_type == values["node_type"],
                m.ServiceCatalogueItem.slug == values["slug"],
            )
        )
        if not row:
            row = m.ServiceCatalogueItem(**values)
            db.add(row)
            db.flush()
            created += 1
        else:
            for key, value in values.items():
                setattr(row, key, value)
        node_count += 1
        return row

    services_by_slug = {}
    for category_values, entry in catalogue_nodes():
        category = upsert(category_values)
        service_values = {
            "parent_id": category.id,
            "node_type": "SERVICE",
            "module_code": entry["module_code"],
            "name": entry["name"],
            "slug": entry["slug"],
            "description": entry["description"],
            "icon": entry["icon"],
            "public_path": f"/services/{entry['slug']}",
            "features": entry["features"],
            "deliverables": [
                "Configured service workspace",
                "Approval-ready workflow history",
                "Operational reports and exports",
            ],
            "eligibility": ["Active account", "Required role permission", "Configured organisation or service scope"],
            "target_customers": entry["target_customers"],
            "pricing_model": entry["pricing_model"],
            "subscription_plans": ["FREE_TRIAL", "PROFESSIONAL", "ENTERPRISE"],
            "configuration": {
                "version": 1,
                "source": "master-development-directive",
                "module_code": entry["module_code"],
            },
            "required_documents": ["Service agreement", "Organisation configuration"],
            "required_workflows": [
                "Request → configuration → approval → activation",
                "Operational event → task → audit trail",
            ],
            "sla": {"model": "CONFIGURABLE", "requires_service_owner": True},
            "dependencies": entry["dependencies"],
            "permissions": ["catalog.read", "catalog.activate"],
            "activation_rules": {
                "requires_active_subscription": True,
                "requires_authorised_actor": True,
                "sensitive_actions_need_approval": True,
            },
            "renewal_rules": {"review_before_expiry_days": 30, "preserve_history": True},
            "is_public": True,
            "sort_order": int(entry["module_code"][1:]),
        }
        service = upsert(service_values)
        services_by_slug[entry["slug"]] = service
        for feature_index, feature in enumerate(entry["features"], start=1):
            subservice = upsert(
                {
                    "parent_id": service.id,
                    "node_type": "SUBSERVICE",
                    "module_code": entry["module_code"],
                    "name": feature,
                    "slug": f"{entry['slug']}-subservice-{feature_index}",
                    "description": f"{feature} within {entry['name']}.",
                    "public_path": service.public_path,
                    "features": [feature],
                    "target_customers": entry["target_customers"],
                    "is_public": True,
                    "sort_order": feature_index,
                }
            )
            feature_node = upsert(
                {
                    "parent_id": subservice.id,
                    "node_type": "FEATURE",
                    "module_code": entry["module_code"],
                    "name": feature,
                    "slug": f"{entry['slug']}-feature-{feature_index}",
                    "description": f"Configured capability: {feature}.",
                    "public_path": service.public_path,
                    "features": [feature],
                    "target_customers": entry["target_customers"],
                    "is_public": True,
                    "sort_order": feature_index,
                }
            )
            for workflow_index, workflow in enumerate(
                [
                    "Request → configuration → approval → activation",
                    "Operational event → task → audit trail",
                ],
                start=1,
            ):
                workflow_node = upsert(
                    {
                        "parent_id": feature_node.id,
                        "node_type": "WORKFLOW",
                        "module_code": entry["module_code"],
                        "name": workflow,
                        "slug": f"{entry['slug']}-workflow-{feature_index}-{workflow_index}",
                        "description": f"Governed workflow for {feature}.",
                        "public_path": service.public_path,
                        "required_workflows": [workflow],
                        "is_public": True,
                        "sort_order": workflow_index,
                    }
                )
                for task_index, task in enumerate(("Configure and validate", "Approve and activate"), start=1):
                    task_node = upsert(
                        {
                            "parent_id": workflow_node.id,
                            "node_type": "TASK",
                            "module_code": entry["module_code"],
                            "name": task,
                            "slug": f"{entry['slug']}-task-{feature_index}-{workflow_index}-{task_index}",
                            "description": f"{task} for {feature}.",
                            "public_path": service.public_path,
                            "is_public": True,
                            "sort_order": task_index,
                        }
                    )
                    upsert(
                        {
                            "parent_id": task_node.id,
                            "node_type": "DELIVERABLE",
                            "module_code": entry["module_code"],
                            "name": f"Approved {feature} record",
                            "slug": f"{entry['slug']}-deliverable-{feature_index}-{workflow_index}-{task_index}",
                            "description": f"Traceable deliverable produced by {task.lower()}.",
                            "public_path": service.public_path,
                            "is_public": True,
                            "sort_order": task_index,
                        }
                    )

    def upsert_relationship(values):
        nonlocal relationship_created, relationship_count
        row = db.scalar(
            select(m.ServiceModuleRelationship).where(
                m.ServiceModuleRelationship.source_service_id == values["source_service_id"],
                m.ServiceModuleRelationship.target_service_id == values["target_service_id"],
                m.ServiceModuleRelationship.relationship_type == values["relationship_type"],
            )
        )
        if not row:
            row = m.ServiceModuleRelationship(**values)
            db.add(row)
            db.flush()
            relationship_created += 1
        else:
            for key, value in values.items():
                setattr(row, key, value)
        relationship_count += 1
        return row

    services = [services_by_slug[entry["slug"]] for entry in CATALOGUE]
    for source in services:
        for target in services:
            if source.id == target.id:
                continue
            upsert_relationship(
                _relationship_values(
                    source,
                    target,
                    "CONNECTED_TO",
                    rationale="Related service in the enterprise discovery catalogue; no operational integration is asserted.",
                    metadata={"graph_scope": "catalogue", "bidirectional": True, "semantics": "DISCOVERY_ONLY"},
                )
            )

    for entry in CATALOGUE:
        source = services_by_slug[entry["slug"]]
        for dependency in entry["dependencies"]:
            target = services_by_slug.get(dependency)
            if not target:
                continue
            upsert_relationship(
                _relationship_values(
                    source,
                    target,
                    "DEPENDS_ON",
                    rationale=f"{source.name} declares {target.name} as a design dependency; execution is not verified.",
                    metadata={"dependency_key": dependency, "semantics": "DECLARED_DEPENDENCY"},
                )
            )

    return {
        "created": created,
        "modules": len(CATALOGUE),
        "services": len(CATALOGUE),
        "nodes": node_count,
        "relationships_created": relationship_created,
        "relationships": relationship_count,
        "connected_pairs": len(services) * (len(services) - 1),
    }


def service_projection(row: m.ServiceCatalogueItem, *, children=None):
    result = {
        "id": row.id,
        "node_type": row.node_type,
        "module_code": row.module_code,
        "name": row.name,
        "slug": row.slug,
        "description": row.description,
        "icon": row.icon,
        "image_url": row.image_url,
        "public_path": row.public_path,
        "features": row.features or [],
        "deliverables": row.deliverables or [],
        "eligibility": row.eligibility or [],
        "target_customers": row.target_customers or [],
        "pricing_model": row.pricing_model,
        "subscription_plans": row.subscription_plans or [],
        "configuration": row.configuration or {},
        "required_documents": row.required_documents or [],
        "required_workflows": row.required_workflows or [],
        "sla": row.sla or {},
        "dependencies": row.dependencies or [],
        "permissions": row.permissions or [],
        "activation_rules": row.activation_rules or {},
        "renewal_rules": row.renewal_rules or {},
        "status": row.status,
        "sort_order": row.sort_order,
        "capability_scope": "CATALOGUE_DEFINITION",
        "activation_notice": ACTIVATION_NOTICE,
        "activation_input_schema": ActivationInput.model_json_schema(),
        "availability": MODULE_AVAILABILITY.get(
            row.module_code,
            _availability("Catalogue definition.", "Operational availability has not been inventoried."),
        ),
    }
    if children is not None:
        result["children"] = children
    return result
