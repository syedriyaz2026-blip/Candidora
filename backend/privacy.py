"""Server-owned privacy purpose catalogue used by consent workflows."""

from dataclasses import dataclass


@dataclass(frozen=True)
class PrivacyPurpose:
    key: str
    label: str
    description: str
    version: str
    required_for: str


PURPOSES = (
    PrivacyPurpose(
        key="product_analytics",
        label="Product analytics",
        description="Privacy-safe usage events used to improve the product.",
        version="2026-01",
        required_for="optional",
    ),
    PrivacyPurpose(
        key="candidate_matching",
        label="Candidate matching",
        description="Use profile and resume evidence to explain job matches.",
        version="2026-01",
        required_for="optional",
    ),
    PrivacyPurpose(
        key="interview_media",
        label="Interview media",
        description="Process camera, microphone, or recorded interview media when a session requires it.",
        version="2026-01",
        required_for="session-dependent",
    ),
)

PURPOSE_BY_KEY = {purpose.key: purpose for purpose in PURPOSES}


def purpose_payload(purpose: PrivacyPurpose) -> dict[str, str]:
    return {
        "purpose": purpose.key,
        "label": purpose.label,
        "description": purpose.description,
        "version": purpose.version,
        "required_for": purpose.required_for,
    }
