import json
from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, EmailStr, Field, HttpUrl, field_validator, model_validator


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class WorkforceDeploymentInput(Input):
    employee_id: str
    client_organization_id: str | None = None
    job_id: str | None = None
    title: str = Field(default="", max_length=160)
    status: Literal["PLANNED", "ACTIVE", "PAUSED", "COMPLETED", "CANCELLED", "BENCH"] = "PLANNED"
    utilization_percent: float = Field(default=100, ge=0, le=100)
    start_date: datetime | None = None
    end_date: datetime | None = None
    notes: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def validate_dates(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date must not be before start_date")
        return self


class WorkforceDeploymentTransitionInput(Input):
    status: Literal["ACTIVE", "PAUSED", "BENCH", "COMPLETED", "CANCELLED"]
    note: str = Field(default="", min_length=3, max_length=1000)


class WorkforceRedeploymentInput(Input):
    client_organization_id: str | None = None
    job_id: str | None = None
    title: str = Field(default="", max_length=160)
    utilization_percent: float = Field(default=100, ge=0, le=100)
    start_date: datetime | None = None
    end_date: datetime | None = None
    notes: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def validate_dates(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date must not be before start_date")
        return self


class TrainingCourseInput(Input):
    code: str = Field(min_length=2, max_length=60)
    title: str = Field(min_length=2, max_length=180)
    description: str = Field(default="", max_length=4000)
    duration_hours: float = Field(default=0, ge=0, le=10000)
    active: bool = True


class TrainingEnrollmentInput(Input):
    course_id: str
    employee_id: str
    due_at: datetime | None = None


class ApprenticeshipProgramInput(Input):
    code: str = Field(min_length=2, max_length=60)
    title: str = Field(min_length=2, max_length=180)
    occupation: str = Field(default="", max_length=160)
    duration_months: int = Field(default=12, ge=1, le=120)
    active: bool = True


class ApprenticeshipAgreementInput(Input):
    program_id: str
    training_course_id: str | None = None
    employee_id: str
    agreement_number: str = Field(min_length=2, max_length=80)
    start_date: datetime
    end_date: datetime | None = None
    stipend_monthly: float = Field(default=0, ge=0, le=10000000)
    external_reference: str = Field(default="", max_length=160)

    @model_validator(mode="after")
    def validate_dates(self):
        if self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date must not be before start_date")
        return self


class ApprenticeshipTransitionInput(Input):
    status: Literal["ACTIVE", "COMPLETED", "TERMINATED"]
    note: str = Field(default="", max_length=1000)


class MobilityCaseInput(Input):
    candidate_user_id: str
    employee_id: str | None = None
    job_id: str | None = None
    destination_country: str = Field(min_length=2, max_length=2)
    visa_type: str = Field(min_length=2, max_length=100)
    target_start_date: datetime | None = None
    notes: str = Field(default="", max_length=2000)

    @field_validator("destination_country")
    @classmethod
    def country_upper(cls, value: str):
        return value.upper()


class MobilityTransitionInput(Input):
    status: Literal["DOCUMENTS_PENDING", "IN_REVIEW", "APPROVED", "ON_HOLD", "COMPLETED", "CANCELLED"]
    note: str = Field(default="", max_length=1000)


class MobilityDocumentInput(Input):
    document_status: Literal["PENDING", "RECEIVED", "VERIFIED", "REJECTED"]
    note: str = Field(default="", max_length=500)


class GccEngagementInput(Input):
    name: str = Field(min_length=2, max_length=180)
    operating_country: str = Field(min_length=2, max_length=2)
    target_headcount: int = Field(default=0, ge=0, le=100000)
    planned_start_date: datetime | None = None
    notes: str = Field(default="", max_length=2000)

    @field_validator("operating_country")
    @classmethod
    def country_upper(cls, value: str):
        return value.upper()


class GccTransitionInput(Input):
    stage: Literal["FEASIBILITY", "SETUP", "STAFFING", "OPERATIONS", "BOT_TRANSITION", "CLOSED"]
    note: str = Field(default="", max_length=1000)


class ManagedServiceInput(Input):
    name: str = Field(min_length=2, max_length=180)
    client_organization_id: str | None = None
    project_id: str | None = None
    service_type: str = Field(min_length=2, max_length=80)
    sla_hours: int = Field(default=24, ge=1, le=100000)
    start_date: datetime | None = None
    end_date: datetime | None = None
    notes: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def validate_dates(self):
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date must not be before start_date")
        return self


class ManagedServiceTransitionInput(Input):
    status: Literal["PLANNED", "ACTIVE", "PAUSED", "COMPLETED", "CANCELLED"]
    note: str = Field(default="", max_length=1000)


class ManagedIncidentInput(Input):
    engagement_id: str
    title: str = Field(min_length=3, max_length=180)
    severity: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] = "MEDIUM"
    description: str = Field(default="", max_length=5000)
    assigned_to_id: str | None = None
    sla_due_at: datetime | None = None


class ManagedIncidentTransitionInput(Input):
    status: Literal["OPEN", "IN_PROGRESS", "RESOLVED", "CLOSED"]
    note: str = Field(default="", max_length=1000)


class IntegrationConnectionInput(Input):
    provider: str = Field(min_length=2, max_length=60)
    credentials: dict = Field(min_length=1)
    config: dict = Field(default_factory=dict)


class PatientSupportCaseInput(Input):
    patient_reference: str = Field(min_length=2, max_length=160)
    service_type: str = Field(min_length=2, max_length=100)
    assigned_to_id: str | None = None
    sla_due_at: datetime | None = None
    consent_recorded: bool
    notes: str = Field(default="", max_length=3000)


class PatientSupportTransitionInput(Input):
    status: Literal["OPEN", "IN_PROGRESS", "WAITING", "RESOLVED", "CLOSED"]
    note: str = Field(default="", max_length=1000)


class OrganizationUnitInput(Input):
    name: str = Field(min_length=2, max_length=160)
    unit_type: Literal["DEPARTMENT", "TEAM", "LOCATION", "COST_CENTER"] = "DEPARTMENT"
    code: str = Field(default="", max_length=40)
    parent_id: str | None = None
    manager_user_id: str | None = None


class PositionInput(Input):
    code: str = Field(min_length=1, max_length=40)
    title: str = Field(min_length=2, max_length=160)
    level: str = Field(default="", max_length=40)
    unit_id: str | None = None


class ApprovalDecisionInput(Input):
    decision: Literal["APPROVED", "REJECTED"]
    note: str = Field(default="", max_length=1000)


class EmployeeInput(Input):
    user_id: str
    employee_number: str = Field(min_length=1, max_length=40)
    unit_id: str | None = None
    position_id: str | None = None
    manager_id: str | None = None
    employment_type: Literal["FULL_TIME", "PART_TIME", "CONTRACT", "INTERN"] = "FULL_TIME"
    joined_at: datetime | None = None
    profile: dict = Field(default_factory=dict)


class EmployeeProfileUpdateInput(Input):
    profile: dict = Field(default_factory=dict)
    status: Literal["ONBOARDING", "ACTIVE", "EXIT_PENDING", "EXITED"] | None = None
    unit_id: str | None = None
    position_id: str | None = None
    manager_id: str | None = None


class EmployeeBenefitsInput(Input):
    insurance_provider: str = Field(default="", max_length=160)
    insurance_policy_number: str = Field(default="", max_length=80)
    insurance_sum_insured: float = Field(default=0, ge=0)
    family_members: list[dict] = Field(default_factory=list, max_length=20)

    @field_validator("family_members")
    @classmethod
    def validate_family_members(cls, value):
        for member in value:
            if not isinstance(member, dict) or not member.get("name") or not member.get("relationship"):
                raise ValueError("Each family member requires name and relationship")
        return value


class EmployeeAssetInput(Input):
    employee_id: str
    asset_code: str = Field(min_length=2, max_length=80)
    asset_type: str = Field(min_length=2, max_length=80)
    description: str = Field(default="", max_length=500)
    issued_at: datetime


class EmployeeProjectInput(Input):
    employee_id: str
    project_code: str = Field(min_length=2, max_length=80)
    project_name: str = Field(min_length=2, max_length=160)
    role: str = Field(default="", max_length=120)
    starts_at: datetime
    ends_at: datetime | None = None


class EmployeeTransferInput(Input):
    unit_id: str | None = None
    position_id: str | None = None
    effective_at: datetime
    reason: str = Field(min_length=2, max_length=1000)


class ItDeclarationInput(Input):
    financial_year: str = Field(pattern=r"^\d{4}-\d{2}$")
    tax_regime: Literal["OLD", "NEW"] = "OLD"
    components: dict[str, float] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_components(self):
        if any(value < 0 for value in self.components.values()):
            raise ValueError("Tax declaration amounts cannot be negative")
        return self


class ItDeclarationDecisionInput(Input):
    decision: Literal["APPROVED", "REJECTED"]
    note: str = Field(default="", max_length=1000)


class ItProofDocumentInput(Input):
    declaration_id: str
    component: str = Field(min_length=2, max_length=100)
    file_name: str = Field(min_length=1, max_length=255)
    content_base64: str = Field(min_length=1)
    vouched_amount: float = Field(default=0, ge=0)


class ItProofDecisionInput(Input):
    decision: Literal["APPROVED", "REJECTED"]
    note: str = Field(default="", max_length=1000)
    vouched_amount: float | None = Field(default=None, ge=0)


class StatutoryLocationInput(Input):
    code: str = Field(min_length=2, max_length=40)
    name: str = Field(min_length=2, max_length=120)
    state: str = Field(default="", max_length=80)
    address: str = Field(default="", max_length=500)
    active: bool = True


class FormDefinitionInput(Input):
    code: str = Field(min_length=2, max_length=60)
    name: str = Field(min_length=2, max_length=160)
    description: str = Field(default="", max_length=2000)
    fields: list[dict] = Field(default_factory=list, max_length=100)
    validations: dict = Field(default_factory=dict)
    transitions: list[dict] = Field(default_factory=list, max_length=100)
    active: bool = True


class FormSubmissionInput(Input):
    values: dict = Field(default_factory=dict)


class FormTransitionInput(Input):
    transition: str = Field(min_length=1, max_length=40)
    note: str = Field(default="", max_length=1000)


class EmployeeBulkImportInput(Input):
    rows: list[EmployeeInput] = Field(min_length=1, max_length=1000)
    dry_run: bool = True


class EmployeeSpreadsheetImportInput(Input):
    file_name: str = Field(min_length=1, max_length=255)
    base64_data: str = Field(min_length=1)
    dry_run: bool = True


class OnboardingReviewInput(Input):
    """Structured pre-onboarding data used by HR review and offer preparation."""

    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(default="", max_length=80)
    full_name: str = Field(min_length=1, max_length=160)
    father_name: str = Field(default="", max_length=160)
    gender: str = Field(default="", max_length=40)
    permanent_address: str = Field(default="", max_length=1000)
    present_address: str = Field(default="", max_length=1000)
    same_as_permanent_address: bool = False
    blood_group: str = Field(default="", max_length=10)
    mobile: str = Field(default="", max_length=40)
    email: EmailStr | None = None
    ctc: float | None = Field(default=None, ge=0)
    location: str = Field(default="", max_length=160)
    grade: str = Field(default="", max_length=40)
    reporting_manager: str = Field(default="", max_length=160)
    designation: str = Field(default="", max_length=160)
    department: str = Field(default="", max_length=160)
    candidate_type: str = Field(default="", max_length=40)
    employee_type: str = Field(default="FULL_TIME", max_length=40)
    joining_date: datetime | None = None
    laptop_required: bool = False
    additional_requirements: dict[str, bool | str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_dates(self):
        if self.joining_date is not None and self.joining_date.tzinfo is None:
            raise ValueError("Joining date must include a timezone")
        return self


class SelfServiceProfileInput(Input):
    phone: str = Field(default="", max_length=40)
    location: str = Field(default="", max_length=160)
    emergency_contact: dict = Field(default_factory=dict)


class LeaveRequestInput(Input):
    policy_id: str
    start_date: datetime
    end_date: datetime
    days: float = Field(gt=0, le=365)
    reason: str = Field(default="", max_length=1000)

    @model_validator(mode="after")
    def validate_dates(self):
        if self.start_date.tzinfo is None or self.end_date.tzinfo is None:
            raise ValueError("Leave dates must include a timezone")
        if self.end_date < self.start_date:
            raise ValueError("Leave end date must be on or after its start date")
        available_days = (self.end_date.date() - self.start_date.date()).days + 1
        if self.days > available_days:
            raise ValueError("Leave days cannot exceed the selected date range")
        return self


class LeavePolicyInput(Input):
    name: str = Field(min_length=2, max_length=100)
    leave_type: str = Field(min_length=2, max_length=40)
    annual_days: float = Field(ge=0, le=366)
    requires_approval: bool = True
    grant_frequency: Literal["ANNUAL", "MONTHLY", "QUARTERLY"] = "ANNUAL"
    carry_forward_days: float = Field(default=0, ge=0, le=366)
    weekend_rule: Literal["CALENDAR_DAYS", "EXCLUDE_WEEKENDS"] = "CALENDAR_DAYS"
    prorate_enabled: bool = False
    year_end_action: Literal["EXPIRE", "CARRY_FORWARD"] = "EXPIRE"


class LeaveGrantInput(Input):
    employee_id: str
    policy_id: str
    grant_year: int = Field(ge=2000, le=2200)
    days: float = Field(gt=0, le=366)
    reason: str = Field(default="", max_length=1000)


class PayrollRunInput(Input):
    period_start: datetime
    period_end: datetime

    @model_validator(mode="after")
    def validate_period(self):
        if self.period_start.tzinfo is None or self.period_end.tzinfo is None:
            raise ValueError("Payroll period dates must include a timezone")
        if self.period_end < self.period_start:
            raise ValueError("Payroll period end must be on or after its start")
        return self


class SalaryInput(Input):
    currency: str = Field(default="INR", min_length=3, max_length=3, pattern=r"^[A-Z]{3}$")
    components: dict[str, float] = Field(default_factory=dict)
    effective_from: datetime

    @model_validator(mode="after")
    def validate_effective_date(self):
        if self.effective_from.tzinfo is None:
            raise ValueError("Salary effective date must include a timezone")
        return self


class PayrollAdvanceInput(Input):
    employee_id: str
    amount: float = Field(gt=0)
    installments: int = Field(default=1, ge=1, le=120)
    note: str = Field(default="", max_length=2000)


class PayrollLoanInput(Input):
    employee_id: str
    principal: float = Field(gt=0)
    installments: int = Field(default=1, ge=1, le=120)
    interest_rate: float = Field(default=0, ge=0, le=100)
    note: str = Field(default="", max_length=2000)


class PayrollServiceEnablementInput(Input):
    employee_id: str
    enabled: bool


class PayrollAdjustmentInput(Input):
    employee_id: str
    adjustment_type: Literal["ARREAR", "REIMBURSEMENT", "FLEXI_ALLOCATION", "LOP", "OVERRIDE"]
    amount: float = Field(ge=0)
    period_year: int = Field(ge=2000, le=2100)
    period_month: int = Field(ge=1, le=12)
    note: str = Field(default="", max_length=2000)


class SelfServiceReimbursementInput(Input):
    amount: float = Field(gt=0)
    period_year: int = Field(ge=2000, le=2100)
    period_month: int = Field(ge=1, le=12)
    note: str = Field(min_length=2, max_length=2000)


class FlexiAllocationInput(Input):
    employee_id: str
    component: str = Field(min_length=2, max_length=120)
    amount: float = Field(ge=0)
    period_year: int = Field(ge=2000, le=2100)
    period_month: int = Field(ge=1, le=12)
    note: str = Field(default="", max_length=2000)


class PerformanceReviewInput(Input):
    goals: dict = Field(default_factory=dict)
    rating: float | None = Field(default=None, ge=0, le=5)
    status: Literal["DRAFT", "SUBMITTED", "ACKNOWLEDGED"] = "DRAFT"


class PerformanceCycleInput(Input):
    name: str = Field(min_length=2, max_length=120)
    starts_at: datetime
    ends_at: datetime

    @model_validator(mode="after")
    def validate_cycle(self):
        if self.starts_at.tzinfo is None or self.ends_at.tzinfo is None:
            raise ValueError("Performance cycle dates must include a timezone")
        if self.ends_at <= self.starts_at:
            raise ValueError("Performance cycle end must be after its start")
        return self


class ExitCaseInput(Input):
    reason: str = Field(min_length=2, max_length=2000)
    last_working_day: datetime | None = None
    checklist: dict = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_last_working_day(self):
        if self.last_working_day is not None and self.last_working_day.tzinfo is None:
            raise ValueError("Last working day must include a timezone")
        return self


class RelievingLetterInput(Input):
    note: str = Field(default="", max_length=1000)


class EmployeeDocumentInput(Input):
    document_type: str = Field(min_length=2, max_length=50)
    storage_key: str = Field(min_length=1, max_length=255)
    expires_at: datetime | None = None
    metadata_json: dict = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_expiry(self):
        if self.expires_at is not None and self.expires_at.tzinfo is None:
            raise ValueError("Document expiry must include a timezone")
        return self


class EmployeeDocumentUpdateInput(Input):
    storage_key: str | None = Field(default=None, min_length=1, max_length=255)
    expires_at: datetime | None = None
    metadata_json: dict | None = None

    @model_validator(mode="after")
    def validate_update(self):
        if self.expires_at is not None and self.expires_at.tzinfo is None:
            raise ValueError("Document expiry must include a timezone")
        if self.storage_key is None and self.expires_at is None and self.metadata_json is None:
            raise ValueError("At least one document field must be updated")
        return self


class StatutoryConfigurationInput(Input):
    config_type: Literal[
        "ESTABLISHMENT",
        "LAW",
        "ACT",
        "FORM",
        "LOCATION",
        "HOLIDAY",
        "HIERARCHY",
        "UPLOAD_TEMPLATE",
        "REGISTER",
        "REPORT",
    ]
    code: str = Field(min_length=1, max_length=80)
    name: str = Field(min_length=2, max_length=200)
    state: str = Field(default="ALL", max_length=80)
    settings: dict = Field(default_factory=dict)
    active: bool = True


class StatutoryHolidayInput(Input):
    holiday_date: datetime
    name: str = Field(min_length=2, max_length=160)
    state: str = Field(default="ALL", min_length=2, max_length=80)
    active: bool = True

    @model_validator(mode="after")
    def validate_date(self):
        if self.holiday_date.tzinfo is None:
            raise ValueError("Holiday date must include a timezone")
        return self


class StatutoryFinancialYearInput(Input):
    start_year: int = Field(ge=2000, le=2100)
    label: str = Field(default="", max_length=30)
    active: bool = True


class StatutoryLocationExclusionInput(Input):
    location_id: str = Field(min_length=1, max_length=80)
    excluded: bool = True
    reason: str = Field(default="", max_length=500)


class HraCalculationInput(Input):
    basic_salary_monthly: float = Field(gt=0)
    hra_received_monthly: float = Field(ge=0)
    rent_paid_monthly: float = Field(ge=0)
    city_type: Literal["METRO", "NON_METRO"] = "NON_METRO"
    months: int = Field(default=12, ge=1, le=12)

    @model_validator(mode="after")
    def validate_rent(self):
        if self.rent_paid_monthly == 0 and self.hra_received_monthly > 0:
            raise ValueError("Rent paid is required when HRA is received")
        return self


class PfContributionInput(Input):
    gross_basic_monthly: float = Field(gt=0)
    wage_ceiling: float = Field(default=15000, gt=0)
    employee_rate: float = Field(default=0.12, gt=0, le=1)
    employer_rate: float = Field(default=0.12, gt=0, le=1)
    eps_rate: float = Field(default=0.0833, ge=0, le=1)
    months: int = Field(default=1, ge=1, le=12)
    use_ceiling: bool = True

    @model_validator(mode="after")
    def validate_rates(self):
        if self.eps_rate > self.employer_rate:
            raise ValueError("EPS rate cannot exceed employer PF rate")
        return self


class PfMonthlyInputRow(Input):
    employee_number: str = Field(min_length=1, max_length=40)
    uan: str | None = Field(default=None, max_length=30)
    gross_basic_monthly: float = Field(gt=0)
    working_days: float = Field(default=26, gt=0, le=31)
    employee_pf: float | None = Field(default=None, ge=0)
    employer_pf: float | None = Field(default=None, ge=0)


class PfMonthlyValidationInput(Input):
    rows: list[PfMonthlyInputRow] = Field(min_length=1, max_length=5000)
    wage_ceiling: float = Field(default=15000, gt=0)
    employee_rate: float = Field(default=0.12, gt=0, le=1)
    employer_rate: float = Field(default=0.12, gt=0, le=1)
    eps_rate: float = Field(default=0.0833, ge=0, le=1)
    use_ceiling: bool = True

    @model_validator(mode="after")
    def validate_rates(self):
        if self.eps_rate > self.employer_rate:
            raise ValueError("EPS rate cannot exceed employer PF rate")
        return self


class PfMonthlyBatchInput(PfMonthlyValidationInput):
    period_year: int = Field(ge=2000, le=2100)
    period_month: int = Field(ge=1, le=12)


class PfPortalCredentialInput(Input):
    portal: Literal["EPFO"] = "EPFO"
    username: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=1, max_length=500)


class PfClientInputConversionInput(Input):
    file_name: str = Field(min_length=1, max_length=180)
    file_base64: str = Field(min_length=1)
    column_mapping: dict[str, str] = Field(default_factory=dict)


class EmployeeStatutoryProfileInput(Input):
    uan: str = Field(default="", max_length=30)
    pf_number: str = Field(default="", max_length=40)
    esi_number: str = Field(default="", max_length=40)
    pf_eligible: bool = True


class OnboardingDocumentUploadInput(Input):
    document_type: str = Field(min_length=2, max_length=50)
    file_name: str = Field(min_length=1, max_length=180)
    base64_data: str = Field(min_length=1)
    expires_at: datetime | None = None

    @model_validator(mode="after")
    def validate_upload(self):
        if self.expires_at is not None and self.expires_at.tzinfo is None:
            raise ValueError("Document expiry must include a timezone")
        if "/" in self.file_name or "\\" in self.file_name or self.file_name in {".", ".."}:
            raise ValueError("File name must not contain a path")
        return self


class OnboardingLetterReleaseInput(Input):
    letter_type: Literal["OFFER", "APPOINTMENT", "IT_ACCESS"]
    mail_cc: str = Field(default="", max_length=1000)
    note: str = Field(default="", max_length=1000)


class EmployeeConfirmationInput(Input):
    recommendation: Literal["CONFIRM", "EXTEND", "DO_NOT_CONFIRM"]
    rating: float | None = Field(default=None, ge=0, le=5)
    strengths: str = Field(default="", max_length=4000)
    improvement_areas: str = Field(default="", max_length=4000)
    review_period_end: datetime | None = None
    note: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def validate_review_date(self):
        if self.review_period_end is not None and self.review_period_end.tzinfo is None:
            raise ValueError("Review period end must include a timezone")
        if self.recommendation == "CONFIRM" and self.rating is None:
            raise ValueError("A rating is required for confirmation")
        return self


class ConfirmationLetterInput(Input):
    letter_type: Literal["CONFIRMATION", "FINAL_CONFIRMATION"]
    note: str = Field(default="", max_length=1000)


class AttendanceInput(Input):
    work_date: datetime
    status: Literal["PRESENT", "ABSENT", "LEAVE", "HOLIDAY", "HALF_DAY"] = "PRESENT"
    hours: float = Field(default=0, ge=0, le=24)
    note: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def validate_work_date(self):
        if self.work_date.tzinfo is None:
            raise ValueError("Attendance date must include a timezone")
        return self


class AttendanceBulkImportInput(Input):
    rows: list[dict] = Field(min_length=1, max_length=5000)
    dry_run: bool = True

    @model_validator(mode="after")
    def validate_rows(self):
        for row in self.rows:
            AttendanceInput.model_validate({key: value for key, value in row.items() if key != "employee_id"})
            if not row.get("employee_id"):
                raise ValueError("Each attendance row requires employee_id")
        return self


class WorkShiftInput(Input):
    code: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=2, max_length=120)
    start_time: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    end_time: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")


class EmployeeShiftAssignmentInput(Input):
    employee_id: str
    shift_id: str
    effective_from: datetime
    effective_to: datetime | None = None

    @model_validator(mode="after")
    def validate_dates(self):
        if self.effective_from.tzinfo is None or (self.effective_to and self.effective_to.tzinfo is None):
            raise ValueError("Shift assignment dates must include a timezone")
        if self.effective_to and self.effective_to < self.effective_from:
            raise ValueError("Shift assignment end must be after its start")
        return self


class EmployeeShiftCopyInput(Input):
    source_employee_id: str
    target_employee_id: str
    effective_from: datetime


class AttendanceRegularizationInput(Input):
    requested_status: Literal["PRESENT", "ABSENT", "LEAVE", "HOLIDAY", "HALF_DAY"]
    requested_hours: float = Field(default=0, ge=0, le=24)
    reason: str = Field(min_length=2, max_length=1000)


class AttendanceUpdateInput(Input):
    status: Literal["PRESENT", "ABSENT", "LEAVE", "HOLIDAY", "HALF_DAY"]
    hours: float = Field(default=0, ge=0, le=24)
    note: str = Field(default="", max_length=1000)


class TimeTrackerInput(Input):
    work_date: datetime
    start_at: datetime
    end_at: datetime | None = None
    description: str = Field(default="", max_length=1000)
    hours: float = Field(default=0, ge=0, le=24)


class WorkforceMonitoringPolicyInput(Input):
    collection_mode: Literal["ATTENDANCE_ONLY", "WORK_SESSIONS"] = "ATTENDANCE_ONLY"
    consent_required: bool = True
    idle_threshold_minutes: int = Field(default=15, ge=1, le=240)
    retention_days: int = Field(default=90, ge=1, le=3650)
    allowed_signals: list[Literal["attendance", "work_sessions"]] = Field(
        default_factory=lambda: ["attendance"], max_length=2
    )

    @field_validator("allowed_signals")
    @classmethod
    def validate_allowed_signals(cls, value):
        if len(value) != len(set(value)):
            raise ValueError("Monitoring signals must be unique")
        return value

    @model_validator(mode="after")
    def validate_collection_mode(self):
        if self.collection_mode == "ATTENDANCE_ONLY" and "work_sessions" in self.allowed_signals:
            raise ValueError("ATTENDANCE_ONLY policies cannot allow work-session collection")
        return self


class WorkforceDeviceInput(Input):
    device_key: str = Field(min_length=8, max_length=120)
    name: str = Field(default="", max_length=160)
    platform: str = Field(default="unknown", max_length=40)
    agent_version: str = Field(default="", max_length=40)


class WorkforceSessionInput(Input):
    device_key: str = Field(min_length=8, max_length=120)
    client_event_id: str = Field(min_length=8, max_length=120)
    started_at: datetime
    ended_at: datetime | None = None
    active_minutes: int = Field(default=0, ge=0, le=1440)

    @model_validator(mode="after")
    def validate_session_window(self):
        if self.started_at.tzinfo is None or (self.ended_at is not None and self.ended_at.tzinfo is None):
            raise ValueError("Work-session timestamps must include a timezone")
        if self.ended_at is not None and self.ended_at < self.started_at:
            raise ValueError("Work-session end must be on or after its start")
        return self


class StatusDecisionInput(Input):
    decision: Literal["APPROVED", "REJECTED", "COMPLETED", "CANCELLED", "PAID"]
    note: str = Field(default="", max_length=1000)


class OnboardingCompletionInput(Input):
    checklist: dict[str, bool] = Field(default_factory=dict)
    note: str = Field(default="", max_length=1000)

    @model_validator(mode="after")
    def validate_checklist(self):
        if not self.checklist or not all(self.checklist.values()):
            raise ValueError("All onboarding checklist items must be provided and complete")
        return self


class SettlementInput(Input):
    final_salary: float = Field(default=0, ge=0)
    leave_encashment: float = Field(default=0, ge=0)
    reimbursements: float = Field(default=0, ge=0)
    deductions: float = Field(default=0, ge=0)
    note: str = Field(default="", max_length=1000)


class SavedSearchInput(Input):
    name: str = Field(min_length=1, max_length=80)
    query: str = Field(default="", max_length=1000)
    alert_enabled: bool = False
    frequency: Literal["daily", "weekly"] = "daily"


class Login(Input):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)


class PasswordChange(Input):
    current_password: str = Field(min_length=10, max_length=128)
    new_password: str = Field(min_length=10, max_length=128)


class AccountDeactivate(Input):
    password: str = Field(min_length=10, max_length=128)
    confirmation: str = Field(pattern=r"^DEACTIVATE ACCOUNT$")


class PasswordRecoveryRequest(Input):
    email: EmailStr


class PasswordRecoveryReset(Input):
    token: str = Field(min_length=20, max_length=2000)
    new_password: str = Field(min_length=10, max_length=128)


class EmailVerification(Input):
    token: str = Field(min_length=20, max_length=2000)


class MfaCode(Input):
    code: str = Field(min_length=6, max_length=32, pattern=r"^[A-Za-z0-9]+$")
    challenge: str | None = None


class ProductEventInput(Input):
    event: str = Field(pattern=r"^[a-z][a-z0-9_.-]{2,60}$")
    properties: dict[str, str | int | float | bool] = Field(default_factory=dict, max_length=20)


class PrivacyPreferences(Input):
    analytics_opt_out: bool = False
    retention_days: int = Field(default=365, ge=30, le=3650)


class LegalHoldInput(Input):
    subject_type: Literal["USER", "RESUME"]
    subject_id: str = Field(min_length=1, max_length=36)
    reason: str = Field(min_length=1, max_length=500)


class ConsentInput(Input):
    purpose: str = Field(min_length=1, max_length=80, pattern=r"^[a-z][a-z0-9_.-]*$")
    version: str = Field(min_length=1, max_length=40)
    source: str = Field(default="settings", min_length=1, max_length=40)


class Register(Login):
    name: str = Field(min_length=2, max_length=120)
    account_type: Literal["candidate", "agency", "company"] = "candidate"
    organization_name: str | None = Field(default=None, min_length=2, max_length=160)
    organization_contact_email: EmailStr | None = None
    organization_phone: str = Field(default="", max_length=40)
    organization_website: HttpUrl | None = None
    verification_information: str = Field(default="", max_length=5000)


class ProfileInput(Input):
    full_name: str = Field(default="", max_length=120)
    email: EmailStr | None = None
    phone: str = Field(default="", max_length=40)
    location: str = Field(default="", max_length=160)
    current_company: str = Field(default="", max_length=160)
    designation: str = Field(default="", max_length=160)
    experience: float = Field(default=0, ge=0, le=70)
    skills: list[str] = Field(default_factory=list, max_length=100)
    primary_skills: list[str] = Field(default_factory=list, max_length=100)
    secondary_skills: list[str] = Field(default_factory=list, max_length=100)
    preferred_locations: list[str] = Field(default_factory=list, max_length=50)
    work_mode: Literal["Any", "Remote", "Hybrid", "Onsite"] = "Any"
    current_salary: float | None = Field(default=None, ge=0)
    expected_salary: float | None = Field(default=None, ge=0)
    currency: str = Field(default="INR", min_length=3, max_length=3, pattern=r"^[A-Z]{3}$")
    notice_days: int = Field(default=30, ge=0, le=365)
    work_authorization: str = Field(default="", max_length=120)
    education: str = Field(default="", max_length=5000)
    certifications: list[str] = Field(default_factory=list, max_length=100)
    portfolio: str = Field(default="", max_length=500)
    github: str = Field(default="", max_length=500)
    linkedin: str = Field(default="", max_length=500)
    naukri: str = Field(default="", max_length=500)
    summary: str = Field(default="", max_length=10000)

    @field_validator("skills", "primary_skills", "secondary_skills", "preferred_locations", "certifications")
    @classmethod
    def bounded_list_items(cls, value):
        if any(len(item) > 160 for item in value):
            raise ValueError("Each profile list entry must be at most 160 characters")
        return value


class CandidatePrivacyInput(Input):
    recruiter_discoverable: bool = True
    company_profile_visible: bool = True
    agency_profile_visible: bool = False
    phone_visible: bool = False
    email_visible: bool = True
    resume_public: bool = False
    open_to_work: bool = True
    hide_current_employer: bool = True


class CandidateShareConsentInput(Input):
    application_id: str
    target_type: Literal["COMPANY", "AGENCY"]
    target_id: str
    recruiter_user_id: str | None = None
    resume_id: str | None = None
    scope: dict = Field(default_factory=dict)
    consent_types: list[str] = Field(default_factory=list, max_length=20)
    consent_method: str = Field(default="candidate_portal", max_length=40)
    expires_at: datetime | None = None


class CandidateOnboardingUpdateInput(Input):
    candidate_data: dict = Field(default_factory=dict)
    item_status: dict[
        str,
        Literal[
            "NOT_STARTED",
            "REQUESTED",
            "UPLOADED",
            "UNDER_REVIEW",
            "ACCEPTED",
            "REJECTED",
            "RESUBMISSION_REQUIRED",
            "COMPLETED",
        ],
    ] = Field(default_factory=dict)


class CandidateOnboardingDataInput(Input):
    """Typed, candidate-editable onboarding data with sensitive values kept bounded."""

    legal_name: str = Field(default="", max_length=160)
    first_name: str = Field(default="", max_length=80)
    last_name: str = Field(default="", max_length=80)
    email: EmailStr | None = None
    phone: str = Field(default="", max_length=40)
    present_address: str = Field(default="", max_length=1000)
    permanent_address: str = Field(default="", max_length=1000)
    same_as_permanent_address: bool = False
    emergency_contact: dict = Field(default_factory=dict)
    bank_details: dict = Field(default_factory=dict)
    tax_information: dict = Field(default_factory=dict)
    nominee: dict = Field(default_factory=dict)
    declarations: dict = Field(default_factory=dict)


class CandidateOnboardingItemReviewInput(Input):
    status: Literal["UNDER_REVIEW", "ACCEPTED", "REJECTED", "RESUBMISSION_REQUIRED", "COMPLETED"]
    note: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def require_rejection_note(self):
        if self.status in {"REJECTED", "RESUBMISSION_REQUIRED"} and not self.note.strip():
            raise ValueError("A review note is required when an item needs changes")
        return self


class CandidateApplicationWithdrawInput(Input):
    note: str = Field(default="Candidate withdrew this application.", min_length=3, max_length=2000)


class CandidateOnboardingSubmitInput(Input):
    note: str = Field(default="", max_length=2000)


DEFAULT_WEIGHTS = {
    "skills": 40,
    "experience": 20,
    "location": 10,
    "salary": 10,
    "work_mode": 10,
    "education": 0,
    "keywords": 10,
}


class Weights(Input):
    weights: dict[str, float]

    @field_validator("weights")
    @classmethod
    def validate_weights(cls, value):
        if set(value) != set(DEFAULT_WEIGHTS) or any(not 0 <= v <= 100 for v in value.values()):
            raise ValueError("Provide all seven matching weights, each between 0 and 100")
        if abs(sum(value.values()) - 100) > 0.001:
            raise ValueError("Matching weights must total 100%")
        return value


class RoleConfig(Input):
    keywords: list[str] = Field(default_factory=list, max_length=50)
    alternative_titles: list[str] = Field(default_factory=list, max_length=30)
    required_skills: list[str] = Field(default_factory=list, max_length=50)
    preferred_skills: list[str] = Field(default_factory=list, max_length=50)
    excluded_keywords: list[str] = Field(default_factory=list, max_length=50)
    locations: list[str] = Field(default_factory=list, max_length=30)
    work_mode: Literal["Any", "Remote", "Hybrid", "Onsite"] = "Any"
    experience_min: float = Field(default=0, ge=0, le=70)
    experience_max: float = Field(default=15, ge=0, le=70)
    salary_min: float | None = Field(default=None, ge=0)
    salary_max: float | None = Field(default=None, ge=0)
    currency: str = Field(default="INR", min_length=3, max_length=3, pattern=r"^[A-Z]{3}$")
    employment_type: Literal["Any", "Full Time", "Contract", "Part Time"] = "Full Time"
    notice_days: int = Field(default=30, ge=0, le=365)
    application_mode: Literal["manual", "semi", "automatic"] = "manual"
    daily_application_limit: int = Field(default=10, ge=0, le=100)
    daily_search_limit: int = Field(default=100, ge=1, le=1000)
    minimum_match: float = Field(default=70, ge=0, le=100)
    max_age_days: int = Field(default=30, ge=1, le=365)
    source_ids: list[str] = Field(default_factory=list, max_length=25)
    email_template_id: str | None = None
    email_enabled: bool = False
    email_provider: Literal["smtp", "gmail", "outlook"] = "smtp"
    daily_email_draft_limit: int = Field(default=10, ge=0, le=50)

    @model_validator(mode="after")
    def ranges(self):
        if self.email_enabled and not self.email_template_id:
            raise ValueError("Select an outreach template before enabling automatic drafts")
        if self.experience_max < self.experience_min:
            raise ValueError("Maximum experience must be at least minimum experience")
        if self.salary_min is not None and self.salary_max is not None and self.salary_max < self.salary_min:
            raise ValueError("Maximum salary must be at least minimum salary")
        return self

    @field_validator(
        "keywords",
        "alternative_titles",
        "required_skills",
        "preferred_skills",
        "excluded_keywords",
        "locations",
    )
    @classmethod
    def bounded_terms(cls, value):
        if any(len(item) > 160 for item in value):
            raise ValueError("Each role filter must be at most 160 characters")
        return value


class RoleInput(Input):
    name: str = Field(min_length=2, max_length=160)
    enabled: bool = True
    resume_id: str | None = None
    config: RoleConfig = Field(default_factory=RoleConfig)


class SourceConfig(Input):
    board: str = Field(default="", max_length=100, pattern=r"^[a-zA-Z0-9_-]*$")
    company: str = Field(default="", max_length=160)
    search_enabled: bool = True
    application_enabled: bool = False
    email_enabled: bool = False
    daily_limit: int = Field(default=20, ge=1, le=100)
    requests_per_hour: int = Field(default=5, ge=1, le=30)
    authorization_confirmed: bool = False


class SourceInput(Input):
    name: str = Field(min_length=2, max_length=100)
    adapter: Literal[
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
    ] = "manual"
    enabled: bool = False
    config: SourceConfig = Field(default_factory=SourceConfig)

    @model_validator(mode="after")
    def capabilities(self):
        if self.adapter in {"greenhouse", "lever"} and self.enabled and not self.config.board:
            raise ValueError("A public board identifier is required")
        if self.config.application_enabled:
            raise ValueError("Submission is MANUAL for these adapters; use the prepared application and source link")
        return self


class JobInput(Input):
    title: str = Field(min_length=2, max_length=200)
    company: str = Field(min_length=1, max_length=160)
    location: str = Field(default="", max_length=200)
    description: str = Field(min_length=20, max_length=100000)
    url: HttpUrl
    source_id: str
    external_id: str = Field(min_length=1, max_length=200)
    skills: list[str] = Field(default_factory=list, max_length=100)
    work_mode: Literal["Unknown", "Remote", "Hybrid", "Onsite"] = "Unknown"
    employment_type: str = Field(default="Unknown", max_length=80)
    salary_min: float | None = Field(default=None, ge=0)
    salary_max: float | None = Field(default=None, ge=0)
    currency: str = Field(default="INR", min_length=3, max_length=3, pattern=r"^[A-Z]{3}$")

    experience_min: float | None = Field(default=None, ge=0, le=70)
    experience_max: float | None = Field(default=None, ge=0, le=70)
    education: str = Field(default="", max_length=5000)
    posted_at: datetime | None = None

    @model_validator(mode="after")
    def salary_range(self):
        if self.salary_min is not None and self.salary_max is not None and self.salary_max < self.salary_min:
            raise ValueError("Maximum salary must be at least minimum salary")
        return self

    @field_validator("url")
    @classmethod
    def no_url_credentials(cls, value):
        if value.username or value.password:
            raise ValueError("URLs cannot contain credentials")
        return value


class ApplicationInput(Input):
    job_id: str
    role_id: str


class ApplicationDecisionInput(Input):
    status: Literal[
        "SHORTLISTED",
        "REJECTED",
        "INFO_REQUESTED",
        "ON_HOLD",
        "INTERVIEW_APPROVED",
        "OFFER",
        "OFFER_ACCEPTED",
        "OFFER_DECLINED",
        "HIRED",
    ]
    reason: str = Field(default="", max_length=2000)


class ManualReviewRequest(Input):
    reason: str = Field(min_length=5, max_length=2000)


class ApplicationStageInput(Input):
    stage_id: str
    note: str = Field(min_length=3, max_length=2000)


class OfferInput(Input):
    title: str = Field(min_length=2, max_length=160)
    salary: float | None = Field(default=None, ge=0)
    currency: str = Field(default="INR", min_length=3, max_length=3, pattern=r"^[A-Z]{3}$")
    start_date: datetime | None = None
    expires_at: datetime | None = None
    terms: str = Field(default="", max_length=20000)

    @model_validator(mode="after")
    def validate_dates(self):
        if self.start_date and self.start_date.tzinfo is None:
            raise ValueError("Start date must include a timezone")
        if self.expires_at and self.expires_at.tzinfo is None:
            raise ValueError("Offer expiry must include a timezone")
        return self


class OfferDecisionInput(Input):
    decision: Literal["ACCEPT", "DECLINE"]
    note: str = Field(min_length=3, max_length=2000)


class OfferApprovalDecisionInput(Input):
    decision: Literal["APPROVE", "REJECT"]
    note: str = Field(default="", max_length=2000)


INTERVIEW_TYPES = {
    "AI",
    "RECRUITER_SCREEN",
    "Q_AND_A",
    "TECHNICAL_ASSESSMENT",
    "CODING_TASK",
    "LIVE_VIDEO",
    "BROWSER_ASSESSMENT",
    "HUMAN_INTERVIEW",
    "HR_MANAGERIAL",
}


class InterviewRoundInput(Input):
    name: str = Field(min_length=2, max_length=160)
    position: int = Field(ge=1, le=100)
    interview_type: str
    config: dict = Field(default_factory=dict)

    @field_validator("interview_type")
    @classmethod
    def valid_interview_type(cls, value):
        if value not in INTERVIEW_TYPES:
            raise ValueError("Unsupported interview type")
        return value


class InterviewWorkflowInput(Input):
    rounds: list[InterviewRoundInput] = Field(max_length=100)

    @model_validator(mode="after")
    def ordered_unique_rounds(self):
        positions = [round.position for round in self.rounds]
        if len(positions) != len(set(positions)) or positions != sorted(positions):
            raise ValueError("Interview rounds must have unique, ascending positions")
        return self


RECRUITMENT_STAGE_TYPES = {"SCREENING", "ASSESSMENT", "INTERVIEW", "OFFER", "DECISION", "CUSTOM"}


class RecruitmentStageInput(Input):
    key: str = Field(min_length=2, max_length=40, pattern=r"^[a-zA-Z0-9_-]+$")
    name: str = Field(min_length=2, max_length=160)
    position: int = Field(ge=1, le=100)
    stage_type: str = "CUSTOM"
    visibility: Literal["INTERNAL", "COMPANY", "BOTH"] = "BOTH"
    config: dict = Field(default_factory=dict)

    @field_validator("stage_type")
    @classmethod
    def valid_stage_type(cls, value):
        if value not in RECRUITMENT_STAGE_TYPES:
            raise ValueError("Unsupported recruitment stage type")
        return value


class RecruitmentWorkflowInput(Input):
    stages: list[RecruitmentStageInput] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def ordered_unique_stages(self):
        positions = [stage.position for stage in self.stages]
        keys = [stage.key.casefold() for stage in self.stages]
        if len(positions) != len(set(positions)) or positions != sorted(positions):
            raise ValueError("Recruitment stages must have unique, ascending positions")
        if len(keys) != len(set(keys)):
            raise ValueError("Recruitment stage keys must be unique")
        return self


class InterviewScheduleInput(Input):
    scheduled_for: datetime

    @field_validator("scheduled_for")
    @classmethod
    def timezone_required(cls, value):
        if value.tzinfo is None:
            raise ValueError("Scheduled time must include a timezone")
        return value


class CalendarSyncInput(Input):
    provider: Literal["google_calendar", "outlook_calendar"]


class InterviewCompletionInput(Input):
    idempotency_key: str = Field(min_length=8, max_length=100)
    evidence: dict = Field(default_factory=dict)
    result: dict = Field(default_factory=dict)


class InterviewProgressInput(Input):
    completed_tasks: list[str] = Field(default_factory=list, max_length=500)
    responses: dict = Field(default_factory=dict)


class AssessmentResponseInput(Input):
    question_id: str = Field(min_length=1, max_length=64)
    answer_text: str = Field(default="", max_length=100000)
    answer_payload: dict = Field(default_factory=dict)

    @field_validator("answer_payload")
    @classmethod
    def bounded_answer_payload(cls, value):
        if len(json.dumps(value, ensure_ascii=False, default=str)) > 2_000_000:
            raise ValueError("Assessment evidence is too large")
        return value


class ProctoringIncidentInput(Input):
    incident_type: str = Field(min_length=2, max_length=60)
    severity: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"] = "LOW"
    description: str = Field(default="", max_length=4000)
    evidence_reference: str | None = Field(default=None, max_length=300)
    candidate_explanation: str = Field(default="", max_length=4000)
    metadata: dict = Field(default_factory=dict)


class AssessmentQuestionInput(Input):
    role_id: str
    subject_id: str
    question_type_id: str
    difficulty_code: Literal["EASY", "MODERATE", "ADVANCED", "EXPERT"]
    experience_level_code: str = Field(min_length=2, max_length=40)
    prompt: str = Field(min_length=10, max_length=30000)
    reference_answer: str = Field(default="", max_length=30000)
    explanation: str = Field(default="", max_length=30000)
    evaluation_criteria: dict = Field(default_factory=dict)
    expected_keywords: list[str] = Field(default_factory=list, max_length=100)
    common_incorrect_answers: list[str] = Field(default_factory=list, max_length=100)
    scoring_criteria: dict = Field(default_factory=dict)
    practical_scenario: str = Field(default="", max_length=10000)
    time_limit_seconds: int = Field(default=300, ge=15, le=7200)
    marks: float = Field(default=1, gt=0, le=100)


class AssessmentQuestionValidationInput(Input):
    status: Literal["VALIDATED", "REJECTED", "APPROVED"]
    notes: str = Field(default="", max_length=4000)
    score: float | None = Field(default=None, ge=0, le=100)


class InterviewFailureInput(Input):
    reason: str = Field(min_length=3, max_length=2000)
    recoverable: bool = True


class InterviewStartInput(Input):
    consent: bool = False
    ai_disclosure_consent: bool = False
    accessibility_request: str = Field(default="", max_length=1000)
    language: str = Field(default="", max_length=80)
    readiness: dict = Field(default_factory=dict)


class InterviewRetryInput(Input):
    reason: str = Field(min_length=3, max_length=2000)

    @field_validator("reason")
    @classmethod
    def meaningful_reason(cls, value):
        if len(value.strip()) < 3:
            raise ValueError("A retry authorization reason is required")
        return value.strip()


class InterviewReviewInput(Input):
    decision: Literal["PASS", "FAIL", "RETRY", "REQUEST_INTERVIEW"]
    reason: str = Field(min_length=3, max_length=2000)
    feedback: str = Field(default="", max_length=10000)
    score: float | None = Field(default=None, ge=0, le=100)
    scorecard: dict[str, float | str | bool] = Field(default_factory=dict)
    conflict_declared: bool = False


class WorkflowDefinitionInput(Input):
    name: str = Field(min_length=2, max_length=120)
    trigger: str = Field(min_length=2, max_length=60)
    definition: dict = Field(default_factory=dict)
    policy: dict = Field(default_factory=dict)


class WorkflowDecisionInput(Input):
    status: Literal["ACTIVATE", "PAUSE", "RETIRE"]


class RelationshipCreateInput(Input):
    subject_type: Literal[
        "CANDIDATE",
        "AGENCY",
        "RECRUITER",
        "COMPANY",
        "ORGANIZATION",
        "HR_USER",
        "HIRING_MANAGER",
        "INTERVIEWER",
        "JOB",
        "APPLICATION",
        "EMPLOYEE",
        "STAFFING_PROVIDER",
        "CLIENT_COMPANY",
        "RECRUITMENT_PARTNER",
        "EXTERNAL_HR_CONSULTANT",
        "PARENT_COMPANY",
        "SUBSIDIARY",
    ]
    subject_id: str = Field(min_length=1, max_length=36)
    relationship_type: Literal[
        "CREATED",
        "REGISTERED",
        "REPRESENTED_BY",
        "REFERRED_BY",
        "SUBMITTED_TO",
        "MANAGED_BY",
        "RECEIVED_BY",
        "ASSIGNED_TO",
        "INTERVIEWED_BY",
        "EVALUATED_BY",
        "OFFERED_BY",
        "EMPLOYED_BY",
        "PAYROLL_PROCESSED_BY",
        "DEPLOYED_TO",
        "CLIENT_OF",
        "PARENT_OF",
        "SUBSIDIARY_OF",
        "CONTRACTED_WITH",
        "PLACED_BY",
        "OWNS_RELATIONSHIP",
        "SCOPED_TO",
    ]
    target_type: Literal[
        "CANDIDATE",
        "AGENCY",
        "RECRUITER",
        "COMPANY",
        "ORGANIZATION",
        "HR_USER",
        "HIRING_MANAGER",
        "INTERVIEWER",
        "JOB",
        "APPLICATION",
        "EMPLOYEE",
        "STAFFING_PROVIDER",
        "CLIENT_COMPANY",
        "RECRUITMENT_PARTNER",
        "EXTERNAL_HR_CONSULTANT",
        "PARENT_COMPANY",
        "SUBSIDIARY",
    ]
    target_id: str = Field(min_length=1, max_length=36)
    scope_type: str | None = Field(default=None, max_length=40)
    scope_id: str | None = Field(default=None, max_length=36)
    consent_id: str | None = None
    source_type: str = Field(default="USER_ACTION", max_length=40)
    source_id: str | None = Field(default=None, max_length=36)
    valid_until: datetime | None = None
    reason: str = Field(default="", max_length=1000)
    metadata_json: dict = Field(default_factory=dict)

    @field_validator("valid_until")
    @classmethod
    def valid_until_timezone(cls, value):
        if value is not None and value.tzinfo is None:
            raise ValueError("Relationship validity must include a timezone")
        return value


class RelationshipRevokeInput(Input):
    reason: str = Field(default="", max_length=1000)


class AgencyJobInput(Input):
    title: str = Field(min_length=2, max_length=200)
    company: str = Field(min_length=2, max_length=160)
    location: str = Field(default="", max_length=200)
    description: str = Field(min_length=20, max_length=100000)
    url: HttpUrl
    skills: list[str] = Field(default_factory=list, max_length=100)
    work_mode: Literal["Unknown", "Remote", "Hybrid", "Onsite"] = "Unknown"
    employment_type: str = Field(default="Full Time", max_length=80)
    salary_min: float | None = Field(default=None, ge=0)
    salary_max: float | None = Field(default=None, ge=0)
    currency: str = Field(default="INR", min_length=3, max_length=3, pattern=r"^[A-Z]{3}$")
    experience_min: float | None = Field(default=None, ge=0, le=70)
    experience_max: float | None = Field(default=None, ge=0, le=70)
    application_deadline: datetime | None = None
    responsibilities: str = Field(default="", max_length=20000)
    required_qualifications: str = Field(default="", max_length=20000)
    mandatory_skills: list[str] = Field(default_factory=list, max_length=100)
    preferred_skills: list[str] = Field(default_factory=list, max_length=100)
    mandatory_skill_proficiency: dict[str, Literal["beginner", "intermediate", "advanced", "expert"]] = Field(
        default_factory=dict, max_length=100
    )
    preferred_skill_proficiency: dict[str, Literal["beginner", "intermediate", "advanced", "expert"]] = Field(
        default_factory=dict, max_length=100
    )
    education: str = Field(default="", max_length=5000)
    certifications: list[str] = Field(default_factory=list, max_length=100)
    vacancies: int | None = Field(default=None, ge=1, le=100000)
    recruiter_contact: EmailStr | None = None
    round1_mode: Literal["AI", "VIRTUAL"] = "VIRTUAL"
    submit_for_review: bool = False
    client_organization_id: str | None = None
    hiring_mode: Literal["DIRECT_ONLY", "AGENCY_ONLY", "DIRECT_AND_AGENCY", "INTERNAL_REFERRAL", "CONFIDENTIAL"] = (
        "DIRECT_AND_AGENCY"
    )

    @model_validator(mode="after")
    def ranges(self):
        if self.salary_min is not None and self.salary_max is not None and self.salary_max < self.salary_min:
            raise ValueError("Maximum salary must be at least minimum salary")
        if (
            self.experience_min is not None
            and self.experience_max is not None
            and self.experience_max < self.experience_min
        ):
            raise ValueError("Maximum experience must be at least minimum experience")
        if self.url.username or self.url.password:
            raise ValueError("URLs cannot contain credentials")
        if self.application_deadline is not None and self.application_deadline.tzinfo is None:
            raise ValueError("Application deadline must include a timezone")
        return self


class JobSkillRequirementsInput(Input):
    mandatory_skills: list[str] = Field(default_factory=list, max_length=100)
    preferred_skills: list[str] = Field(default_factory=list, max_length=100)
    mandatory_skill_proficiency: dict[str, Literal["beginner", "intermediate", "advanced", "expert"]] = Field(
        default_factory=dict, max_length=100
    )
    preferred_skill_proficiency: dict[str, Literal["beginner", "intermediate", "advanced", "expert"]] = Field(
        default_factory=dict, max_length=100
    )


class ClientContractInput(Input):
    client_organization_id: str
    title: str = Field(min_length=2, max_length=200)
    contract_type: Literal["retainer", "contingency", "exclusive", "non_exclusive"] = "contingency"
    start_date: datetime
    end_date: datetime | None = None
    value: float | None = Field(default=None, ge=0)
    currency: str = Field(default="INR", min_length=3, max_length=3, pattern=r"^[A-Z]{3}$")
    terms: str = Field(default="", max_length=20000)
    contract_number: str = Field(default="", max_length=80)
    fee_type: Literal["PERCENTAGE", "FIXED", "RETAINER", "NONE"] = "PERCENTAGE"
    fee_percentage: float | None = Field(default=None, ge=0, le=100)
    fixed_placement_fee: float | None = Field(default=None, ge=0)
    replacement_period_days: int = Field(default=90, ge=0, le=3650)
    payment_terms: str = Field(default="30 days", max_length=120)
    candidate_ownership_days: int = Field(default=180, ge=0, le=3650)
    submission_limit: int | None = Field(default=None, ge=1, le=100000)
    covered_industries: list[str] = Field(default_factory=list, max_length=100)
    covered_locations: list[str] = Field(default_factory=list, max_length=100)
    covered_job_types: list[str] = Field(default_factory=list, max_length=100)
    confidentiality_terms: str = Field(default="", max_length=20000)
    data_processing_terms: str = Field(default="", max_length=20000)
    contact_persons: list[dict] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def validate_dates(self):
        if self.start_date.tzinfo is None or (self.end_date and self.end_date.tzinfo is None):
            raise ValueError("Contract dates must include a timezone")
        if self.end_date and self.end_date <= self.start_date:
            raise ValueError("Contract end must be after its start")
        return self


class CompanyClientContractInput(ClientContractInput):
    agency_id: str
    client_organization_id: str | None = None


class ContractRevisionInput(Input):
    change_note: str = Field(default="", max_length=4000)
    title: str | None = Field(default=None, min_length=2, max_length=200)
    contract_type: Literal["retainer", "contingency", "exclusive", "non_exclusive"] | None = None
    end_date: datetime | None = None
    value: float | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, min_length=3, max_length=3, pattern=r"^[A-Z]{3}$")
    terms: str | None = Field(default=None, max_length=20000)
    fee_type: Literal["PERCENTAGE", "FIXED", "RETAINER", "NONE"] | None = None
    fee_percentage: float | None = Field(default=None, ge=0, le=100)
    fixed_placement_fee: float | None = Field(default=None, ge=0)
    replacement_period_days: int | None = Field(default=None, ge=0, le=3650)
    payment_terms: str | None = Field(default=None, max_length=120)
    candidate_ownership_days: int | None = Field(default=None, ge=0, le=3650)
    submission_limit: int | None = Field(default=None, ge=1, le=100000)
    covered_industries: list[str] | None = Field(default=None, max_length=100)
    covered_locations: list[str] | None = Field(default=None, max_length=100)
    covered_job_types: list[str] | None = Field(default=None, max_length=100)
    confidentiality_terms: str | None = Field(default=None, max_length=20000)
    data_processing_terms: str | None = Field(default=None, max_length=20000)
    contact_persons: list[dict] | None = Field(default=None, max_length=20)

    @field_validator("end_date")
    @classmethod
    def end_date_timezone(cls, value):
        if value is not None and value.tzinfo is None:
            raise ValueError("Contract end date must include a timezone")
        return value


class AgencyAssignmentInput(Input):
    recruiter_user_id: str
    client_organization_id: str | None = None
    job_id: str | None = None
    candidate_user_id: str | None = None
    scope_type: Literal["CLIENT", "JOB", "CANDIDATE", "ASSIGNED"] = "JOB"
    scope_ids: list[str] = Field(default_factory=list, max_length=1000)
    note: str = Field(default="", max_length=4000)


class AgencyAssignmentDecisionInput(Input):
    decision: Literal["APPROVE", "REJECT", "REVOKE"]
    note: str = Field(default="", max_length=4000)


class AgencyInvoiceInput(Input):
    tax_rate: float = Field(default=0, ge=0, le=100)
    due_date: datetime | None = None
    notes: str = Field(default="", max_length=4000)

    @field_validator("due_date")
    @classmethod
    def due_date_timezone(cls, value):
        if value is not None and value.tzinfo is None:
            raise ValueError("Due date must include a timezone")
        return value


class AgencyInvoiceDecisionInput(Input):
    action: Literal["SEND", "MARK_PAID", "VOID", "CREDIT", "REFUND"]
    amount: float | None = Field(default=None, ge=0)
    provider: str = Field(default="local", min_length=1, max_length=40)
    provider_invoice_id: str | None = Field(default=None, max_length=160)
    note: str = Field(default="", max_length=4000)


class AgencyScorecardInput(Input):
    score: float = Field(ge=0, le=100)
    dimensions: dict[str, float | str | bool] = Field(default_factory=dict)
    feedback: str = Field(default="", max_length=10000)


class AgencyMetricQuery(Input):
    days: int = Field(default=30, ge=1, le=365)


class ClientSLAInput(Input):
    metric: Literal["time_to_submit", "time_to_feedback", "placement_rate", "response_time", "quality_score"]
    target_value: float = Field(ge=0)
    unit: Literal["hours", "days", "percentage", "count", "score"]
    measurement_period: Literal["weekly", "monthly", "quarterly"] = "monthly"
    penalty: str = Field(default="", max_length=4000)


class CompanyAgencyShareInput(Input):
    contract_id: str
    agency_id: str
    max_submissions: int | None = Field(default=100, ge=1, le=10000)
    submission_deadline: datetime | None = None
    permissions: dict[str, bool] = Field(default_factory=dict)

    @field_validator("submission_deadline")
    @classmethod
    def deadline_requires_timezone(cls, value):
        if value is not None and value.tzinfo is None:
            raise ValueError("Submission deadline must include a timezone")
        return value


class AgencyCandidateSubmissionInput(Input):
    candidate_user_id: str
    role_id: str
    note: str = Field(default="", max_length=2000)
    candidate_summary: str = Field(default="", max_length=10000)
    salary_expectation: float | None = Field(default=None, ge=0)
    notice_period: str = Field(default="", max_length=80)
    availability: str = Field(default="", max_length=120)
    company_visibility: dict[str, bool] = Field(default_factory=dict)


class AgencyConsentInput(Input):
    agency_id: str
    role_id: str
    scope: dict = Field(default_factory=dict)
    consent_types: list[
        Literal[
            "CONTACT_CANDIDATE",
            "STORE_PROFILE",
            "REPRESENT_CANDIDATE",
            "SHARE_PROFILE",
            "SHARE_RESUME",
            "SHARE_CONTACT_DETAILS",
            "SCHEDULE_INTERVIEWS",
            "SEND_DOCUMENTS",
            "RETAIN_AFTER_REJECTION",
            "RETAIN_AFTER_PLACEMENT",
        ]
    ] = Field(default_factory=list, max_length=20)


class AgencyVerificationInput(Input):
    legal_name: str = Field(min_length=2, max_length=200)
    brand_name: str = Field(min_length=2, max_length=160)
    registration_number: str = Field(min_length=2, max_length=100)
    tax_details: dict = Field(default_factory=dict)
    registered_address: str = Field(min_length=5, max_length=500)
    office_address: str = Field(default="", max_length=500)
    website: HttpUrl | None = None
    contact_email: EmailStr
    contact_phone: str = Field(min_length=5, max_length=40)
    primary_owner: str = Field(min_length=2, max_length=160)
    license_information: dict = Field(default_factory=dict)
    specializations: list[str] = Field(default_factory=list, max_length=100)
    countries_served: list[str] = Field(default_factory=list, max_length=100)
    cities_served: list[str] = Field(default_factory=list, max_length=100)
    industries_served: list[str] = Field(default_factory=list, max_length=100)
    recruiter_count: int = Field(default=1, ge=1, le=100000)
    client_count: int = Field(default=0, ge=0, le=100000)
    compliance_documents: list[dict] = Field(default_factory=list, max_length=50)
    payment_information: dict = Field(default_factory=dict)


class AgencyMemberUpdateInput(Input):
    role: Literal["OWNER", "MANAGER", "RECRUITER", "SOURCER", "FINANCE"]
    active: bool = True
    scope_type: Literal["AGENCY", "CLIENT", "JOB", "ASSIGNED"] = "AGENCY"
    scope_ids: list[str] = Field(default_factory=list, max_length=1000)


class AgencyCandidateInput(Input):
    candidate_user_id: str
    recruiter_user_id: str | None = None
    source_type: str = Field(default="REFERRAL", max_length=40)
    source_detail: str = Field(default="", max_length=500)
    notes: str = Field(default="", max_length=10000)


class AgencyCandidateUpdateInput(Input):
    recruiter_user_id: str | None = None
    stage: (
        Literal[
            "PROSPECT",
            "CONTACTED",
            "INTERESTED",
            "CONSENT_PENDING",
            "CONSENT_GRANTED",
            "PROFILE_INCOMPLETE",
            "SCREENING",
            "SUBMISSION_READY",
            "SUBMITTED",
            "WITHDRAWN",
            "NOT_INTERESTED",
            "DUPLICATE",
        ]
        | None
    ) = None
    interest_status: Literal["UNKNOWN", "INTERESTED", "NOT_INTERESTED"] | None = None
    contact_method: str | None = Field(default=None, max_length=40)
    skills: list[str] | None = Field(default=None, max_length=100)
    availability: str | None = Field(default=None, max_length=120)
    salary_expectation: float | None = Field(default=None, ge=0)
    notice_period: str | None = Field(default=None, max_length=80)
    location: str | None = Field(default=None, max_length=160)
    work_authorization: str | None = Field(default=None, max_length=120)
    notes: str | None = Field(default=None, max_length=10000)


class AgencyConsentRequestInput(Input):
    job_id: str
    role_id: str
    requested_message: str = Field(default="", max_length=5000)
    consent_types: list[str] = Field(default_factory=list, max_length=20)
    scope: dict = Field(default_factory=dict)


class AgencyConsentDecisionInput(Input):
    decision: Literal["APPROVE", "REJECT"]
    note: str = Field(default="", max_length=2000)


class CompanyPlacementInput(Input):
    action: Literal["JOINING_CONFIRMED", "PLACEMENT_CONFIRMED", "HANDOVER_COMPLETE", "DISPUTE"]
    joining_date: datetime | None = None
    note: str = Field(default="", max_length=4000)

    @field_validator("joining_date")
    @classmethod
    def joining_date_timezone(cls, value):
        if value is not None and value.tzinfo is None:
            raise ValueError("Joining date must include a timezone")
        return value


class AgencyPlacementUpdateInput(Input):
    action: Literal[
        "MARK_HANDOVER_READY", "CONFIRM_HANDOVER", "CLOSE_REPLACEMENT", "MARK_INVOICE_READY", "CREDIT", "DISPUTE"
    ]
    note: str = Field(default="", max_length=4000)


class AgencyJobDecision(Input):
    decision: Literal["PUBLISHED", "REJECTED", "PAUSED", "CLOSED"]
    note: str = Field(min_length=3, max_length=2000)


class JobApprovalInput(Input):
    action: Literal["SUBMIT_FOR_REVIEW", "APPROVE", "REJECT", "PUBLISH", "PAUSE", "RESUME", "CLOSE", "REOPEN"]
    note: str = Field(min_length=3, max_length=2000)


class JobExpiryConfig(Input):
    auto_expire_enabled: bool = True
    expires_at: datetime | None = None


class AgencyDecision(Input):
    decision: Literal[
        "APPROVED",
        "VERIFIED",
        "ACTIVE",
        "SUSPENDED",
        "REJECTED",
        "REACTIVATION_PENDING",
        "DOCUMENTS_PENDING",
        "UNDER_REVIEW",
        "CLOSED",
    ]
    note: str = Field(min_length=3, max_length=2000)


class UserRoleDecision(Input):
    account_type: Literal["candidate", "agency"]
    active: bool = True
    note: str = Field(min_length=3, max_length=2000)


class AgencyProfileInput(Input):
    name: str = Field(min_length=2, max_length=160)
    description: str = Field(default="", max_length=10000)
    contact_email: EmailStr
    contact_phone: str = Field(default="", max_length=40)
    website: HttpUrl | None = None
    verification_info: dict = Field(default_factory=dict)


class AgencyMemberInput(Input):
    email: EmailStr
    role: Literal["RECRUITER", "MANAGER", "SOURCER", "FINANCE"] = "RECRUITER"


class AgencyInvitationInput(Input):
    email: EmailStr
    role: Literal["RECRUITER", "MANAGER", "SOURCER", "FINANCE"] = "RECRUITER"


class AgencyJobStatusInput(Input):
    action: Literal["SUBMIT", "PAUSE", "CLOSE", "REOPEN", "ARCHIVE"]
    note: str = Field(default="", max_length=2000)


class ApplicationUpdate(Input):
    status: Literal[
        "SHORTLISTED",
        "SUBMITTED",
        "INFO_REQUESTED",
        "INTERVIEW_APPROVED",
        "HIRED",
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
    ]
    note: str = Field(min_length=3, max_length=2000)
    evidence: str | None = Field(default=None, max_length=2000)


class AnswerInput(Input):
    question: str = Field(min_length=2, max_length=300)
    answer: str = Field(min_length=1, max_length=10000)
    category: str = Field(default="General", max_length=60)
    role_id: str | None = None


class ContactInput(Input):
    name: str = Field(min_length=2, max_length=160)
    company: str = Field(min_length=1, max_length=160)
    email: EmailStr
    designation: str = Field(default="", max_length=160)
    source: str = Field(min_length=3, max_length=1000)
    consent: bool = False
    contacted: bool = False
    follow_up_at: datetime | None = None


class TemplateInput(Input):
    name: str = Field(min_length=2, max_length=120)
    subject: str = Field(min_length=1, max_length=250, pattern=r"^[^\r\n]+$")
    body: str = Field(min_length=1, max_length=20000)


class EmailInput(Input):
    contact_id: str
    provider: Literal["smtp", "gmail", "outlook"] = "smtp"
    job_id: str | None = None
    template_id: str | None = None
    subject: str = Field(default="", max_length=250, pattern=r"^[^\r\n]*$")
    body: str = Field(default="", max_length=20000)


class SendEmail(Input):
    authorized: Literal[True]
    scheduled_at: datetime | None = None


class ScheduleInput(Input):
    role_id: str
    enabled: bool = True
    hour: int = Field(default=8, ge=0, le=23)
    minute: int = Field(default=0, ge=0, le=59)
    timezone: str = "Asia/Kolkata"

    @field_validator("timezone")
    @classmethod
    def valid_zone(cls, value):
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("Unknown timezone") from exc
        return value


class ConnectionInput(Input):
    provider: Literal["smtp"]
    username: str = Field(min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=1000)


class ResumeParsedUpdate(Input):
    skills: list[str] | None = Field(default=None, max_length=200)
    years_experience: float | None = Field(default=None, ge=0, le=70)
    name: str | None = Field(default=None, max_length=160)
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=40)
    summary: str | None = Field(default=None, max_length=10000)
    education: list[str] | None = Field(default=None, max_length=100)
    experience: list[str] | None = Field(default=None, max_length=200)
    employment_history: list[str] | None = Field(default=None, max_length=200)
    projects: list[str] | None = Field(default=None, max_length=100)
    achievements: list[str] | None = Field(default=None, max_length=200)
    tools: list[str] | None = Field(default=None, max_length=200)
    certifications: list[str] | None = Field(default=None, max_length=100)
    review_required: bool | None = None

    @field_validator(
        "skills", "education", "experience", "employment_history", "projects", "achievements", "tools", "certifications"
    )
    @classmethod
    def string_items(cls, value):
        if value is not None and any(not isinstance(item, str) or len(item) > 2000 for item in value):
            raise ValueError("List fields must contain short text values")
        return value


class ResumeUpdate(Input):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    is_default: bool | None = None
    archived: bool | None = None
    parsed: ResumeParsedUpdate | None = None


class AdminUserCreate(Input):
    email: EmailStr
    name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=10, max_length=128)
    role: str = Field(
        pattern=r"^(super_admin|admin|platform_operations_admin|security_admin|billing_admin|support_admin|assessment_admin|company_admin|hr_admin|manager|employee|company_user|agency_admin|agency_recruiter|agency_user)$"
    )
    organization_id: str | None = None
    agency_id: str | None = None
    active: bool = True


class AdminUserUpdate(Input):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    email: EmailStr | None = None
    active: bool | None = None
    organization_id: str | None = None
    role: str | None = Field(
        default=None,
        pattern=r"^(super_admin|admin|platform_operations_admin|security_admin|billing_admin|support_admin|assessment_admin|company_admin|hr_admin|manager|employee|company_user|agency_admin|agency_recruiter|agency_user)$",
    )


class AdminPasswordReset(Input):
    new_password: str = Field(min_length=10, max_length=128)


class AdminUserRoleAssign(Input):
    role: str = Field(
        pattern=r"^(super_admin|admin|platform_operations_admin|security_admin|billing_admin|support_admin|assessment_admin|company_admin|hr_admin|manager|employee|company_user|agency_admin|agency_recruiter|agency_user)$"
    )
    scope_type: str | None = Field(default=None, pattern=r"^(organization|agency)$")
    scope_id: str | None = None
    is_primary: bool = False


class OrganizationMemberRoleInput(Input):
    role: Literal["company_user", "agency_user"]
    is_primary: bool = True


class OrganizationCreate(Input):
    name: str = Field(min_length=2, max_length=160)
    industry: str = Field(default="", max_length=100)
    location: str = Field(default="", max_length=160)
    contact_email: EmailStr
    contact_phone: str = Field(default="", max_length=40)
    website: HttpUrl | None = None
    metadata: dict = Field(default_factory=dict)


class OrganizationUpdate(Input):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    industry: str | None = Field(default=None, max_length=100)
    location: str | None = Field(default=None, max_length=160)
    contact_email: EmailStr | None = None
    contact_phone: str | None = Field(default=None, max_length=40)
    website: HttpUrl | None = None
    status: str | None = Field(default=None, pattern=r"^(PENDING|ACTIVE|APPROVED|VERIFIED|REJECTED|INACTIVE|DELETED)$")
    metadata: dict | None = None


class LaunchEvidenceInput(Input):
    check: Literal["staging_deployment", "legal_signoff", "external_penetration_test", "backup_restore_rehearsal"]
    complete: bool
    evidence: str = Field(default="", min_length=0, max_length=2000)


class RetentionPolicyInput(Input):
    data_category: str = Field(min_length=2, max_length=50, pattern=r"^[a-z][a-z0-9_.-]*$")
    retention_days: int = Field(ge=30, le=3650)
    auto_delete: bool = True
    legal_hold_exempt: bool = False
    description: str = Field(default="", max_length=1000)


class AgencyCreate(Input):
    owner_user_id: str
    name: str = Field(min_length=2, max_length=160)
    description: str = Field(default="", max_length=10000)
    contact_email: EmailStr
    contact_phone: str = Field(default="", max_length=40)
    website: HttpUrl | None = None


class AgencyVerify(Input):
    status: str = Field(pattern=r"^(VERIFIED|APPROVED|SUSPENDED|REJECTED|REACTIVATION_PENDING)$")
    verification_info: dict = Field(default_factory=dict)


class AdminScopeAssign(Input):
    admin_user_id: str
    scope_type: str = Field(pattern=r"^(organization|agency)$")
    scope_id: str


class CareerAdviceInput(Input):
    target_roles: list[str] = Field(min_length=1, max_length=5)
    resume_id: str | None = None


class MarketingLeadCreate(Input):
    email: EmailStr
    name: str = Field(default="", max_length=160)
    phone: str = Field(default="", max_length=40)
    company_name: str = Field(default="", max_length=160)
    job_title: str = Field(default="", max_length=160)
    lead_type: Literal["CANDIDATE", "COMPANY", "AGENCY", "HR", "PAYROLL", "COMPLIANCE", "GENERAL"] = "GENERAL"
    interested_in: str = Field(default="", max_length=80)
    source: str = Field(default="/", max_length=200)
    campaign: str = Field(default="", max_length=120)
    landing_path: str = Field(default="/", max_length=500)
    message: str = Field(default="", max_length=5000)
    consent: bool = False
    consent_version: str = Field(default="website-v1", min_length=1, max_length=40)
    website: str = Field(default="", max_length=200)


class MarketingLeadUpdate(Input):
    status: Literal["NEW", "CONTACTED", "QUALIFIED", "PROPOSAL", "WON", "LOST", "NURTURE"] | None = None
    assigned_to_user_id: str | None = None
    next_follow_up_at: datetime | None = None
    note: str = Field(default="", max_length=3000)
    converted_entity_type: str | None = Field(default=None, max_length=30)
    converted_entity_id: str | None = Field(default=None, max_length=36)

    @field_validator("next_follow_up_at")
    @classmethod
    def follow_up_timezone(cls, value):
        if value is not None and value.tzinfo is None:
            raise ValueError("Follow-up time must include a timezone")
        return value


class MarketingLeadActivityCreate(Input):
    activity_type: Literal["CALL", "EMAIL", "MEETING", "NOTE", "FOLLOW_UP", "STATUS_CHANGE"]
    note: str = Field(min_length=1, max_length=3000)
    occurred_at: datetime | None = None

    @field_validator("occurred_at")
    @classmethod
    def activity_timezone(cls, value):
        if value is not None and value.tzinfo is None:
            raise ValueError("Activity time must include a timezone")
        return value


class InternalMessageCreate(Input):
    recipient_id: str
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=10000)
    thread_id: str | None = None
    related_job_id: str | None = None
    related_application_id: str | None = None
    context_type: Literal["WORKSPACE", "JOB", "APPLICATION", "PLACEMENT", "CONTRACT", "CANDIDATE"] = "WORKSPACE"
    context_id: str | None = None
    attachments: list[dict] = Field(default_factory=list, max_length=10)
    retention_until: datetime | None = None

    @field_validator("retention_until")
    @classmethod
    def retention_timezone(cls, value):
        if value is not None and value.tzinfo is None:
            raise ValueError("Retention date must include a timezone")
        return value


class MessagingControlInput(Input):
    muted: bool = False
    blocked: bool = False
    reported: bool = False
    report_reason: str = Field(default="", max_length=1000)

    @model_validator(mode="after")
    def require_report_reason(self):
        if self.reported and not self.report_reason.strip():
            raise ValueError("A report reason is required")
        return self


class SubscriptionPlanCreate(Input):
    name: str = Field(min_length=2, max_length=50, pattern=r"^[a-z_]+$")
    display_name: str = Field(min_length=2, max_length=100)
    description: str = Field(default="", max_length=1000)
    target_entity_type: Literal["organization", "agency", "user"]
    price_monthly: float = Field(default=0, ge=0)
    price_yearly: float = Field(default=0, ge=0)
    currency: str = Field(default="INR", min_length=3, max_length=3, pattern=r"^[A-Z]{3}$")
    features: dict = Field(default_factory=dict)
    limits: dict = Field(default_factory=dict)
    is_active: bool = True
    sort_order: int = Field(default=0, ge=0)
    is_default_for_entity: bool = False


class SubscriptionPlanUpdate(Input):
    display_name: str | None = Field(default=None, min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=1000)
    price_monthly: float | None = Field(default=None, ge=0)
    price_yearly: float | None = Field(default=None, ge=0)
    features: dict | None = None
    limits: dict | None = None
    is_active: bool | None = None
    sort_order: int | None = Field(default=None, ge=0)
    is_default_for_entity: bool | None = None


class SubscriptionCreate(Input):
    plan_id: str
    billing_cycle: Literal["monthly", "yearly"] = "monthly"


class SubscriptionCancel(Input):
    immediate: bool = False


class SubscriptionPlanChange(Input):
    new_plan_id: str
    prorate: bool = True


class AdminUsageConsume(Input):
    subscriber_type: Literal["organization", "agency", "user"]
    subscriber_id: str
    metric: str
    amount: int = Field(default=1, ge=1)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=180)
    source_action: str = Field(default="", max_length=120)


class PaymentCreate(Input):
    amount: float = Field(gt=0)
    currency: str = Field(default="INR", min_length=3, max_length=3, pattern=r"^[A-Z]{3}$")
    payment_method: str = Field(min_length=2, max_length=50)
    transaction_id: str | None = None


class BirthdayWishInput(Input):
    message: str = Field(min_length=1, max_length=500)
