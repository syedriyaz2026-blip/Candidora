"""Pure payroll calculations used by the HR API."""

import ast
import operator

_FORMULA_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
}


def evaluate_payroll_formula(formula: str, values: dict | None = None) -> float:
    """Evaluate a small arithmetic payroll formula without executing Python."""
    if not formula or len(formula) > 500:
        raise ValueError("Formula is empty or too long")
    tree = ast.parse(formula, mode="eval")
    names = {str(key): float(value) for key, value in (values or {}).items()}

    def visit(node):
        if isinstance(node, ast.Expression):
            return visit(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.Name) and node.id in names:
            return names[node.id]
        if isinstance(node, ast.UnaryOp) and type(node.op) in _FORMULA_OPERATORS:
            return _FORMULA_OPERATORS[type(node.op)](visit(node.operand))
        if isinstance(node, ast.BinOp) and type(node.op) in _FORMULA_OPERATORS:
            left, right = visit(node.left), visit(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 10:
                raise ValueError("Exponent is too large")
            return _FORMULA_OPERATORS[type(node.op)](left, right)
        raise ValueError("Formula contains an unsupported expression")

    try:
        result = visit(tree)
    except (OverflowError, ZeroDivisionError) as exc:
        raise ValueError("Formula arithmetic is invalid") from exc
    if result != result or abs(result) > 10**12:
        raise ValueError("Formula result is invalid")
    return round(float(result), 2)


def calculate_salary_components(components: dict | None) -> dict:
    """Normalize salary components into earnings, deductions, gross, and net."""
    raw_components = {key: float(value) for key, value in (components or {}).items()}
    deductions = {
        key.removeprefix("deduction_"): value for key, value in raw_components.items() if key.startswith("deduction_")
    }
    earnings = {key: value for key, value in raw_components.items() if not key.startswith("deduction_")}
    gross = sum(earnings.values())
    net = gross - sum(deductions.values())
    return {"earnings": earnings, "deductions": deductions, "gross": gross, "net": net}
