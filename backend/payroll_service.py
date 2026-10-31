"""Pure payroll calculations used by the HR API."""


def calculate_salary_components(components: dict | None) -> dict:
    """Normalize salary components into earnings, deductions, gross, and net."""
    raw_components = {key: float(value) for key, value in (components or {}).items()}
    deductions = {
        key.removeprefix("deduction_"): value
        for key, value in raw_components.items()
        if key.startswith("deduction_")
    }
    earnings = {key: value for key, value in raw_components.items() if not key.startswith("deduction_")}
    gross = sum(earnings.values())
    net = gross - sum(deductions.values())
    return {"earnings": earnings, "deductions": deductions, "gross": gross, "net": net}
