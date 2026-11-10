"""Durable assessment-generation job boundary.

Question generation is deliberately provider-neutral. The worker records an
explicit blocked state until an approved provider adapter is configured; it
never inserts unreviewed or fabricated questions into the validated bank.
"""

from __future__ import annotations

from backend import models as m


def process_generation_job(db, generation_job_id: str):
    job = db.get(m.QuestionGenerationJob, generation_job_id)
    if not job:
        raise ValueError("Assessment generation job not found")
    if job.status not in {"QUEUED", "RETRY"}:
        return job

    # Provider adapters must be added behind this boundary. A request may be
    # safely queued today, but it must not be presented as generated until a
    # configured provider returns content that passes validation and approval.
    job.status = "BLOCKED"
    job.error = "No approved assessment generation provider is configured"
    db.add(
        m.QuestionGenerationLog(
            generation_job_id=job.id,
            event="BLOCKED",
            detail={"reason": job.error, "provider": job.provider},
        )
    )
    return job

