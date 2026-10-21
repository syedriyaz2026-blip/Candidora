import { useState } from "react";
import { Building2, CheckCircle2, FileText, HeartPulse, WalletCards, UsersRound } from "lucide-react";
import { Badge, Empty, PageHeader, Panel, useQuery } from "../ui";
import type { Row } from "../api";

type OrgData = { organization: Row | null; units: Row[]; positions: Row[]; employees: Row[] };
type Payroll = { items: Row[] };

export function HRWorkspace() {
  const [tab, setTab] = useState("people");
  const org = useQuery<OrgData>("/hr/organization");
  const people = useQuery<{ items: Row[] }>("/people/employees");
  const approvals = useQuery<{ items: Row[] }>("/hr/approvals");
  const payroll = useQuery<Payroll>("/people/payroll/runs");
  const employees = people.data?.items || org.data?.employees || [];
  const tabs = [
    ["people", "People", UsersRound], ["organization", "Organization", Building2],
    ["approvals", "Approvals", CheckCircle2], ["compliance", "Compliance", FileText],
    ["payroll", "Salary & payroll", WalletCards], ["leave", "Attendance & leave", HeartPulse],
  ] as const;
  return <div className="page-stack">
    <PageHeader eyebrow="PEOPLE OPERATIONS" title="HR command center" description="One connected panel for organization structure, employee lifecycle, approvals, compliance, leave, and payroll."><Badge><UsersRound size={14} /> {employees.length} people</Badge></PageHeader>
    <div className="tabs" role="tablist">{tabs.map(([key, label, Icon]) => <button key={key} className={`tab ${tab === key ? "active" : ""}`} onClick={() => setTab(key)} role="tab"><Icon size={15} /> {label}</button>)}</div>
    {tab === "people" && <Panel title="Employee master" subtitle="Recruitment-to-employee records remain connected.">{employees.length ? <div className="table-wrap"><table><thead><tr><th>Employee number</th><th>Status</th><th>Employment</th><th>Joined</th></tr></thead><tbody>{employees.map((x) => <tr key={x.id}><td>{x.employee_number}</td><td><Badge>{x.status}</Badge></td><td>{x.employment_type}</td><td>{x.joined_at ? new Date(x.joined_at).toLocaleDateString() : "—"}</td></tr>)}</tbody></table></div> : <Empty title="No employees yet" text="Accepted offers can be converted into employee records here." />}</Panel>}
    {tab === "organization" && <><Panel title={org.data?.organization?.name || "Organization structure"} subtitle="Departments, teams, positions, and cost centers.">{org.data?.units?.length ? <div className="table-wrap"><table><thead><tr><th>Name</th><th>Type</th><th>Code</th></tr></thead><tbody>{org.data.units.map((x) => <tr key={x.id}><td>{x.name}</td><td><Badge>{x.unit_type}</Badge></td><td>{x.code || "—"}</td></tr>)}</tbody></table></div> : <Empty title="No units configured" text="Create departments and teams to structure the workforce." />}</Panel><Panel title="Positions" subtitle="Approved positions available to employees.">{org.data?.positions?.length ? org.data.positions.map((x) => <div className="list-row" key={x.id}><span>{x.title}</span><Badge>{x.code}</Badge></div>) : <Empty title="No positions configured" text="Positions will appear after organization setup." />}</Panel></>}
    {tab === "approvals" && <Panel title="Approval center" subtitle="Every approval has an accountable requester, decision, and audit event.">{approvals.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Type</th><th>Target</th><th>Status</th><th>Created</th></tr></thead><tbody>{approvals.data.items.map((x) => <tr key={x.id}><td>{x.request_type}</td><td>{x.target_type} / {x.target_id}</td><td><Badge>{x.status}</Badge></td><td>{new Date(x.created_at).toLocaleDateString()}</td></tr>)}</tbody></table></div> : <Empty title="No pending approvals" text="Offer, leave, salary, and exit decisions will appear here." />}</Panel>}
    {tab === "payroll" && <Panel title="Salary register & payroll" subtitle="Payroll periods and approval status are scoped to your organization.">{payroll.data?.items?.length ? <div className="table-wrap"><table><thead><tr><th>Period</th><th>Status</th><th>Totals</th></tr></thead><tbody>{payroll.data.items.map((x) => <tr key={x.id}><td>{new Date(x.period_start).toLocaleDateString()} – {new Date(x.period_end).toLocaleDateString()}</td><td><Badge>{x.status}</Badge></td><td>{JSON.stringify(x.totals || {})}</td></tr>)}</tbody></table></div> : <Empty title="No payroll runs" text="Create a payroll period after salary structures are approved." />}</Panel>}
    {(tab === "compliance" || tab === "leave") && <Panel title={tab === "compliance" ? "Compliance center" : "Attendance & leave"} subtitle="The connected APIs are ready for policy, document, attendance, and leave workflows."><div className="metric-grid"><div className="metric-card"><span>{tab === "compliance" ? "Document status" : "Leave requests"}</span><strong>Ready</strong><small>Organization-scoped records</small></div><div className="metric-card"><span>Audit trail</span><strong>Enabled</strong><small>Every decision is traceable</small></div></div></Panel>}
  </div>;
}
