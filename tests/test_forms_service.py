import pytest

from backend.forms_service import transition_is_allowed, validate_submission


def test_validate_submission_checks_required_and_numeric_fields():
    fields = [{"name": "amount", "type": "number", "required": True}]

    with pytest.raises(ValueError, match="required"):
        validate_submission(fields, {})
    with pytest.raises(ValueError, match="numeric"):
        validate_submission(fields, {"amount": "not-a-number"})
    validate_submission(fields, {"amount": "12.50"})


def test_transition_is_allowed_supports_name_and_to_definitions():
    assert transition_is_allowed(None, "SUBMITTED") is True
    assert transition_is_allowed([{"name": "APPROVED"}], "APPROVED") is True
    assert transition_is_allowed([{"to": "REJECTED"}], "REJECTED") is True
    assert transition_is_allowed([{"name": "APPROVED"}], "REJECTED") is False
