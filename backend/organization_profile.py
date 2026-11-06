"""Keep generic company profile APIs separate from permissioned workflow state."""

from fastapi import HTTPException

# These sections have dedicated APIs with their own permissions and transitions.
# They must neither be returned to generic organization readers nor overwritten
# when the company-details form saves its (necessarily partial) profile metadata.
WORKFLOW_METADATA_KEYS = frozenset(
    {
        "admin_menu",
        "company_tabs",
        "deputed_company",
        "employee_columns",
        "head_office",
        "hr_policy",
        "launch_controls",
        "leave_admin",
        "payroll_components",
        "purchase_orders",
        "report_formats",
        "separation_checklists",
        "statutory_financial_years",
        "statutory_location_exclusions",
        "statutory_one_time",
        "vendor_audit",
    }
)


def profile_metadata(metadata: dict | None) -> dict:
    return {key: value for key, value in (metadata or {}).items() if key not in WORKFLOW_METADATA_KEYS}


def replace_profile_metadata(existing: dict | None, incoming: dict) -> dict:
    if WORKFLOW_METADATA_KEYS.intersection(incoming):
        raise HTTPException(422, "Workflow metadata must be updated through its dedicated API")
    protected = {key: value for key, value in (existing or {}).items() if key in WORKFLOW_METADATA_KEYS}
    return {**protected, **incoming}
