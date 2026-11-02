"""Pure validation rules for tenant-scoped dynamic forms."""


def validate_submission(fields: list[dict] | None, values: dict) -> None:
    """Validate submitted values against a form's field definitions."""
    for field in fields or []:
        name = field.get("name")
        if not name:
            continue
        if field.get("required") and (name not in values or values[name] in (None, "")):
            raise ValueError(f"Field '{name}' is required")
        if name in values and field.get("type") == "number":
            try:
                float(values[name])
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Field '{name}' must be numeric") from exc


def transition_is_allowed(transitions: list[dict] | None, transition: str) -> bool:
    """Return whether a requested transition is defined by the form."""
    allowed = {item.get("name") or item.get("to") for item in transitions or []}
    return not allowed or transition in allowed
