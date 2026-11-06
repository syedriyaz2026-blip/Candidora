"""Pure statutory payroll calculations.

No database, authentication, or HTTP concerns belong in this module.
"""


def calculate_hra_values(
    basic_salary_monthly: float,
    hra_received_monthly: float,
    rent_paid_monthly: float,
    city_type: str,
    months: int,
) -> dict:
    annual_basic = basic_salary_monthly * months
    annual_hra = hra_received_monthly * months
    annual_rent = rent_paid_monthly * months
    rent_excess = max(0.0, annual_rent - (annual_basic * 0.10))
    salary_limit = annual_basic * (0.50 if city_type == "METRO" else 0.40)
    exemption = min(annual_hra, rent_excess, salary_limit)
    taxable_hra = max(0.0, annual_hra - exemption)
    return {
        "city_type": city_type,
        "months": months,
        "annual_basic": round(annual_basic, 2),
        "annual_hra": round(annual_hra, 2),
        "annual_rent": round(annual_rent, 2),
        "limits": {
            "rent_excess": round(rent_excess, 2),
            "salary_percentage": round(salary_limit, 2),
            "hra_received": round(annual_hra, 2),
        },
        "exempt_hra": round(exemption, 2),
        "taxable_hra": round(taxable_hra, 2),
    }


def calculate_income_tax(annual_income: float, deductions: float = 0, slabs: list[dict] | None = None) -> dict:
    """Calculate a transparent local slab estimate; rates are caller/config driven."""
    taxable = max(0.0, float(annual_income) - float(deductions))
    configured = slabs or [
        {"upto": 400000, "rate": 0},
        {"upto": 800000, "rate": 0.05},
        {"upto": 1200000, "rate": 0.10},
        {"upto": 1600000, "rate": 0.15},
        {"upto": 2000000, "rate": 0.20},
        {"upto": 2400000, "rate": 0.25},
        {"upto": None, "rate": 0.30},
    ]
    tax = 0.0
    previous = 0.0
    bands = []
    for slab in configured:
        upper = float(slab["upto"]) if slab.get("upto") is not None else taxable
        portion = max(0.0, min(taxable, upper) - previous)
        if portion:
            amount = portion * float(slab["rate"])
            tax += amount
            bands.append(
                {
                    "from": previous,
                    "to": upper,
                    "amount": round(portion, 2),
                    "rate": float(slab["rate"]),
                    "tax": round(amount, 2),
                }
            )
        previous = upper
        if taxable <= upper:
            break
    return {
        "annual_income": round(float(annual_income), 2),
        "deductions": round(float(deductions), 2),
        "taxable_income": round(taxable, 2),
        "estimated_tax": round(tax, 2),
        "bands": bands,
        "local_only": True,
    }


def calculate_pf_values(
    gross_basic_monthly: float,
    wage_ceiling: float,
    use_ceiling: bool,
    employee_rate: float,
    employer_rate: float,
    eps_rate: float,
    months: int,
) -> dict:
    pensionable_wage = min(gross_basic_monthly, wage_ceiling) if use_ceiling else gross_basic_monthly
    employee_monthly = pensionable_wage * employee_rate
    employer_monthly = pensionable_wage * employer_rate
    eps_monthly = pensionable_wage * eps_rate
    epf_employer_monthly = max(0.0, employer_monthly - eps_monthly)
    return {
        "pensionable_wage_monthly": round(pensionable_wage, 2),
        "months": months,
        "monthly": {
            "employee_pf": round(employee_monthly, 2),
            "employer_pf": round(employer_monthly, 2),
            "employer_eps": round(eps_monthly, 2),
            "employer_epf": round(epf_employer_monthly, 2),
        },
        "period": {
            "employee_pf": round(employee_monthly * months, 2),
            "employer_pf": round(employer_monthly * months, 2),
            "employer_eps": round(eps_monthly * months, 2),
            "employer_epf": round(epf_employer_monthly * months, 2),
        },
        "inputs": {
            "gross_basic_monthly": round(gross_basic_monthly, 2),
            "wage_ceiling": round(wage_ceiling, 2),
            "use_ceiling": use_ceiling,
            "employee_rate": employee_rate,
            "employer_rate": employer_rate,
            "eps_rate": eps_rate,
        },
    }


def validate_pf_rows(rows, wage_ceiling: float, use_ceiling: bool, employee_rate: float, employer_rate: float) -> dict:
    """Normalize PF upload rows and return reviewable row-level errors."""
    seen: set[str] = set()
    valid_rows = []
    errors = []
    for index, row in enumerate(rows, start=1):
        row_errors = []
        employee_number = row.employee_number.strip()
        if not employee_number:
            row_errors.append("Employee number is required")
        elif employee_number in seen:
            row_errors.append("Duplicate employee number in upload")
        seen.add(employee_number)
        pensionable_wage = min(row.gross_basic_monthly, wage_ceiling) if use_ceiling else row.gross_basic_monthly
        expected_employee = round(pensionable_wage * employee_rate, 2)
        expected_employer = round(pensionable_wage * employer_rate, 2)
        if row.employee_pf is not None and abs(row.employee_pf - expected_employee) > 0.01:
            row_errors.append(f"Employee PF must be {expected_employee:.2f}")
        if row.employer_pf is not None and abs(row.employer_pf - expected_employer) > 0.01:
            row_errors.append(f"Employer PF must be {expected_employer:.2f}")
        normalized = {
            "employee_number": employee_number,
            "uan": row.uan,
            "gross_basic_monthly": round(row.gross_basic_monthly, 2),
            "working_days": row.working_days,
            "pensionable_wage": round(pensionable_wage, 2),
            "employee_pf": expected_employee,
            "employer_pf": expected_employer,
        }
        if row_errors:
            errors.append({"row": index, "employee_number": employee_number, "errors": row_errors})
        else:
            valid_rows.append(normalized)
    return {"total": len(rows), "valid": len(valid_rows), "invalid": len(errors), "rows": valid_rows, "errors": errors}


def calculate_pf_working_totals(rows: list[dict]) -> dict:
    return {
        "employees": len(rows),
        "employee_pf": round(sum(row["employee_pf"] for row in rows), 2),
        "employer_pf": round(sum(row["employer_pf"] for row in rows), 2),
    }


def calculate_pf_challan(totals: dict, period_year: int, period_month: int) -> dict:
    employee_pf = float(totals.get("employee_pf", 0))
    employer_pf = float(totals.get("employer_pf", 0))
    eps = round(employer_pf * (0.0833 / 0.12), 2) if employer_pf else 0.0
    epf = round(employer_pf - eps, 2)
    return {
        "period_year": period_year,
        "period_month": period_month,
        "employees": int(totals.get("employees", 0)),
        "employee_pf": round(employee_pf, 2),
        "employer_epf": epf,
        "employer_eps": eps,
        "total_payable": round(employee_pf + employer_pf, 2),
        "status": "READY_FOR_PAYMENT",
    }
