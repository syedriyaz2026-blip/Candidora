from backend.benefits_service import benefits_from_profile, merge_benefits


def test_benefits_from_profile_handles_missing_profile():
    assert benefits_from_profile(None) == {}
    assert benefits_from_profile({"department": "Engineering"}) == {}


def test_merge_benefits_preserves_other_profile_fields_without_mutation():
    profile = {"department": "Engineering", "benefits": {"old": True}}
    benefits = {"insurance_provider": "Acme", "family_members": []}

    result = merge_benefits(profile, benefits)

    assert result == {"department": "Engineering", "benefits": benefits}
    assert profile["benefits"] == {"old": True}
