"""Pure transformations for employee benefits stored in the HR profile."""


def benefits_from_profile(profile: dict | None) -> dict:
    """Return the benefits payload from an employee profile safely."""
    return (profile or {}).get("benefits", {})


def merge_benefits(profile: dict | None, benefits: dict) -> dict:
    """Return a new profile with benefits replaced, without mutating the input."""
    return {**(profile or {}), "benefits": benefits}
