import { useState } from "react";
import type { KeyboardEvent } from "react";
import { send } from "../api";
import { UsersRound } from "lucide-react";
import { Badge, Button, Empty, PageHeader, Panel, useAction, useQuery } from "../ui";
import type { Row } from "../api";
import { PayrollRegister } from "../components/PayrollRegister";
import { SelfServiceSummary } from "../components/SelfServiceSummary";
import { PerformanceReviewQueue } from "../components/PerformanceReviewQueue";
import { SelfServiceExitRequest } from "../components/SelfServiceExitRequest";
import { AttendanceReport } from "../components/AttendanceReport";
import { EmployeeDirectory } from "../components/EmployeeDirectory";
import { EmployeeProfileEditor } from "../components/EmployeeProfileEditor";
import { PerformanceReviewEditor } from "../components/PerformanceReviewEditor";
import { SelfServiceLeaveBalances } from "../components/SelfServiceLeaveBalances";
import { LeaveBalanceReport } from "../components/LeaveBalanceReport";
import { SelfServiceSettlement } from "../components/SelfServiceSettlement";
import { ComplianceSummary } from "../components/ComplianceSummary";
import { SelfServicePayslipHistory } from "../components/SelfServicePayslipHistory";
import { SelfServiceDocumentCatalogPanel } from "../components/SelfServiceDocumentCatalogPanel";
import { HR_TABS } from "../hr/tabs";
import { hrPaths } from "../hr/paths";
import { ComplianceReviewQueue } from "../components/ComplianceReviewQueue";
import { OrganizationMembers } from "../components/OrganizationMembers";
import { LaunchControls } from "../components/LaunchControls";
import { EmployeeReportingLine } from "../components/EmployeeReportingLine";
import { ComplianceDocumentEditor } from "../components/ComplianceDocumentEditor";
import { OfferOnboardingQueue } from "../components/OfferOnboardingQueue";
import { CandidateOnboardingReviewQueue } from "../components/CandidateOnboardingReviewQueue";
import { RetentionPolicyEditor } from "../components/RetentionPolicyEditor";
import { AuditExportButton } from "../components/AuditExportButton";
import { MonitoringPolicyPanel } from "../components/MonitoringPolicyPanel";
import { EmployeeConfirmationPanel } from "../components/EmployeeConfirmationPanel";
import { StatutoryConfigurationPanel } from "../components/StatutoryConfigurationPanel";
import { StatutoryHolidayPanel } from "../components/StatutoryHolidayPanel";
import { StatutoryLocationPanel } from "../components/StatutoryLocationPanel";
import { FormDefinitionPanel } from "../components/FormDefinitionPanel";
import { LeaveGrantPanel } from "../components/LeaveGrantPanel";
import { LeaveEncashmentPanel } from "../components/LeaveEncashmentPanel";
import { StatutoryDashboardPanel } from "../components/StatutoryDashboardPanel";
import { StatutoryControlsPanel } from "../components/StatutoryControlsPanel";
import { StatutoryLawDetailsPanel } from "../components/StatutoryLawDetailsPanel";
import { EmployeeAssetPanel } from "../components/EmployeeAssetPanel";
import { EmployeeProjectPanel } from "../components/EmployeeProjectPanel";
import { EmployeeDocumentUploadPanel } from "../components/EmployeeDocumentUploadPanel";
import { PfBatchPanel } from "../components/PfBatchPanel";
import { PfBatchDownloadsPanel } from "../components/PfBatchDownloadsPanel";
import { EmployeeProfileCardsPanel } from "../components/EmployeeProfileCardsPanel";
import { EmployeeTransferPanel } from "../components/EmployeeTransferPanel";
import { PayrollAdjustmentPanel } from "../components/PayrollAdjustmentPanel";
import { FlexiAllocationPanel } from "../components/FlexiAllocationPanel";
import { PayrollAdvancePanel } from "../components/PayrollAdvancePanel";
import { PayrollLoanPanel } from "../components/PayrollLoanPanel";
import { PayrollServicePanel } from "../components/PayrollServicePanel";
import { PayrollFormulaPanel } from "../components/PayrollFormulaPanel";
import { ExitRelievingLetterPanel } from "../components/ExitRelievingLetterPanel";
import { FinalSettlementDetailsPanel } from "../components/FinalSettlementDetailsPanel";
import { VendorAuditPanel } from "../components/VendorAuditPanel";
import { EmployeeDetailsOperationsPanel } from "../components/EmployeeDetailsOperationsPanel";
import { EmployeePfProfilePanel } from "../components/EmployeePfProfilePanel";
import { EmployeeImportPanel } from "../components/EmployeeImportPanel";
import { EmployeeBenefitsPanel } from "../components/EmployeeBenefitsPanel";
import { AttendanceImportPanel } from "../components/AttendanceImportPanel";
import { ProhanceAttendancePanel } from "../components/ProhanceAttendancePanel";
import { ItDeclarationPanel } from "../components/ItDeclarationPanel";
import { ItDeclarationSelfServicePanel } from "../components/ItDeclarationSelfServicePanel";
import { ConfirmationLetterSelfServicePanel } from "../components/ConfirmationLetterSelfServicePanel";
import { ItCalculatorPanel } from "../components/ItCalculatorPanel";
import { ReportCatalogPanel } from "../components/ReportCatalogPanel";
import { SelfServiceClockPanel } from "../components/SelfServiceClockPanel";
import { SelfServiceOverviewPanel } from "../components/SelfServiceOverviewPanel";
import { SelfServiceTeamOverviewPanel } from "../components/SelfServiceTeamOverviewPanel";
import { SelfServiceTeamUpdatesPanel } from "../components/SelfServiceTeamUpdatesPanel";
import { SelfServiceBirthdayPanel } from "../components/SelfServiceBirthdayPanel";
import { SelfServiceCelebrationsPanel } from "../components/SelfServiceCelebrationsPanel";
import { TimeTrackerPanel } from "../components/TimeTrackerPanel";
import { SelfServiceTimeTrackerPanel } from "../components/SelfServiceTimeTrackerPanel";
import { EmployeeShiftCopyPanel } from "../components/EmployeeShiftCopyPanel";
import { SelfServiceHrFormsPanel } from "../components/SelfServiceHrFormsPanel";
import { AttendanceShiftPanel } from "../components/AttendanceShiftPanel";
import { ItProofReviewPanel } from "../components/ItProofReviewPanel";
import { LeaveCalendarPanel } from "../components/LeaveCalendarPanel";
import { LeavePolicyConfigurator } from "../components/LeavePolicyConfigurator";
import { CompanyDetailsPanel } from "../components/CompanyDetailsPanel";
import { PayrollComponentCatalogPanel } from "../components/PayrollComponentCatalogPanel";
import { AdminLeaveOperationsPanel } from "../components/AdminLeaveOperationsPanel";
import { PurchaseOrderPanel } from "../components/PurchaseOrderPanel";
import { OneTimeStatutoryPanel } from "../components/OneTimeStatutoryPanel";
import { PayrollPropertyActionPanel } from "../components/PayrollPropertyActionPanel";
import { EmployeeReleaseWorkflowPanel } from "../components/EmployeeReleaseWorkflowPanel";
import { SelfServiceWorkforcePanel } from "../components/SelfServiceWorkforcePanel";
import { AttendanceRegularizationPanel } from "../components/AttendanceRegularizationPanel";

type OrgData = {
  organization: Row | null;
  units: Row[];
  positions: Row[];
  employees: Row[];
};
type Payroll = { items: Row[] };

export function HRWorkspace() {
  const [tab, setTab] = useState("people");
  const navigateTabs = (event: KeyboardEvent<HTMLButtonElement>, currentKey: string) => {
    const currentIndex = HR_TABS.findIndex(([key]) => key === currentKey);
    let nextIndex = currentIndex;
    if (event.key === "ArrowRight") nextIndex = (currentIndex + 1) % HR_TABS.length;
    else if (event.key === "ArrowLeft") nextIndex = (currentIndex - 1 + HR_TABS.length) % HR_TABS.length;
    else if (event.key === "Home") nextIndex = 0;
    else if (event.key === "End") nextIndex = HR_TABS.length - 1;
    else return;
    event.preventDefault();
    setTab(HR_TABS[nextIndex][0]);
    const tabs = event.currentTarget.parentElement?.querySelectorAll<HTMLButtonElement>('[role="tab"]');
    tabs?.[nextIndex]?.focus();
  };
  const [policyForm, setPolicyForm] = useState({
    name: "",
    leave_type: "Annual",
    annual_days: "",
  });
  const [documentForm, setDocumentForm] = useState({
    employee_id: "",
    document_type: "",
    storage_key: "",
    expires_at: "",
  });
  const [attendanceForm, setAttendanceForm] = useState({
    employee_id: "",
    work_date: "",
    status: "PRESENT",
    hours: "8",
    note: "",
  });
  const [leaveForm, setLeaveForm] = useState({
    employee_id: "",
    policy_id: "",
    start_date: "",
    end_date: "",
    days: "1",
    reason: "",
  });
  const [salaryForm, setSalaryForm] = useState({
    employee_id: "",
    currency: "INR",
    components: '{"basic": 0}',
    effective_from: "",
  });
  const [payrollRunForm, setPayrollRunForm] = useState({
    period_start: "",
    period_end: "",
  });
  const [selfProfileForm, setSelfProfileForm] = useState({
    phone: "",
    location: "",
    emergency_contact: "{}",
  });
  const [cycleForm, setCycleForm] = useState({
    name: "",
    starts_at: "",
    ends_at: "",
  });
  const [reviewForm, setReviewForm] = useState({
    employee_id: "",
    cycle_id: "",
    goals: "{}",
    rating: "",
    status: "DRAFT",
  });
  const [exitForm, setExitForm] = useState({
    employee_id: "",
    reason: "",
    last_working_day: "",
    checklist: "{}",
  });
  const [settlementForm, setSettlementForm] = useState({
    case_id: "",
    final_salary: "0",
    leave_encashment: "0",
    reimbursements: "0",
    deductions: "0",
  });
  const [unitForm, setUnitForm] = useState({
    name: "",
    unit_type: "DEPARTMENT",
    code: "",
    parent_id: "",
  });
  const [positionForm, setPositionForm] = useState({
    code: "",
    title: "",
    level: "",
    unit_id: "",
  });
  const [employeeForm, setEmployeeForm] = useState({
    user_id: "",
    employee_number: "",
    unit_id: "",
    position_id: "",
    employment_type: "FULL_TIME",
    joined_at: "",
  });
  const [selfLeaveForm, setSelfLeaveForm] = useState({
    policy_id: "",
    start_date: "",
    end_date: "",
    days: "1",
    reason: "",
  });
  const [selfAttendanceForm, setSelfAttendanceForm] = useState({
    work_date: "",
    status: "PRESENT",
    hours: "8",
    note: "",
  });
  const org = useQuery<OrgData>(["people", "organization"].includes(tab) ? hrPaths.organization : "");
  const people = useQuery<{ items: Row[] }>(hrPaths.employees);
  const approvals = useQuery<{ items: Row[] }>(tab === "approvals" ? hrPaths.approvals : "");
  const payroll = useQuery<Payroll>(tab === "payroll" ? hrPaths.payrollRuns : "");
  const self = useQuery<any>(tab === "self" ? hrPaths.selfService : "");
  const exits = useQuery<{ items: Row[] }>(tab === "exit" ? hrPaths.exitCases : "");
  const compliance = useQuery<{ items: Row[] }>(tab === "compliance" ? hrPaths.compliance : "");
  const cycles = useQuery<{ items: Row[] }>(tab === "performance" ? hrPaths.performanceCycles : "");
  const policies = useQuery<{ items: Row[] }>(tab === "leave" ? hrPaths.leavePolicies : "");
  const leaveRequests = useQuery<{ items: Row[] }>(["leave", "monitoring"].includes(tab) ? hrPaths.leaveRequests : "");
  const attendance = useQuery<{ items: Row[] }>(["leave", "monitoring"].includes(tab) ? hrPaths.attendance : "");
  const audits = useQuery<{ items: Row[] }>(tab === "audit" ? hrPaths.audit : "");
  const readiness = useQuery<{
    ready: boolean;
    checks: Record<string, boolean>;
    blocking_checks: string[];
  }>(tab === "launch" ? hrPaths.launchReadiness : "");
  const workforceReport = useQuery<{
    employee_status: Record<string, number>;
    leave_status: Record<string, number>;
    payroll_status: Record<string, number>;
    job_lifecycle: Record<string, number>;
    application_status: Record<string, number>;
    offer_status: Record<string, number>;
  }>(tab === "reports" ? hrPaths.workforceReport : "");
  const deployments = useQuery<{ items: Array<{ status: string; utilization_percent: number }> }>(
    tab === "reports" ? hrPaths.workforceDeployments : "",
  );
  const workforceSummary = useQuery<{
    active_deployments: number;
    bench_employees: number;
    average_active_utilization: number;
  }>(tab === "reports" ? hrPaths.workforceSummary : "");
  const workforceForecast = useQuery<{ total: number }>(tab === "reports" ? hrPaths.workforceForecast : "");
  const training = useQuery<{ items: Array<{ status: string }> }>(tab === "reports" ? hrPaths.trainingEnrollments : "");
  const apprenticeships = useQuery<{ items: Array<{ status: string }> }>(tab === "reports" ? hrPaths.apprenticeshipAgreements : "");
  const mobility = useQuery<{ items: Array<{ status: string }> }>(tab === "reports" ? hrPaths.mobilityCases : "");
  const gcc = useQuery<{ items: Array<{ stage: string }> }>(tab === "reports" ? hrPaths.gccEngagements : "");
  const managedServices = useQuery<{ items: Array<{ status: string }> }>(tab === "reports" ? hrPaths.managedServices : "");
  const managedIncidents = useQuery<{ items: Array<{ status: string; severity: string }> }>(tab === "reports" ? hrPaths.managedIncidents : "");
  const integrations = useQuery<{ items: Array<{ status: string }> }>(tab === "reports" ? hrPaths.integrations : "");
  const patientSupport = useQuery<{ items: Array<{ status: string }> }>(tab === "reports" ? hrPaths.patientSupportCases : "");
  const dashboard = useQuery<any>(tab === "people" ? hrPaths.dashboard : "");
  const { act } = useAction();
  const employees = people.data?.items || org.data?.employees || [];
  return (
    <div className="page-stack">
      {tab === "monitoring" && <MonitoringPolicyPanel />}
      <PageHeader eyebrow="PEOPLE OPERATIONS" title="HR command center" description="One connected panel for organization structure, employee lifecycle, approvals, compliance, leave, and payroll.">
        <Badge>
          <UsersRound size={14} /> {employees.length} people
        </Badge>
      </PageHeader>
      <div className="tabs" role="tablist" aria-label="HR workspace sections">
        {HR_TABS.map(([key, label, Icon]) => (
          <button key={key} className={`tab ${tab === key ? "active" : ""}`} onClick={() => setTab(key)} onKeyDown={(event) => navigateTabs(event, key)} role="tab" type="button" aria-selected={tab === key} tabIndex={tab === key ? 0 : -1}>
            <Icon size={15} /> {label}
          </button>
        ))}
      </div>
      {tab === "people" && (
        <>
          <Panel title="Workforce overview" subtitle="Current organization metrics and launch-readiness checks.">
            <div className="metric-grid">
              {Object.entries(dashboard.data?.metrics || {}).map(([key, value]) => (
                <div className="metric-card" key={key}>
                  <span>{key.replaceAll("_", " ")}</span>
                  <strong>{String(value)}</strong>
                  <small>Organization scoped</small>
                </div>
              ))}
            </div>
          </Panel>
          <Panel title="Add employee" subtitle="Create an employee master record for a direct hire or a hire not yet linked from recruitment.">
            <form
              className="inline-actions"
              onSubmit={(event) => {
                event.preventDefault();
                act(async () => {
                  await send("/people/employees", {
                    user_id: employeeForm.user_id,
                    employee_number: employeeForm.employee_number,
                    unit_id: employeeForm.unit_id || null,
                    position_id: employeeForm.position_id || null,
                    employment_type: employeeForm.employment_type,
                    joined_at: employeeForm.joined_at ? new Date(employeeForm.joined_at).toISOString() : null,
                  });
                  setEmployeeForm({
                    user_id: "",
                    employee_number: "",
                    unit_id: "",
                    position_id: "",
                    employment_type: "FULL_TIME",
                    joined_at: "",
                  });
                  people.reload();
                  dashboard.reload();
                  audits.reload();
                }, "Employee created");
              }}
            >
              <input required placeholder="User ID" aria-label="User ID" value={employeeForm.user_id} onChange={(e) => setEmployeeForm({ ...employeeForm, user_id: e.target.value })} />
              <input
                required
                placeholder="Employee number"
                aria-label="Employee number"
                value={employeeForm.employee_number}
                onChange={(e) =>
                  setEmployeeForm({
                    ...employeeForm,
                    employee_number: e.target.value,
                  })
                }
              />
              <select aria-label="Employee unit" value={employeeForm.unit_id} onChange={(e) => setEmployeeForm({ ...employeeForm, unit_id: e.target.value })}>
                <option value="">No unit</option>
                {(org.data?.units || []).map((x) => (
                  <option key={x.id} value={x.id}>
                    {x.name}
                  </option>
                ))}
              </select>
              <select
                aria-label="Employee position"
                value={employeeForm.position_id}
                onChange={(e) =>
                  setEmployeeForm({
                    ...employeeForm,
                    position_id: e.target.value,
                  })
                }
              >
                <option value="">No position</option>
                {(org.data?.positions || []).map((x) => (
                  <option key={x.id} value={x.id}>
                    {x.title}
                  </option>
                ))}
              </select>
              <select
                aria-label="Employment type"
                value={employeeForm.employment_type}
                onChange={(e) =>
                  setEmployeeForm({
                    ...employeeForm,
                    employment_type: e.target.value,
                  })
                }
              >
                <option value="FULL_TIME">Full time</option>
                <option value="PART_TIME">Part time</option>
                <option value="CONTRACT">Contract</option>
                <option value="INTERN">Intern</option>
              </select>
              <input
                type="date"
                aria-label="Join date"
                value={employeeForm.joined_at}
                onChange={(e) =>
                  setEmployeeForm({
                    ...employeeForm,
                    joined_at: e.target.value,
                  })
                }
              />
              <Button type="submit">Create employee</Button>
            </form>
          </Panel>
          <Panel title="Employee master" subtitle="Recruitment-to-employee records remain connected.">
            {employees.length ? (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Employee number</th>
                      <th>Status</th>
                      <th>Employment</th>
                      <th>Joined</th>
                      <th>Lifecycle</th>
                    </tr>
                  </thead>
                  <tbody>
                    {employees.map((x) => (
                      <tr key={x.id}>
                        <td>{x.employee_number}</td>
                        <td>
                          <Badge>{x.status}</Badge>
                        </td>
                        <td>{x.employment_type}</td>
                        <td>{x.joined_at ? new Date(x.joined_at).toLocaleDateString() : "—"}</td>
                        <td>
                          {x.status === "ONBOARDING" ? (
                            <Button
                              onClick={() =>
                                act(async () => {
                                  await send(`/people/employees/${x.id}/onboarding/complete`, {
                                    checklist: {
                                      identity_verified: true,
                                      contract_signed: true,
                                      payroll_setup: true,
                                    },
                                    note: "Completed from HR command center",
                                  });
                                  people.reload();
                                  dashboard.reload();
                                }, "Onboarding completed")
                              }
                            >
                              Complete onboarding
                            </Button>
                          ) : (
                            "Active"
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <Empty title="No employees yet" text="Accepted offers can be converted into employee records here." />
            )}
          </Panel>
        </>
      )}
      {tab === "monitoring" && (
        <>
          <Panel title="Employee monitoring" subtitle="Authorized managers and administrators can review attendance and work-status signals after onboarding. Collection is policy-controlled and auditable.">
            <div className="metric-grid">
              <div className="metric-card">
                <span>Onboarded employees</span>
                <strong>{employees.filter((x) => x.status === "ACTIVE").length}</strong>
                <small>Active employee records</small>
              </div>
              <div className="metric-card">
                <span>Attendance records</span>
                <strong>{attendance.data?.items?.length || 0}</strong>
                <small>Reported records in scope</small>
              </div>
              <div className="metric-card">
                <span>Leave exceptions</span>
                <strong>{(leaveRequests.data?.items || []).filter((x) => x.status === "PENDING").length}</strong>
                <small>Pending review</small>
              </div>
              <div className="metric-card">
                <span>Monitoring mode</span>
                <strong>Policy-based</strong>
                <small>No hidden screen or keystroke capture</small>
              </div>
            </div>
          </Panel>
          <Panel title="Monitoring policy boundary" subtitle="The current module uses HR records only. A future desktop agent must be separately consented, signed, revocable, and tenant-scoped.">
            <div className="list-row">
              <span>Visible to</span>
              <Badge>Manager / Admin</Badge>
            </div>
            <div className="list-row">
              <span>Employee visibility</span>
              <Badge>Own records and corrections</Badge>
            </div>
            <div className="list-row">
              <span>Current data sources</span>
              <span>Onboarding, attendance, leave, audit events</span>
            </div>
          </Panel>
        </>
      )}
      {tab === "reports" && (
        <Panel title="Workforce reports" subtitle="Organization-scoped status distributions for operational decisions.">
          <div className="metric-grid">
            <div className="metric-card">
              <span>Employee status</span>
              <strong>
                {Object.entries(workforceReport.data?.employee_status || {})
                  .map(([key, value]) => `${key}: ${value}`)
                  .join(" · ") || "No data"}
              </strong>
              <small>Current workforce</small>
            </div>
            <div className="metric-card">
              <span>Leave status</span>
              <strong>
                {Object.entries(workforceReport.data?.leave_status || {})
                  .map(([key, value]) => `${key}: ${value}`)
                  .join(" · ") || "No data"}
              </strong>
              <small>Requests by status</small>
            </div>
            <div className="metric-card">
              <span>Payroll status</span>
              <strong>
                {Object.entries(workforceReport.data?.payroll_status || {})
                  .map(([key, value]) => `${key}: ${value}`)
                  .join(" · ") || "No data"}
              </strong>
              <small>Runs by status</small>
            </div>
            <div className="metric-card">
              <span>Job lifecycle</span>
              <strong>
                {Object.entries(workforceReport.data?.job_lifecycle || {})
                  .map(([key, value]) => `${key}: ${value}`)
                  .join(" · ") || "No data"}
              </strong>
              <small>Postings by lifecycle</small>
            </div>
            <div className="metric-card">
              <span>Application funnel</span>
              <strong>
                {Object.entries(workforceReport.data?.application_status || {})
                  .map(([key, value]) => `${key}: ${value}`)
                  .join(" · ") || "No data"}
              </strong>
              <small>Applications by status</small>
            </div>
            <div className="metric-card">
              <span>Offer funnel</span>
              <strong>
                {Object.entries(workforceReport.data?.offer_status || {})
                  .map(([key, value]) => `${key}: ${value}`)
                  .join(" · ") || "No data"}
              </strong>
              <small>Offers by status</small>
            </div>
            <div className="metric-card">
              <span>Staffing allocation</span>
              <strong>{workforceSummary.data?.active_deployments ?? deployments.data?.items.length ?? 0} active</strong>
              <small>
                {workforceSummary.data?.bench_employees ?? 0} on bench · {workforceSummary.data?.average_active_utilization ?? 0}% average utilization
              </small>
            </div>
            <div className="metric-card">
              <span>Redeployment forecast</span>
              <strong>{workforceForecast.data?.total ?? 0} ending soon</strong>
              <small>Active allocations ending within 90 days</small>
            </div>
            <div className="metric-card">
              <span>Learning progress</span>
              <strong>{training.data?.items.filter((row) => row.status === "COMPLETED").length ?? 0} completed</strong>
              <small>{training.data?.items.filter((row) => row.status !== "COMPLETED").length ?? 0} in progress</small>
            </div>
            <div className="metric-card">
              <span>Apprenticeship agreements</span>
              <strong>{apprenticeships.data?.items.filter((row) => row.status === "ACTIVE").length ?? 0} active</strong>
              <small>{apprenticeships.data?.items.filter((row) => row.status === "COMPLETED").length ?? 0} completed · external filing not verified</small>
            </div>
            <div className="metric-card">
              <span>International mobility</span>
              <strong>{mobility.data?.items.filter((row) => ["IN_REVIEW", "APPROVED"].includes(row.status)).length ?? 0} in review</strong>
              <small>{mobility.data?.items.filter((row) => row.status === "COMPLETED").length ?? 0} completed · filing requires verification</small>
            </div>
            <div className="metric-card">
              <span>GCC engagements</span>
              <strong>{gcc.data?.items.filter((row) => row.stage === "OPERATIONS").length ?? 0} in operations</strong>
              <small>{gcc.data?.items.filter((row) => row.stage !== "CLOSED").length ?? 0} active plans · provider verification required</small>
            </div>
            <div className="metric-card">
              <span>Managed services</span>
              <strong>{managedServices.data?.items.filter((row) => row.status === "ACTIVE").length ?? 0} active</strong>
              <small>{managedServices.data?.items.filter((row) => row.status === "PAUSED").length ?? 0} paused · SLA delivery is tracked</small>
            </div>
            <div className="metric-card">
              <span>Service incidents</span>
              <strong>{managedIncidents.data?.items.filter((row) => row.status !== "CLOSED").length ?? 0} open</strong>
              <small>{managedIncidents.data?.items.filter((row) => row.severity === "CRITICAL").length ?? 0} critical · SLA tracked</small>
            </div>
            <div className="metric-card">
              <span>Tenant integrations</span>
              <strong>{integrations.data?.items.filter((row) => row.status === "CONFIGURED").length ?? 0} configured</strong>
              <small>{integrations.data?.items.filter((row) => row.status === "DISABLED").length ?? 0} disabled · credentials never displayed</small>
            </div>
            <div className="metric-card">
              <span>Patient support</span>
              <strong>{patientSupport.data?.items.filter((row) => row.status !== "CLOSED").length ?? 0} open</strong>
              <small>{patientSupport.data?.items.filter((row) => row.status === "RESOLVED").length ?? 0} resolved · consent required</small>
            </div>
          </div>
        </Panel>
      )}
      {tab === "organization" && (
        <>
          <Panel title={org.data?.organization?.name || "Organization structure"} subtitle="Departments, teams, positions, and cost centers.">
            <form
              className="inline-actions"
              onSubmit={(event) => {
                event.preventDefault();
                act(async () => {
                  await send("/hr/units", {
                    name: unitForm.name,
                    unit_type: unitForm.unit_type,
                    code: unitForm.code,
                    parent_id: unitForm.parent_id || null,
                  });
                  setUnitForm({
                    name: "",
                    unit_type: "DEPARTMENT",
                    code: "",
                    parent_id: "",
                  });
                  org.reload();
                  audits.reload();
                }, "Organization unit created");
              }}
            >
              <input required placeholder="Unit name" aria-label="Unit name" value={unitForm.name} onChange={(e) => setUnitForm({ ...unitForm, name: e.target.value })} />
              <select aria-label="Unit type" value={unitForm.unit_type} onChange={(e) => setUnitForm({ ...unitForm, unit_type: e.target.value })}>
                <option value="DEPARTMENT">Department</option>
                <option value="TEAM">Team</option>
                <option value="LOCATION">Location</option>
                <option value="COST_CENTER">Cost center</option>
              </select>
              <input placeholder="Code" aria-label="Unit code" value={unitForm.code} onChange={(e) => setUnitForm({ ...unitForm, code: e.target.value })} />
              <Button type="submit">Create unit</Button>
            </form>
            {org.data?.units?.length ? (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Name</th>
                      <th>Type</th>
                      <th>Code</th>
                    </tr>
                  </thead>
                  <tbody>
                    {org.data.units.map((x) => (
                      <tr key={x.id}>
                        <td>{x.name}</td>
                        <td>
                          <Badge>{x.unit_type}</Badge>
                        </td>
                        <td>{x.code || "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <Empty title="No units configured" text="Create departments and teams to structure the workforce." />
            )}
          </Panel>
          <Panel title="Positions" subtitle="Approved positions available to employees.">
            <form
              className="inline-actions"
              onSubmit={(event) => {
                event.preventDefault();
                act(async () => {
                  await send("/hr/positions", {
                    code: positionForm.code,
                    title: positionForm.title,
                    level: positionForm.level,
                    unit_id: positionForm.unit_id || null,
                  });
                  setPositionForm({
                    code: "",
                    title: "",
                    level: "",
                    unit_id: "",
                  });
                  org.reload();
                  audits.reload();
                }, "Position created");
              }}
            >
              <input required placeholder="Position code" aria-label="Position code" value={positionForm.code} onChange={(e) => setPositionForm({ ...positionForm, code: e.target.value })} />
              <input required placeholder="Title" aria-label="Position title" value={positionForm.title} onChange={(e) => setPositionForm({ ...positionForm, title: e.target.value })} />
              <input placeholder="Level" aria-label="Position level" value={positionForm.level} onChange={(e) => setPositionForm({ ...positionForm, level: e.target.value })} />
              <select aria-label="Position unit" value={positionForm.unit_id} onChange={(e) => setPositionForm({ ...positionForm, unit_id: e.target.value })}>
                <option value="">No unit</option>
                {(org.data?.units || []).map((x) => (
                  <option key={x.id} value={x.id}>
                    {x.name}
                  </option>
                ))}
              </select>
              <Button type="submit">Create position</Button>
            </form>
            {org.data?.positions?.length ? (
              org.data.positions.map((x) => (
                <div className="list-row" key={x.id}>
                  <span>{x.title}</span>
                  <Badge>{x.code}</Badge>
                </div>
              ))
            ) : (
              <Empty title="No positions configured" text="Positions will appear after organization setup." />
            )}
          </Panel>
        </>
      )}
      {tab === "approvals" && (
        <Panel title="Approval center" subtitle="Every approval has an accountable requester, decision, and audit event.">
          {approvals.data?.items?.length ? (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Type</th>
                    <th>Target</th>
                    <th>Status</th>
                    <th>Created</th>
                    <th>Decision</th>
                  </tr>
                </thead>
                <tbody>
                  {approvals.data.items.map((x) => (
                    <tr key={x.id}>
                      <td>{x.request_type}</td>
                      <td>
                        {x.target_type} / {x.target_id}
                      </td>
                      <td>
                        <Badge>{x.status}</Badge>
                      </td>
                      <td>{new Date(x.created_at).toLocaleDateString()}</td>
                      <td>
                        {x.status === "PENDING" ? (
                          <div className="inline-actions">
                            <Button
                              onClick={() =>
                                act(async () => {
                                  await send(
                                    `/hr/approvals/${x.id}`,
                                    {
                                      decision: "APPROVED",
                                      note: "Approved in HR command center",
                                    },
                                    "PATCH",
                                  );
                                  approvals.reload();
                                  audits.reload();
                                }, "Approval recorded")
                              }
                            >
                              Approve
                            </Button>
                            <Button
                              variant="ghost"
                              onClick={() =>
                                act(async () => {
                                  await send(
                                    `/hr/approvals/${x.id}`,
                                    {
                                      decision: "REJECTED",
                                      note: "Rejected in HR command center",
                                    },
                                    "PATCH",
                                  );
                                  approvals.reload();
                                  audits.reload();
                                }, "Approval rejected")
                              }
                            >
                              Reject
                            </Button>
                          </div>
                        ) : (
                          x.decision_note || "—"
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Empty title="No pending approvals" text="Offer, leave, salary, and exit decisions will appear here." />
          )}
        </Panel>
      )}
      {tab === "audit" && (
        <Panel title="HR audit trail" subtitle="Organization-scoped employee, document, leave, payroll, and exit activity.">
          <div className="inline-actions">
            <AuditExportButton />
          </div>
          {audits.data?.items?.length ? (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Action</th>
                    <th>Target</th>
                    <th>Actor</th>
                    <th>Time</th>
                  </tr>
                </thead>
                <tbody>
                  {audits.data.items.map((x) => (
                    <tr key={x.id}>
                      <td>{x.action}</td>
                      <td>{x.target_id}</td>
                      <td>{x.user_id}</td>
                      <td>{new Date(x.created_at).toLocaleString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Empty title="No HR audit events" text="Tracked HR actions will appear here." />
          )}
        </Panel>
      )}
      {tab === "launch" && (
        <Panel title="Launch gate" subtitle="Every check must be evidenced before production launch.">
          <div className="metric-grid">
            <div className="metric-card">
              <span>Overall status</span>
              <strong>{readiness.data?.ready ? "READY" : "BLOCKED"}</strong>
              <small>{readiness.data?.blocking_checks?.length || 0} blocking checks</small>
            </div>
            {Object.entries(readiness.data?.checks || {}).map(([key, value]) => (
              <div className="metric-card" key={key}>
                <span>{key.replaceAll("_", " ")}</span>
                <strong>{value ? "PASS" : "PENDING"}</strong>
                <small>Evidence required</small>
              </div>
            ))}
          </div>
        </Panel>
      )}
      {tab === "payroll" && (
        <>
          <Panel title="Salary register" subtitle="Create an effective-dated salary structure before calculating payroll.">
            <form
              className="inline-actions"
              onSubmit={(event) => {
                event.preventDefault();
                act(async () => {
                  let components: Record<string, number>;
                  try {
                    components = JSON.parse(salaryForm.components);
                  } catch {
                    throw new Error('Components must be valid JSON, for example {"basic": 50000}');
                  }
                  await send(`/people/employees/${salaryForm.employee_id}/salary`, {
                    currency: salaryForm.currency,
                    components,
                    effective_from: new Date(salaryForm.effective_from).toISOString(),
                  });
                  setSalaryForm({
                    employee_id: "",
                    currency: "INR",
                    components: '{"basic": 0}',
                    effective_from: "",
                  });
                  payroll.reload();
                }, "Salary structure saved");
              }}
            >
              <select required aria-label="Salary employee" value={salaryForm.employee_id} onChange={(e) => setSalaryForm({ ...salaryForm, employee_id: e.target.value })}>
                <option value="">Select employee</option>
                {employees.map((x) => (
                  <option key={x.id} value={x.id}>
                    {x.employee_number}
                  </option>
                ))}
              </select>
              <select aria-label="Salary currency" value={salaryForm.currency} onChange={(e) => setSalaryForm({ ...salaryForm, currency: e.target.value })}>
                <option value="INR">INR</option>
                <option value="USD">USD</option>
                <option value="EUR">EUR</option>
              </select>
              <input required placeholder='Components JSON: {"basic": 50000}' aria-label="Salary components" value={salaryForm.components} onChange={(e) => setSalaryForm({ ...salaryForm, components: e.target.value })} />
              <input
                required
                type="date"
                aria-label="Salary effective date"
                value={salaryForm.effective_from}
                onChange={(e) =>
                  setSalaryForm({
                    ...salaryForm,
                    effective_from: e.target.value,
                  })
                }
              />
              <Button type="submit">Save salary</Button>
            </form>
          </Panel>
          <Panel title="Create payroll period" subtitle="Create a draft period for the current organization, then calculate and approve it below.">
            <form
              className="inline-actions"
              onSubmit={(event) => {
                event.preventDefault();
                act(async () => {
                  await send("/people/payroll/runs", {
                    period_start: new Date(payrollRunForm.period_start).toISOString(),
                    period_end: new Date(payrollRunForm.period_end).toISOString(),
                  });
                  setPayrollRunForm({ period_start: "", period_end: "" });
                  payroll.reload();
                }, "Payroll period created");
              }}
            >
              <input
                required
                type="date"
                aria-label="Payroll period start"
                value={payrollRunForm.period_start}
                onChange={(e) =>
                  setPayrollRunForm({
                    ...payrollRunForm,
                    period_start: e.target.value,
                  })
                }
              />
              <input
                required
                type="date"
                aria-label="Payroll period end"
                value={payrollRunForm.period_end}
                onChange={(e) =>
                  setPayrollRunForm({
                    ...payrollRunForm,
                    period_end: e.target.value,
                  })
                }
              />
              <Button type="submit">Create period</Button>
            </form>
          </Panel>
          <Panel title="Salary register & payroll" subtitle="Payroll periods and approval status are scoped to your organization.">
            {payroll.data?.items?.length ? (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Period</th>
                      <th>Status</th>
                      <th>Totals</th>
                      <th>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {payroll.data.items.map((x) => (
                      <tr key={x.id}>
                        <td>
                          {new Date(x.period_start).toLocaleDateString()} – {new Date(x.period_end).toLocaleDateString()}
                        </td>
                        <td>
                          <Badge>{x.status}</Badge>
                        </td>
                        <td>{JSON.stringify(x.totals || {})}</td>
                        <td>
                          {x.status === "DRAFT" ? (
                            <Button
                              onClick={() =>
                                act(async () => {
                                  await send(`/people/payroll/runs/${x.id}/calculate`, undefined, "POST");
                                  payroll.reload();
                                }, "Payroll calculated")
                              }
                            >
                              Calculate
                            </Button>
                          ) : x.status === "CALCULATED" ? (
                            <div className="inline-actions">
                              <Button
                                onClick={() =>
                                  act(async () => {
                                    await send(`/people/payroll/runs/${x.id}/decision`, {
                                      decision: "APPROVED",
                                      note: "Approved by HR",
                                    });
                                    payroll.reload();
                                  }, "Payroll approved")
                                }
                              >
                                Approve
                              </Button>
                              <Button
                                variant="ghost"
                                onClick={() =>
                                  act(async () => {
                                    await send(`/people/payroll/runs/${x.id}/decision`, {
                                      decision: "REJECTED",
                                      note: "Payroll requires correction",
                                    });
                                    payroll.reload();
                                  }, "Payroll rejected")
                                }
                              >
                                Reject
                              </Button>
                            </div>
                          ) : (
                            "—"
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <Empty title="No payroll runs" text="Create a payroll period after salary structures are approved." />
            )}
          </Panel>
        </>
      )}
      {tab === "performance" && (
        <>
          <Panel title="Create performance cycle" subtitle="Open an organization-scoped review period for managers and employees.">
            <form
              className="inline-actions"
              onSubmit={(event) => {
                event.preventDefault();
                act(async () => {
                  await send("/people/performance/cycles", {
                    name: cycleForm.name,
                    starts_at: new Date(cycleForm.starts_at).toISOString(),
                    ends_at: new Date(cycleForm.ends_at).toISOString(),
                  });
                  setCycleForm({ name: "", starts_at: "", ends_at: "" });
                  cycles.reload();
                  audits.reload();
                }, "Performance cycle created");
              }}
            >
              <input required placeholder="Cycle name" aria-label="Performance cycle name" value={cycleForm.name} onChange={(e) => setCycleForm({ ...cycleForm, name: e.target.value })} />
              <input required type="date" aria-label="Cycle start" value={cycleForm.starts_at} onChange={(e) => setCycleForm({ ...cycleForm, starts_at: e.target.value })} />
              <input required type="date" aria-label="Cycle end" value={cycleForm.ends_at} onChange={(e) => setCycleForm({ ...cycleForm, ends_at: e.target.value })} />
              <Button type="submit">Create cycle</Button>
            </form>
          </Panel>
          <Panel title="Enter employee review" subtitle="Record goals and an optional rating against an active cycle.">
            <form
              className="inline-actions"
              onSubmit={(event) => {
                event.preventDefault();
                act(async () => {
                  let goals: Record<string, unknown>;
                  try {
                    goals = JSON.parse(reviewForm.goals);
                  } catch {
                    throw new Error("Goals must be valid JSON");
                  }
                  await send(`/people/employees/${reviewForm.employee_id}/performance?cycle_id=${encodeURIComponent(reviewForm.cycle_id)}`, {
                    goals,
                    rating: reviewForm.rating ? Number(reviewForm.rating) : null,
                    status: reviewForm.status,
                  });
                  setReviewForm({
                    employee_id: "",
                    cycle_id: "",
                    goals: "{}",
                    rating: "",
                    status: "DRAFT",
                  });
                  audits.reload();
                }, "Performance review saved");
              }}
            >
              <select required aria-label="Review employee" value={reviewForm.employee_id} onChange={(e) => setReviewForm({ ...reviewForm, employee_id: e.target.value })}>
                <option value="">Select employee</option>
                {employees.map((x) => (
                  <option key={x.id} value={x.id}>
                    {x.employee_number}
                  </option>
                ))}
              </select>
              <select required aria-label="Review cycle" value={reviewForm.cycle_id} onChange={(e) => setReviewForm({ ...reviewForm, cycle_id: e.target.value })}>
                <option value="">Select cycle</option>
                {(cycles.data?.items || []).map((x) => (
                  <option key={x.id} value={x.id}>
                    {x.name}
                  </option>
                ))}
              </select>
              <input required placeholder='Goals JSON: {"delivery":"on track"}' aria-label="Goals" value={reviewForm.goals} onChange={(e) => setReviewForm({ ...reviewForm, goals: e.target.value })} />
              <input type="number" min="0" max="5" step="0.1" placeholder="Rating 0-5" aria-label="Rating" value={reviewForm.rating} onChange={(e) => setReviewForm({ ...reviewForm, rating: e.target.value })} />
              <select aria-label="Review status" value={reviewForm.status} onChange={(e) => setReviewForm({ ...reviewForm, status: e.target.value })}>
                <option value="DRAFT">Draft</option>
                <option value="SUBMITTED">Submitted</option>
                <option value="ACKNOWLEDGED">Acknowledged</option>
              </select>
              <Button type="submit">Save review</Button>
            </form>
          </Panel>
          <Panel title="Performance management" subtitle="Review cycles, goals, ratings, and manager feedback stay linked to each employee.">
            {cycles.data?.items?.length ? (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Cycle</th>
                      <th>Dates</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {cycles.data.items.map((x) => (
                      <tr key={x.id}>
                        <td>{x.name}</td>
                        <td>
                          {new Date(x.starts_at).toLocaleDateString()} – {new Date(x.ends_at).toLocaleDateString()}
                        </td>
                        <td>
                          <Badge>{x.status}</Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="metric-grid">
                <div className="metric-card">
                  <span>Review cycles</span>
                  <strong>None yet</strong>
                  <small>Create a cycle to begin reviews</small>
                </div>
                <div className="metric-card">
                  <span>Audit trail</span>
                  <strong>Enabled</strong>
                  <small>Ratings and status changes are logged</small>
                </div>
              </div>
            )}
          </Panel>
        </>
      )}
      {tab === "exit" && (
        <>
          <Panel title="Initiate exit" subtitle="Start an organization-scoped exit case and move the employee into exit-pending status.">
            <form
              className="inline-actions"
              onSubmit={(event) => {
                event.preventDefault();
                act(async () => {
                  let checklist: Record<string, unknown>;
                  try {
                    checklist = JSON.parse(exitForm.checklist);
                  } catch {
                    throw new Error("Exit checklist must be valid JSON");
                  }
                  await send(`/people/employees/${exitForm.employee_id}/exit`, {
                    reason: exitForm.reason,
                    last_working_day: exitForm.last_working_day ? new Date(exitForm.last_working_day).toISOString() : null,
                    checklist,
                  });
                  setExitForm({
                    employee_id: "",
                    reason: "",
                    last_working_day: "",
                    checklist: "{}",
                  });
                  exits.reload();
                  people.reload();
                  dashboard.reload();
                  audits.reload();
                }, "Exit case opened");
              }}
            >
              <select required aria-label="Exit employee" value={exitForm.employee_id} onChange={(e) => setExitForm({ ...exitForm, employee_id: e.target.value })}>
                <option value="">Select employee</option>
                {employees
                  .filter((x) => x.status !== "EXITED")
                  .map((x) => (
                    <option key={x.id} value={x.id}>
                      {x.employee_number}
                    </option>
                  ))}
              </select>
              <input required placeholder="Reason" aria-label="Exit reason" value={exitForm.reason} onChange={(e) => setExitForm({ ...exitForm, reason: e.target.value })} />
              <input type="date" aria-label="Last working day" value={exitForm.last_working_day} onChange={(e) => setExitForm({ ...exitForm, last_working_day: e.target.value })} />
              <input placeholder='Checklist JSON: {"handover":true}' aria-label="Exit checklist" value={exitForm.checklist} onChange={(e) => setExitForm({ ...exitForm, checklist: e.target.value })} />
              <Button type="submit">Open exit case</Button>
            </form>
          </Panel>
          <Panel title="Calculate final settlement" subtitle="Calculate gross and net settlement before completing the exit case.">
            <form
              className="inline-actions"
              onSubmit={(event) => {
                event.preventDefault();
                act(async () => {
                  await send(`/people/exit-cases/${settlementForm.case_id}/settlement`, {
                    final_salary: Number(settlementForm.final_salary),
                    leave_encashment: Number(settlementForm.leave_encashment),
                    reimbursements: Number(settlementForm.reimbursements),
                    deductions: Number(settlementForm.deductions),
                  });
                  setSettlementForm({
                    case_id: "",
                    final_salary: "0",
                    leave_encashment: "0",
                    reimbursements: "0",
                    deductions: "0",
                  });
                  exits.reload();
                  audits.reload();
                }, "Settlement calculated");
              }}
            >
              <select
                required
                aria-label="Settlement case"
                value={settlementForm.case_id}
                onChange={(e) =>
                  setSettlementForm({
                    ...settlementForm,
                    case_id: e.target.value,
                  })
                }
              >
                <option value="">Select open case</option>
                {(exits.data?.items || [])
                  .filter((x) => !["COMPLETED", "CANCELLED"].includes(x.status))
                  .map((x) => (
                    <option key={x.id} value={x.id}>
                      {x.employee_id} · {x.status}
                    </option>
                  ))}
              </select>
              <input
                type="number"
                min="0"
                aria-label="Final salary"
                placeholder="Final salary"
                value={settlementForm.final_salary}
                onChange={(e) =>
                  setSettlementForm({
                    ...settlementForm,
                    final_salary: e.target.value,
                  })
                }
              />
              <input
                type="number"
                min="0"
                aria-label="Leave encashment"
                placeholder="Leave encashment"
                value={settlementForm.leave_encashment}
                onChange={(e) =>
                  setSettlementForm({
                    ...settlementForm,
                    leave_encashment: e.target.value,
                  })
                }
              />
              <input
                type="number"
                min="0"
                aria-label="Reimbursements"
                placeholder="Reimbursements"
                value={settlementForm.reimbursements}
                onChange={(e) =>
                  setSettlementForm({
                    ...settlementForm,
                    reimbursements: e.target.value,
                  })
                }
              />
              <input
                type="number"
                min="0"
                aria-label="Deductions"
                placeholder="Deductions"
                value={settlementForm.deductions}
                onChange={(e) =>
                  setSettlementForm({
                    ...settlementForm,
                    deductions: e.target.value,
                  })
                }
              />
              <Button type="submit">Calculate settlement</Button>
            </form>
          </Panel>
          <Panel title="Exit & final settlement" subtitle="Resignation, handover, access revocation, and settlement are tracked together.">
            {exits.data?.items?.length ? (
              exits.data.items.map((x) => (
                <div className="list-row" key={x.id}>
                  <span>
                    {x.employee_id} · {x.status}
                    {x.settlement ? ` · Net ${x.settlement.net}` : ""}
                  </span>
                  {["PENDING", "SETTLEMENT_READY"].includes(x.status) ? (
                    <div className="inline-actions">
                      <Badge>{x.status}</Badge>
                      <Button
                        onClick={() =>
                          act(async () => {
                            await send(`/people/exit-cases/${x.id}/decision`, {
                              decision: "COMPLETED",
                              note: "Exit completed in HR command center",
                            });
                            exits.reload();
                            people.reload();
                            dashboard.reload();
                            audits.reload();
                          }, "Exit completed")
                        }
                      >
                        Complete
                      </Button>
                      <Button
                        variant="ghost"
                        onClick={() =>
                          act(async () => {
                            await send(`/people/exit-cases/${x.id}/decision`, {
                              decision: "CANCELLED",
                              note: "Exit cancelled in HR command center",
                            });
                            exits.reload();
                            people.reload();
                            dashboard.reload();
                            audits.reload();
                          }, "Exit cancelled")
                        }
                      >
                        Cancel
                      </Button>
                    </div>
                  ) : (
                    <Badge>{x.status}</Badge>
                  )}
                </div>
              ))
            ) : (
              <Empty title="No exit cases" text="Employee exit workflows will appear here." />
            )}
          </Panel>
        </>
      )}
      {tab === "self" && (
        <Panel title="Employee self-service" subtitle="Employees can view their approved profile, leave, attendance, and payroll history.">
          {self.data ? (
            <>
              <div className="metric-grid">
                <div className="metric-card">
                  <span>Employee number</span>
                  <strong>{self.data.employee.employee_number}</strong>
                  <small>{self.data.employee.status}</small>
                </div>
                <div className="metric-card">
                  <span>Leave requests</span>
                  <strong>{self.data.leave_requests.length}</strong>
                  <small>Recent requests</small>
                </div>
                <div className="metric-card">
                  <span>Attendance</span>
                  <strong>{(self.data.attendance || []).length}</strong>
                  <small>Recent records</small>
                </div>
                <div className="metric-card">
                  <span>Payslips</span>
                  <strong>{self.data.payroll_entries.length}</strong>
                  <small>Recent payroll entries</small>
                </div>
              </div>
              <Panel title="Record attendance" subtitle="Submit your own daily attendance; duplicate work dates are rejected.">
                <form
                  className="inline-actions"
                  onSubmit={(event) => {
                    event.preventDefault();
                    act(async () => {
                      await send("/people/self-service/attendance", {
                        work_date: new Date(selfAttendanceForm.work_date).toISOString(),
                        status: selfAttendanceForm.status,
                        hours: Number(selfAttendanceForm.hours),
                        note: selfAttendanceForm.note,
                      });
                      setSelfAttendanceForm({
                        work_date: "",
                        status: "PRESENT",
                        hours: "8",
                        note: "",
                      });
                      self.reload();
                    }, "Attendance recorded");
                  }}
                >
                  <input
                    required
                    type="date"
                    aria-label="Self-service work date"
                    value={selfAttendanceForm.work_date}
                    onChange={(e) =>
                      setSelfAttendanceForm({
                        ...selfAttendanceForm,
                        work_date: e.target.value,
                      })
                    }
                  />
                  <select
                    aria-label="Self-service attendance status"
                    value={selfAttendanceForm.status}
                    onChange={(e) =>
                      setSelfAttendanceForm({
                        ...selfAttendanceForm,
                        status: e.target.value,
                      })
                    }
                  >
                    <option value="PRESENT">Present</option>
                    <option value="ABSENT">Absent</option>
                    <option value="HALF_DAY">Half day</option>
                    <option value="LEAVE">Leave</option>
                    <option value="HOLIDAY">Holiday</option>
                  </select>
                  <input
                    type="number"
                    min="0"
                    max="24"
                    step="0.25"
                    aria-label="Self-service hours"
                    value={selfAttendanceForm.hours}
                    onChange={(e) =>
                      setSelfAttendanceForm({
                        ...selfAttendanceForm,
                        hours: e.target.value,
                      })
                    }
                  />
                  <input
                    placeholder="Note"
                    aria-label="Self-service attendance note"
                    value={selfAttendanceForm.note}
                    onChange={(e) =>
                      setSelfAttendanceForm({
                        ...selfAttendanceForm,
                        note: e.target.value,
                      })
                    }
                  />
                  <Button type="submit">Record attendance</Button>
                </form>
              </Panel>
              <Panel title="Request leave" subtitle="Submit your own request; HR approval permissions are not required.">
                <form
                  className="inline-actions"
                  onSubmit={(event) => {
                    event.preventDefault();
                    act(async () => {
                      await send("/people/self-service/leave", {
                        policy_id: selfLeaveForm.policy_id,
                        start_date: new Date(selfLeaveForm.start_date).toISOString(),
                        end_date: new Date(selfLeaveForm.end_date).toISOString(),
                        days: Number(selfLeaveForm.days),
                        reason: selfLeaveForm.reason,
                      });
                      setSelfLeaveForm({
                        policy_id: "",
                        start_date: "",
                        end_date: "",
                        days: "1",
                        reason: "",
                      });
                      self.reload();
                    }, "Leave request submitted");
                  }}
                >
                  <select
                    required
                    aria-label="Self-service leave policy"
                    value={selfLeaveForm.policy_id}
                    onChange={(e) =>
                      setSelfLeaveForm({
                        ...selfLeaveForm,
                        policy_id: e.target.value,
                      })
                    }
                  >
                    <option value="">Select policy</option>
                    {(self.data.leave_policies || []).map((x: Row) => (
                      <option key={x.id} value={x.id}>
                        {x.name}
                      </option>
                    ))}
                  </select>
                  <input
                    required
                    type="date"
                    aria-label="Self-service leave start"
                    value={selfLeaveForm.start_date}
                    onChange={(e) =>
                      setSelfLeaveForm({
                        ...selfLeaveForm,
                        start_date: e.target.value,
                      })
                    }
                  />
                  <input
                    required
                    type="date"
                    aria-label="Self-service leave end"
                    value={selfLeaveForm.end_date}
                    onChange={(e) =>
                      setSelfLeaveForm({
                        ...selfLeaveForm,
                        end_date: e.target.value,
                      })
                    }
                  />
                  <input
                    required
                    type="number"
                    min="0.5"
                    max="365"
                    step="0.5"
                    aria-label="Self-service leave days"
                    value={selfLeaveForm.days}
                    onChange={(e) =>
                      setSelfLeaveForm({
                        ...selfLeaveForm,
                        days: e.target.value,
                      })
                    }
                  />
                  <input
                    placeholder="Reason"
                    aria-label="Self-service leave reason"
                    value={selfLeaveForm.reason}
                    onChange={(e) =>
                      setSelfLeaveForm({
                        ...selfLeaveForm,
                        reason: e.target.value,
                      })
                    }
                  />
                  <Button type="submit">Submit leave</Button>
                </form>
              </Panel>
              <Panel title="Update personal details" subtitle="Only employee-owned contact and emergency information can be changed here.">
                <form
                  className="inline-actions"
                  onSubmit={(event) => {
                    event.preventDefault();
                    act(async () => {
                      let emergency_contact: Record<string, string>;
                      try {
                        emergency_contact = JSON.parse(selfProfileForm.emergency_contact);
                      } catch {
                        throw new Error("Emergency contact must be valid JSON");
                      }
                      await send(
                        "/people/self-service/profile",
                        {
                          phone: selfProfileForm.phone,
                          location: selfProfileForm.location,
                          emergency_contact,
                        },
                        "PATCH",
                      );
                      self.reload();
                    }, "Profile updated");
                  }}
                >
                  <input
                    placeholder="Phone"
                    aria-label="Phone"
                    value={selfProfileForm.phone}
                    onChange={(e) =>
                      setSelfProfileForm({
                        ...selfProfileForm,
                        phone: e.target.value,
                      })
                    }
                  />
                  <input
                    placeholder="Location"
                    aria-label="Location"
                    value={selfProfileForm.location}
                    onChange={(e) =>
                      setSelfProfileForm({
                        ...selfProfileForm,
                        location: e.target.value,
                      })
                    }
                  />
                  <input
                    placeholder='Emergency contact JSON: {"name":"..."}'
                    aria-label="Emergency contact"
                    value={selfProfileForm.emergency_contact}
                    onChange={(e) =>
                      setSelfProfileForm({
                        ...selfProfileForm,
                        emergency_contact: e.target.value,
                      })
                    }
                  />
                  <Button type="submit">Save profile</Button>
                </form>
              </Panel>
            </>
          ) : (
            <Empty title="Self-service unavailable" text="Your account is not linked to an employee profile yet." />
          )}
        </Panel>
      )}
      {tab === "compliance" && (
        <>
          <Panel title="Register employee document" subtitle="Add a document record before HR verifies it. The storage key should reference your configured private document store.">
            <form
              className="inline-actions"
              onSubmit={(event) => {
                event.preventDefault();
                act(async () => {
                  await send(`/people/employees/${documentForm.employee_id}/documents`, {
                    document_type: documentForm.document_type,
                    storage_key: documentForm.storage_key,
                    expires_at: documentForm.expires_at ? new Date(documentForm.expires_at).toISOString() : null,
                  });
                  setDocumentForm({
                    employee_id: "",
                    document_type: "",
                    storage_key: "",
                    expires_at: "",
                  });
                  compliance.reload();
                }, "Document registered");
              }}
            >
              <select
                required
                aria-label="Employee"
                value={documentForm.employee_id}
                onChange={(e) =>
                  setDocumentForm({
                    ...documentForm,
                    employee_id: e.target.value,
                  })
                }
              >
                <option value="">Select employee</option>
                {employees.map((x) => (
                  <option key={x.id} value={x.id}>
                    {x.employee_number}
                  </option>
                ))}
              </select>
              <input
                required
                placeholder="Document type"
                aria-label="Document type"
                value={documentForm.document_type}
                onChange={(e) =>
                  setDocumentForm({
                    ...documentForm,
                    document_type: e.target.value,
                  })
                }
              />
              <input
                required
                placeholder="Private storage key"
                aria-label="Storage key"
                value={documentForm.storage_key}
                onChange={(e) =>
                  setDocumentForm({
                    ...documentForm,
                    storage_key: e.target.value,
                  })
                }
              />
              <input
                type="date"
                aria-label="Expiry date"
                value={documentForm.expires_at}
                onChange={(e) =>
                  setDocumentForm({
                    ...documentForm,
                    expires_at: e.target.value,
                  })
                }
              />
              <Button type="submit">Register document</Button>
            </form>
          </Panel>
          <Panel title="Compliance center" subtitle="Documents, verification state, expiry dates, and audit history are organization-scoped.">
            {compliance.data?.items?.length ? (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Employee</th>
                      <th>Document</th>
                      <th>Status</th>
                      <th>Expires</th>
                      <th>Review</th>
                    </tr>
                  </thead>
                  <tbody>
                    {compliance.data.items.map((x) => (
                      <tr key={x.id}>
                        <td>{x.employee_id}</td>
                        <td>{x.document_type}</td>
                        <td>
                          <Badge>{x.status}</Badge>
                        </td>
                        <td>{x.expires_at ? new Date(x.expires_at).toLocaleDateString() : "No expiry"}</td>
                        <td>
                          {x.status === "PENDING" ? (
                            <div className="inline-actions">
                              <Button
                                onClick={() =>
                                  act(async () => {
                                    await send(`/people/documents/${x.id}/verify`, {
                                      decision: "APPROVED",
                                      note: "Verified by HR",
                                    });
                                    compliance.reload();
                                    audits.reload();
                                  }, "Document verified")
                                }
                              >
                                Verify
                              </Button>
                              <Button
                                variant="ghost"
                                onClick={() =>
                                  act(async () => {
                                    await send(`/people/documents/${x.id}/verify`, {
                                      decision: "REJECTED",
                                      note: "Document requires correction",
                                    });
                                    compliance.reload();
                                    audits.reload();
                                  }, "Document rejected")
                                }
                              >
                                Reject
                              </Button>
                            </div>
                          ) : (
                            "—"
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <Empty title="No employee documents" text="Verified employee documents will appear here." />
            )}
          </Panel>
        </>
      )}
      {tab === "leave" && (
        <>
          <Panel title="Attendance & leave" subtitle="Policies, attendance records, and leave requests are connected to the employee master.">
            <form
              className="inline-actions"
              onSubmit={(event) => {
                event.preventDefault();
                act(async () => {
                  await send("/people/leave/policies", {
                    ...policyForm,
                    annual_days: Number(policyForm.annual_days),
                  });
                  setPolicyForm({
                    name: "",
                    leave_type: "Annual",
                    annual_days: "",
                  });
                  policies.reload();
                }, "Leave policy created");
              }}
            >
              <input required placeholder="Policy name" aria-label="Leave policy name" value={policyForm.name} onChange={(e) => setPolicyForm({ ...policyForm, name: e.target.value })} />
              <input required placeholder="Leave type" aria-label="Leave type" value={policyForm.leave_type} onChange={(e) => setPolicyForm({ ...policyForm, leave_type: e.target.value })} />
              <input required type="number" min="0" max="366" placeholder="Annual days" aria-label="Annual leave days" value={policyForm.annual_days} onChange={(e) => setPolicyForm({ ...policyForm, annual_days: e.target.value })} />
              <Button type="submit">Create policy</Button>
            </form>
            {policies.data?.items?.length ? (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Policy</th>
                      <th>Type</th>
                      <th>Annual days</th>
                    </tr>
                  </thead>
                  <tbody>
                    {policies.data.items.map((x) => (
                      <tr key={x.id}>
                        <td>{x.name}</td>
                        <td>
                          <Badge>{x.leave_type}</Badge>
                        </td>
                        <td>{x.annual_days}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <Empty title="No leave policies" text="Create an organization leave policy before employees request leave." />
            )}
          </Panel>
          <Panel title="Record attendance" subtitle="Create a daily attendance record for an employee.">
            <form
              className="inline-actions"
              onSubmit={(event) => {
                event.preventDefault();
                act(async () => {
                  await send(`/people/employees/${attendanceForm.employee_id}/attendance`, {
                    work_date: new Date(attendanceForm.work_date).toISOString(),
                    status: attendanceForm.status,
                    hours: Number(attendanceForm.hours),
                    note: attendanceForm.note,
                  });
                  setAttendanceForm({
                    employee_id: "",
                    work_date: "",
                    status: "PRESENT",
                    hours: "8",
                    note: "",
                  });
                  attendance.reload();
                }, "Attendance recorded");
              }}
            >
              <select
                required
                aria-label="Attendance employee"
                value={attendanceForm.employee_id}
                onChange={(e) =>
                  setAttendanceForm({
                    ...attendanceForm,
                    employee_id: e.target.value,
                  })
                }
              >
                <option value="">Select employee</option>
                {employees.map((x) => (
                  <option key={x.id} value={x.id}>
                    {x.employee_number}
                  </option>
                ))}
              </select>
              <input
                required
                type="date"
                aria-label="Work date"
                value={attendanceForm.work_date}
                onChange={(e) =>
                  setAttendanceForm({
                    ...attendanceForm,
                    work_date: e.target.value,
                  })
                }
              />
              <select
                aria-label="Attendance status"
                value={attendanceForm.status}
                onChange={(e) =>
                  setAttendanceForm({
                    ...attendanceForm,
                    status: e.target.value,
                  })
                }
              >
                <option value="PRESENT">Present</option>
                <option value="ABSENT">Absent</option>
                <option value="LEAVE">Leave</option>
                <option value="HOLIDAY">Holiday</option>
                <option value="HALF_DAY">Half day</option>
              </select>
              <input
                type="number"
                min="0"
                max="24"
                step="0.25"
                aria-label="Hours"
                value={attendanceForm.hours}
                onChange={(e) =>
                  setAttendanceForm({
                    ...attendanceForm,
                    hours: e.target.value,
                  })
                }
              />
              <input placeholder="Note" aria-label="Attendance note" value={attendanceForm.note} onChange={(e) => setAttendanceForm({ ...attendanceForm, note: e.target.value })} />
              <Button type="submit">Record attendance</Button>
            </form>
          </Panel>
          <Panel title="Submit leave request" subtitle="Submit a request for an employee using an active organization policy.">
            <form
              className="inline-actions"
              onSubmit={(event) => {
                event.preventDefault();
                act(async () => {
                  await send(`/people/employees/${leaveForm.employee_id}/leave`, {
                    policy_id: leaveForm.policy_id,
                    start_date: new Date(leaveForm.start_date).toISOString(),
                    end_date: new Date(leaveForm.end_date).toISOString(),
                    days: Number(leaveForm.days),
                    reason: leaveForm.reason,
                  });
                  setLeaveForm({
                    employee_id: "",
                    policy_id: "",
                    start_date: "",
                    end_date: "",
                    days: "1",
                    reason: "",
                  });
                  leaveRequests.reload();
                }, "Leave request submitted");
              }}
            >
              <select required aria-label="Leave employee" value={leaveForm.employee_id} onChange={(e) => setLeaveForm({ ...leaveForm, employee_id: e.target.value })}>
                <option value="">Select employee</option>
                {employees.map((x) => (
                  <option key={x.id} value={x.id}>
                    {x.employee_number}
                  </option>
                ))}
              </select>
              <select required aria-label="Leave policy" value={leaveForm.policy_id} onChange={(e) => setLeaveForm({ ...leaveForm, policy_id: e.target.value })}>
                <option value="">Select policy</option>
                {(policies.data?.items || []).map((x) => (
                  <option key={x.id} value={x.id}>
                    {x.name}
                  </option>
                ))}
              </select>
              <input required type="date" aria-label="Leave start date" value={leaveForm.start_date} onChange={(e) => setLeaveForm({ ...leaveForm, start_date: e.target.value })} />
              <input required type="date" aria-label="Leave end date" value={leaveForm.end_date} onChange={(e) => setLeaveForm({ ...leaveForm, end_date: e.target.value })} />
              <input required type="number" min="0.5" max="365" step="0.5" aria-label="Leave days" value={leaveForm.days} onChange={(e) => setLeaveForm({ ...leaveForm, days: e.target.value })} />
              <input placeholder="Reason" aria-label="Leave reason" value={leaveForm.reason} onChange={(e) => setLeaveForm({ ...leaveForm, reason: e.target.value })} />
              <Button type="submit">Submit leave</Button>
            </form>
          </Panel>
          <Panel title="Leave requests" subtitle="Review status and leave duration for the organization.">
            {leaveRequests.data?.items?.length ? (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Employee</th>
                      <th>Days</th>
                      <th>Dates</th>
                      <th>Status</th>
                      <th>Decision</th>
                    </tr>
                  </thead>
                  <tbody>
                    {leaveRequests.data.items.map((x) => (
                      <tr key={x.id}>
                        <td>{x.employee_id}</td>
                        <td>{x.days}</td>
                        <td>
                          {new Date(x.start_date).toLocaleDateString()} – {new Date(x.end_date).toLocaleDateString()}
                        </td>
                        <td>
                          <Badge>{x.status}</Badge>
                        </td>
                        <td>
                          {x.status === "PENDING" ? (
                            <div className="inline-actions">
                              <Button
                                onClick={() =>
                                  act(async () => {
                                    await send(`/people/leave/${x.id}/decision`, {
                                      decision: "APPROVED",
                                      note: "Approved by HR",
                                    });
                                    leaveRequests.reload();
                                  }, "Leave approved")
                                }
                              >
                                Approve
                              </Button>
                              <Button
                                variant="ghost"
                                onClick={() =>
                                  act(async () => {
                                    await send(`/people/leave/${x.id}/decision`, {
                                      decision: "REJECTED",
                                      note: "Rejected by HR",
                                    });
                                    leaveRequests.reload();
                                  }, "Leave rejected")
                                }
                              >
                                Reject
                              </Button>
                            </div>
                          ) : (
                            "—"
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <Empty title="No leave requests" text="Employee leave requests will appear here." />
            )}
          </Panel>
          <Panel title="Recent attendance" subtitle="Latest daily attendance records for the organization.">
            {attendance.data?.items?.length ? (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Employee</th>
                      <th>Date</th>
                      <th>Status</th>
                      <th>Hours</th>
                    </tr>
                  </thead>
                  <tbody>
                    {attendance.data.items.slice(0, 20).map((x) => (
                      <tr key={x.id}>
                        <td>{x.employee_id}</td>
                        <td>{new Date(x.work_date).toLocaleDateString()}</td>
                        <td>
                          <Badge>{x.status}</Badge>
                        </td>
                        <td>{x.hours}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <Empty title="No attendance records" text="Daily attendance records will appear here." />
            )}
          </Panel>
        </>
      )}
      <PayrollRegister visible={tab === "payroll"} />
      <PayrollAdjustmentPanel visible={tab === "payroll"} employees={employees} />
      <FlexiAllocationPanel visible={tab === "payroll"} employees={employees} />
      <PayrollAdvancePanel visible={tab === "payroll"} employees={employees} />
      <PayrollLoanPanel visible={tab === "payroll"} employees={employees} />
      <PayrollServicePanel visible={tab === "payroll"} employees={employees} />
      <PayrollFormulaPanel visible={tab === "payroll"} />
      <ExitRelievingLetterPanel visible={tab === "exit"} exits={exits.data?.items || []} />
      <FinalSettlementDetailsPanel visible={tab === "exit"} exits={exits.data?.items || []} />
      <VendorAuditPanel visible={tab === "audit"} />
      <EmployeeDetailsOperationsPanel visible={tab === "people"} employees={employees} />
      <EmployeePfProfilePanel visible={tab === "payroll"} employees={employees} />
      <PfBatchPanel visible={tab === "payroll"} />
      <PfBatchDownloadsPanel visible={tab === "payroll"} />
      <ItDeclarationPanel visible={tab === "payroll"} />
      <ItProofReviewPanel visible={tab === "payroll"} />
      <SelfServiceSummary visible={tab === "self"} />
      <SelfServiceWorkforcePanel visible={tab === "self"} key={JSON.stringify(self.data)} onSaved={self.reload} />
      <SelfServiceClockPanel visible={tab === "self"} />
      <SelfServiceOverviewPanel visible={tab === "self"} />
      <SelfServiceTeamOverviewPanel visible={tab === "self"} />
      <SelfServiceTeamUpdatesPanel visible={tab === "self"} />
      <SelfServiceBirthdayPanel visible={tab === "self"} />
      <SelfServiceCelebrationsPanel visible={tab === "self"} />
      <SelfServiceTimeTrackerPanel visible={tab === "self"} />
      <TimeTrackerPanel visible={tab === "leave"} />
      <EmployeeShiftCopyPanel visible={tab === "leave"} employees={employees} />
      <SelfServiceHrFormsPanel visible={tab === "self"} />
      <SelfServiceExitRequest visible={tab === "self"} onSaved={self.reload} />
      <PerformanceReviewQueue visible={tab === "performance"} />
      <AttendanceReport visible={tab === "reports"} />
      <ReportCatalogPanel visible={tab === "reports"} />
      <EmployeeDirectory visible={tab === "people"} />
      <EmployeeImportPanel
        visible={tab === "people"}
        onImported={() => {
          people.reload();
          dashboard.reload();
          audits.reload();
        }}
      />
      <EmployeeBenefitsPanel visible={tab === "people"} employees={employees} />
      <EmployeeAssetPanel visible={tab === "people"} employees={employees} />
      <EmployeeProjectPanel visible={tab === "people"} employees={employees} />
      <EmployeeProfileCardsPanel visible={tab === "people"} employees={employees} />
      <EmployeeTransferPanel visible={tab === "people"} employees={employees} />
      <EmployeeProfileEditor visible={tab === "people"} />
      <EmployeeReportingLine visible={tab === "people"} />
      <EmployeeReleaseWorkflowPanel visible={tab === "people"} />
      <OrganizationMembers visible={tab === "organization"} />
      <LaunchControls visible={tab === "launch"} />
      <PerformanceReviewEditor visible={tab === "performance"} />
      <SelfServiceLeaveBalances visible={tab === "self"} />
      <LeaveBalanceReport visible={tab === "leave"} />
      <LeaveCalendarPanel visible={tab === "leave"} />
      <CompanyDetailsPanel visible={tab === "organization"} />
      <PayrollComponentCatalogPanel visible={tab === "payroll"} />
      <PayrollPropertyActionPanel visible={tab === "payroll"} />
      <LeavePolicyConfigurator visible={tab === "leave"} />
      <AdminLeaveOperationsPanel visible={tab === "leave"} />
      <PurchaseOrderPanel visible={tab === "people"} />
      <OneTimeStatutoryPanel visible={tab === "compliance"} />
      <AttendanceImportPanel
        visible={tab === "leave"}
        onImported={() => {
          attendance.reload();
          audits.reload();
        }}
      />
      <ProhanceAttendancePanel visible={tab === "leave"} />
      <AttendanceShiftPanel visible={tab === "leave"} employees={employees} />
      <AttendanceRegularizationPanel visible={tab === "leave"} employees={employees} onReview={() => setTab("approvals")} />
      <LeaveGrantPanel visible={tab === "leave"} employees={employees} policies={policies.data?.items || []} />
      <LeaveEncashmentPanel visible={tab === "leave"} employees={employees} policies={policies.data?.items || []} />
      <SelfServiceSettlement visible={tab === "self"} />
      <ItDeclarationSelfServicePanel visible={tab === "self"} />
      <ConfirmationLetterSelfServicePanel visible={tab === "self"} />
      <ItCalculatorPanel visible={tab === "self"} />
      <ComplianceSummary visible={tab === "compliance"} />
      <EmployeeDocumentUploadPanel
        visible={tab === "compliance"}
        employees={employees}
        onUploaded={() => {
          compliance.reload();
          audits.reload();
        }}
      />
      <SelfServicePayslipHistory visible={tab === "self"} />
      <SelfServiceDocumentCatalogPanel visible={tab === "self"} />
      <ComplianceReviewQueue visible={tab === "compliance"} />
      <ComplianceDocumentEditor visible={tab === "compliance"} />
      <OfferOnboardingQueue visible={tab === "people"} />
      <CandidateOnboardingReviewQueue visible={tab === "people"} />
      <EmployeeConfirmationPanel visible={tab === "people"} />
      <RetentionPolicyEditor visible={tab === "compliance"} />
      <StatutoryConfigurationPanel visible={tab === "compliance"} />
      <StatutoryHolidayPanel visible={tab === "compliance"} />
      <StatutoryLocationPanel visible={tab === "compliance"} />
      <StatutoryControlsPanel visible={tab === "compliance"} />
      <StatutoryLawDetailsPanel visible={tab === "compliance"} />
      <StatutoryDashboardPanel visible={tab === "compliance"} />
      <FormDefinitionPanel visible={tab === "compliance"} />
    </div>
  );
}
