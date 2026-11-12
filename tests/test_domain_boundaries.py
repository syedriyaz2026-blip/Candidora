import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_api_modules_do_not_import_each_other():
    """Transport routers must share services, not depend on sibling routers."""
    api_dir = ROOT / "backend" / "api"
    forbidden = re.compile(r"(?:from|import)\s+backend\.api\.(?!api_gateway\b)")
    violations = []
    for path in api_dir.glob("*.py"):
        for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if forbidden.search(line):
                violations.append(f"{path}:{line_number}: {line.strip()}")
    assert not violations, "API-to-API imports violate domain boundaries:\n" + "\n".join(violations)


def test_domain_services_do_not_import_api_transport():
    """Reusable domain services must remain independent of HTTP routers."""
    service_files = [
        ROOT / "backend" / "recruiting_views.py",
        ROOT / "backend" / "recruiting_dashboard.py",
        ROOT / "backend" / "hr_access.py",
        ROOT / "backend" / "hr_approvals.py",
        ROOT / "backend" / "hr_lifecycle.py",
        ROOT / "backend" / "payroll_service.py",
        ROOT / "backend" / "leave_service.py",
        ROOT / "backend" / "subscriber_resolver.py",
    ]
    violations = []
    for path in service_files:
        text = path.read_text(encoding="utf-8")
        if re.search(r"(?:from|import)\s+backend\.api(?:\.|\b)", text):
            violations.append(str(path))
    assert not violations, "Domain services must not import API transport: " + ", ".join(violations)
