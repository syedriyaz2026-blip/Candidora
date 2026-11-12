import hashlib
import json
import re
from datetime import datetime, time, timedelta
from difflib import SequenceMatcher
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from backend import models as m
from backend.assessment_engine import attach_universal_role
from backend.config import settings
from backend.lifecycle_relationships import record_direct_application
from backend.matching import ENGINE_VERSION, analyze_job_description, estimate
from backend.recruitment_policy import score_decision
from backend.resume_parser import contains
from backend.schemas import DEFAULT_WEIGHTS, JobInput
from backend.security import audit, owned


def normalize(value):
    return re.sub(r"\s+", " ", value).strip().casefold()


def canonical_url(value):
    url = urlsplit(str(value))
    query = [(k, v) for k, v in parse_qsl(url.query) if not k.startswith("utm_") and k not in {"ref", "source"}]
    return urlunsplit((url.scheme.lower(), url.netloc.lower(), url.path.rstrip("/"), urlencode(sorted(query)), ""))


def notify(db, user_id, title, body, href="/dashboard", category="info"):
    preferences = db.scalar(
        select(m.SystemSetting).where(m.SystemSetting.user_id == user_id, m.SystemSetting.key == "preferences")
    )
    values = preferences.value if preferences else {}
    if category == "match" and values.get("high_match_notifications") is False:
        return None
    dedupe_key = hashlib.sha256(f"{user_id}|{category}|{title}|{body}|{href}".encode()).hexdigest()[:160]
    existing = db.scalar(
        select(m.Notification).where(m.Notification.user_id == user_id, m.Notification.dedupe_key == dedupe_key)
    )
    if existing:
        return existing
    notification = m.Notification(
        user_id=user_id, title=title, body=body, href=href, category=category, dedupe_key=dedupe_key
    )
    # The unique constraint is the authority under concurrent workers.  The
    # read above is only an optimization; a savepoint lets the losing worker
    # recover the already-created notification without poisoning the caller's
    # transaction.
    try:
        with db.begin_nested():
            db.add(notification)
            db.flush()
    except IntegrityError:
        existing = db.scalar(
            select(m.Notification).where(m.Notification.user_id == user_id, m.Notification.dedupe_key == dedupe_key)
        )
        if existing:
            return existing
        raise
    db.add(m.NotificationDelivery(notification_id=notification.id, channel="IN_APP", status="DELIVERED", attempts=1))
    quiet_start = values.get("quiet_hours_start")
    quiet_end = values.get("quiet_hours_end")
    in_quiet_hours = False
    if quiet_start and quiet_end:
        current = datetime.utcnow().time()
        start = time.fromisoformat(quiet_start)
        end = time.fromisoformat(quiet_end)
        in_quiet_hours = start <= current < end if start < end else current >= start or current < end
    if (
        (values.get("email_notifications") or category in {"account", "security"})
        and settings().smtp_host
        and settings().smtp_from
        and not in_quiet_hours
    ):
        db.add(m.NotificationDelivery(notification_id=notification.id, channel="EMAIL", status="PENDING"))
        db.add(m.Task(user_id=user_id, kind="notification_email", target_id=notification.id))
    force_delivery = category in {"account", "security"}
    channel_preferences = {
        "SMS": ("sms_notifications", "notification_sms"),
        "PUSH": ("push_notifications", "notification_push"),
    }
    for channel, (preference_key, task_kind) in channel_preferences.items():
        if not (force_delivery or values.get(preference_key)):
            continue
        endpoints = db.scalars(
            select(m.NotificationEndpoint).where(
                m.NotificationEndpoint.user_id == user_id,
                m.NotificationEndpoint.channel == channel,
                m.NotificationEndpoint.active.is_(True),
            )
        ).all()
        for endpoint in endpoints:
            db.add(m.NotificationDelivery(notification_id=notification.id, channel=channel, status="PENDING"))
            db.add(m.Task(user_id=user_id, kind=task_kind, target_id=notification.id))
            break
    return notification


def quota(db, user_id, key, limit, hourly=False):
    period = m.utcnow().strftime("%Y-%m-%dT%H" if hourly else "%Y-%m-%d")
    statement = select(m.Quota).where(m.Quota.user_id == user_id, m.Quota.key == key, m.Quota.period == period)
    item = db.scalar(statement)
    if not item:
        try:
            with db.begin_nested():
                item = m.Quota(user_id=user_id, key=key, period=period, used=0)
                db.add(item)
                db.flush()
        except IntegrityError:
            item = db.scalar(statement)
    changed = db.execute(
        update(m.Quota).where(m.Quota.id == item.id, m.Quota.used < limit).values(used=m.Quota.used + 1)
    )
    if not changed.rowcount:
        raise HTTPException(429, "Configured usage limit reached; retry in the next period")


def import_job(db, user_id, data: JobInput):
    source = owned(db, m.Source, data.source_id, user_id)
    existing_mapping = db.scalar(
        select(m.JobSource).where(m.JobSource.source_id == source.id, m.JobSource.external_id == data.external_id)
    )
    if existing_mapping:
        return db.get(m.Job, existing_mapping.job_id), False
    url = canonical_url(data.url)
    # URL identifies exact postings; similarity merges cross-source copies without merging different requisitions.
    fingerprint = hashlib.sha256(url.encode()).hexdigest()
    job = db.scalar(select(m.Job).where(m.Job.user_id == user_id, m.Job.fingerprint == fingerprint))
    company_name = normalize(data.company)
    company = db.scalar(
        select(m.Company).where(m.Company.user_id == user_id, m.Company.normalized_name == company_name)
    )
    if not job:
        candidates = db.scalars(
            select(m.Job).where(
                m.Job.user_id == user_id,
                m.Job.company_id == (company.id if company else ""),
            )
        ).all()
        for candidate in candidates:
            if normalize(candidate.title) != normalize(data.title) or normalize(candidate.location) != normalize(
                data.location
            ):
                continue
            if SequenceMatcher(None, normalize(candidate.description), normalize(data.description)).ratio() >= 0.94:
                job = candidate
                break
    created = job is None
    if created:
        if not company:
            company = m.Company(
                user_id=user_id, name=data.company, normalized_name=company_name, location=data.location
            )
            db.add(company)
            db.flush()
        details = data.model_dump(
            mode="json",
            exclude={
                "title",
                "company",
                "location",
                "description",
                "url",
                "source_id",
                "external_id",
                "skills",
                "posted_at",
            },
        )
        posted = data.posted_at
        if posted and posted.tzinfo:
            from datetime import timezone

            posted = posted.astimezone(timezone.utc).replace(tzinfo=None)
        job = m.Job(
            user_id=user_id,
            company_id=company.id,
            title=data.title,
            company=data.company,
            location=data.location,
            description=data.description,
            url=url,
            fingerprint=fingerprint,
            skills=data.skills,
            details=details,
            posted_at=posted,
        )
        job.requirements = analyze_job_description(job)
        db.add(job)
        db.flush()
        attach_universal_role(db, job)
    db.add(m.JobSource(user_id=user_id, job_id=job.id, source_id=source.id, external_id=data.external_id, url=url))
    db.flush()
    return job, created


def match_job(db, user_id, job, role):
    profile = db.scalar(select(m.Profile).where(m.Profile.user_id == user_id))
    resume = db.get(m.Resume, role.resume_id) if role.resume_id else None
    weights = db.scalar(select(m.MatchingConfig).where(m.MatchingConfig.user_id == user_id))
    if not job.requirements:
        job.requirements = analyze_job_description(job)
    result = estimate(
        job,
        profile.data if profile else {},
        resume.parsed if resume and not resume.archived else {},
        role.config,
        weights.weights if weights else DEFAULT_WEIGHTS,
    )
    match = db.scalar(select(m.Match).where(m.Match.job_id == job.id, m.Match.role_id == role.id))
    if not match:
        match = m.Match(user_id=user_id, job_id=job.id, role_id=role.id)
        db.add(match)
    match.score, match.explanation = result["score"], result
    result["eligibility_decision"] = score_decision(
        match.score,
        has_evidence=bool(
            (profile and (profile.data.get("skills") or profile.data.get("experience"))) or (resume and resume.parsed)
        ),
        excluded=bool(result.get("excluded")),
    )
    match.explanation = result
    resume_version = None
    if role.resume_id:
        resume_version = db.scalar(
            select(m.ResumeVersion)
            .where(m.ResumeVersion.resume_id == role.resume_id, m.ResumeVersion.status == "COMPLETED")
            .order_by(m.ResumeVersion.created_at.desc())
        )
    match.resume_version_id = resume_version.id if resume_version else None
    match.job_version = job.requirements_version
    match.engine_version = ENGINE_VERSION
    match.input_hash = hashlib.sha256(
        json.dumps(
            {"job": job.requirements, "resume": resume_version.id if resume_version else None, "role": role.config},
            sort_keys=True,
            default=str,
        ).encode()
    ).hexdigest()
    db.flush()
    if job.posting_type in {"AGENCY", "COMPANY"} and match.score >= role.config.get("minimum_match", 70):
        notify(
            db,
            user_id,
            "Relevant agency job found",
            f"A job matched your {role.name} role at {match.score:.0f}%.",
            f"/jobs/{job.id}",
            "match",
        )
    return match


def rescore_job_applications(db, job):
    """Re-score open applications after a job requirement change.

    The latest explainable result is copied onto the application so reviewers
    can see exactly which job version drove the decision. Existing workflow
    statuses are intentionally preserved; a human must decide whether a
    changed requirement should alter a candidate's progression.
    """
    applications = db.scalars(
        select(m.Application).where(
            m.Application.job_id == job.id,
            m.Application.status.not_in({"HIRED", "WITHDRAWN", "OFFER_ACCEPTED"}),
        )
    ).all()
    changed = 0
    for application in applications:
        role = db.get(m.Role, application.role_id)
        if not role:
            continue
        match = match_job(db, application.user_id, job, role)
        decision = (match.explanation or {}).get("eligibility_decision")
        application.match_score = match.score
        application.match_decision = decision
        application.match_snapshot = dict(match.explanation or {})
        application.matched_job_version = job.requirements_version
        changed += 1
    return changed


def rematch_candidate(db, user_id):
    """Recalculate enabled candidate roles against owned and published agency jobs."""
    roles = db.scalars(select(m.Role).where(m.Role.user_id == user_id, m.Role.enabled.is_(True))).all()
    jobs = db.scalars(
        select(m.Job).where(
            (m.Job.user_id == user_id)
            | (
                m.Job.posting_type.in_(["AGENCY", "COMPANY"])
                & (m.Job.lifecycle_status.in_(["ACTIVE", "PUBLISHED"]))
                & (m.Job.approval_status == "APPROVED")
            )
        )
    ).all()
    for role in roles:
        for job in jobs:
            match_job(db, user_id, job, role)
    return len(roles) * len(jobs)


def passes_filters(job, role, match):
    config = role.config
    if job.ignored or match.explanation["excluded"] or match.score < config.get("minimum_match", 70):
        return False
    if job.posted_at and job.posted_at < m.utcnow() - timedelta(days=config.get("max_age_days", 30)):
        return False
    details = job.details
    if config.get("salary_min") and details.get("salary_max") is not None:
        if details.get("currency") == config.get("currency") and details["salary_max"] < config["salary_min"]:
            return False
    if details.get("experience_min") is not None and details["experience_min"] > config.get("experience_max", 70):
        return False
    mode = config.get("work_mode", "Any")
    if mode != "Any" and details.get("work_mode") not in {None, "Unknown", mode}:
        return False
    return True


def relevant(job, role):
    terms = [role.name] + role.config.get("alternative_titles", []) + role.config.get("keywords", [])
    return any(contains(job.title + " " + job.description, term) for term in terms)


def create_application(db, user_id, job_id, role_id, *, allow_agency_only=False):
    job = db.get(m.Job, job_id)
    now = m.utcnow()
    if (
        job
        and job.posting_type == "COMPANY"
        and job.hiring_mode in {"AGENCY_ONLY", "INTERNAL_REFERRAL", "CONFIDENTIAL"}
        and not allow_agency_only
    ):
        raise HTTPException(409, "This company job is not accepting direct public applications")
    if not job or not (
        job.user_id == user_id
        or (
            job.posting_type in {"AGENCY", "COMPANY"}
            and job.approval_status == "APPROVED"
            and job.lifecycle_status in {"ACTIVE", "PUBLISHED"}
            and not job.ignored
            and (job.expires_at is None or job.expires_at > now)
            and (job.application_deadline is None or job.application_deadline > now)
        )
    ):
        raise HTTPException(404, "Job not found")
    role = owned(db, m.Role, role_id, user_id)
    if not role.enabled:
        raise HTTPException(409, "Enable this role before preparing an application")
    application = db.scalar(
        select(m.Application).where(m.Application.user_id == user_id, m.Application.job_id == job.id)
    )
    if application:
        # Preparing an application is idempotent, but a terminal decision must
        # not be silently resurrected by clicking Apply again.
        if application.status in {"REJECTED", "WITHDRAWN", "HIRED", "OFFER_DECLINED"}:
            raise HTTPException(409, "You already have a closed application for this job")
        return application
    first_stage = db.scalar(
        select(m.RecruitmentStage)
        .where(m.RecruitmentStage.job_id == job.id, m.RecruitmentStage.active.is_(True))
        .order_by(m.RecruitmentStage.position)
    )
    application = m.Application(
        user_id=user_id,
        job_id=job.id,
        role_id=role.id,
        resume_id=role.resume_id,
        stage_id=first_stage.id if first_stage else None,
        status="SHORTLISTED",
    )
    db.add(application)
    db.flush()
    match = match_job(db, user_id, job, role)
    application.match_score = match.score
    application.match_decision = (match.explanation or {}).get("eligibility_decision")
    application.match_snapshot = dict(match.explanation or {})
    application.matched_job_version = job.requirements_version
    if application.match_decision == "ELIGIBLE_FOR_REVIEW":
        application.review_due_at = m.utcnow() + timedelta(days=3)
    event(
        db,
        application,
        "SHORTLISTED",
        "Added to the application center. No external submission made."
        + (
            " Matching requires human review before submission."
            if application.match_decision == "MANUAL_REVIEW"
            else ""
        ),
    )
    # Consent preparation uses this same factory before switching the source to
    # AGENCY. It is not a direct application creation event.
    if not allow_agency_only:
        record_direct_application(db, application)
    from backend.workflow_engine import trigger_workflows

    trigger_workflows(
        db,
        "application_created",
        f"application:{application.id}:created",
        {
            "user_id": user_id,
            "application_id": application.id,
            "application_status": application.status,
            "job_id": job.id,
        },
        user_id,
    )
    return application


AGENCY_DECISION_TRANSITIONS = {
    "SUBMITTED": {"SHORTLISTED", "REJECTED", "INFO_REQUESTED", "ON_HOLD", "INTERVIEW_APPROVED"},
    "SHORTLISTED": {"REJECTED", "INFO_REQUESTED", "ON_HOLD", "INTERVIEW_APPROVED"},
    "INFO_REQUESTED": {"SUBMITTED", "ON_HOLD", "WITHDRAWN"},
    "ON_HOLD": {"SUBMITTED", "SHORTLISTED", "REJECTED", "INFO_REQUESTED", "INTERVIEW_APPROVED"},
    "INTERVIEW": {"INTERVIEW_APPROVED", "REJECTED", "ON_HOLD"},
    "INTERVIEW_APPROVED": {"OFFER", "HIRED", "REJECTED", "ON_HOLD"},
    "OFFER": {"OFFER_ACCEPTED", "OFFER_DECLINED", "ON_HOLD", "REJECTED"},
    "OFFER_ACCEPTED": {"HIRED", "OFFER_DECLINED"},
    "OFFER_DECLINED": set(),
    "REJECTED": set(),
    "WITHDRAWN": set(),
    "HIRED": set(),
}


def record_application_decision(db, application, actor, status, reason=""):
    if status not in AGENCY_DECISION_TRANSITIONS.get(application.status, set()):
        raise HTTPException(409, f"Cannot change an application from {application.status} to {status}")
    previous = application.status
    application.status = status
    if status in {"INTERVIEW_APPROVED", "OFFER", "OFFER_ACCEPTED", "HIRED"}:
        application.evidence = application.evidence or "Interview approval recorded by authorized recruiter"
    db.add(
        m.ApplicationDecision(
            application_id=application.id,
            actor_user_id=actor.id,
            from_status=previous,
            to_status=status,
            reason=reason,
        )
    )
    event(db, application, status, reason or f"Agency decision recorded by {actor.name}")
    if status == "INTERVIEW_APPROVED":
        from backend.interviews import authorize_first_round

        authorize_first_round(db, application, actor.id)
    from backend.workflow_engine import trigger_workflows

    trigger_workflows(
        db,
        "interview_reviewed",
        f"application:{application.id}:status:{status}",
        {
            "user_id": application.user_id,
            "application_id": application.id,
            "application_status": application.status,
            "job_id": application.job_id,
        },
        actor.id,
    )
    notify(
        db,
        application.user_id,
        "Application status updated",
        f"Your application is now {status.replace('_', ' ').title()}.",
        f"/applications/{application.id}",
        "application",
    )
    return application


def event(db, application, status, note):
    application.status = status
    db.add(m.ApplicationEvent(user_id=application.user_id, application_id=application.id, status=status, note=note))
    audit(db, application.user_id, "application." + status.lower(), application.id)


def prepare_application(db, application):
    role = db.get(m.Role, application.role_id)
    profile = db.scalar(select(m.Profile).where(m.Profile.user_id == application.user_id))
    resume = db.get(m.Resume, role.resume_id) if role.resume_id else None
    missing = []
    if not role.enabled:
        missing.append("Enable the job role")
    if not resume or resume.archived:
        missing.append("Select an active resume for this role")
    info = profile.data if profile else {}
    for field in ("full_name", "email", "phone"):
        if not info.get(field):
            missing.append(f"Complete profile field: {field}")
    answers = db.scalars(
        select(m.Answer).where(
            m.Answer.user_id == application.user_id, (m.Answer.role_id.is_(None)) | (m.Answer.role_id == role.id)
        )
    ).all()
    merged = {a.question: a.answer for a in sorted(answers, key=lambda a: a.role_id is not None)}
    job = db.get(m.Job, application.job_id)
    application.resume_id = role.resume_id
    application.prepared = {
        "candidate": info,
        "resume_name": resume.name if resume else None,
        "answers": merged,
        "missing": missing,
        "url": job.url,
        "submission_supported": False,
    }
    status = "ACTION_REQUIRED" if missing else "MANUAL_REVIEW"
    note = "; ".join(missing) if missing else "Application prepared. Open the employer form and submit manually."
    event(db, application, status, note)
    notify(db, application.user_id, "Application needs your review", note, f"/applications/{application.id}", "action")
    return application


def enqueue_run(db, user_id, role_id):
    role = owned(db, m.Role, role_id, user_id)
    # Lock the role to serialize scheduler and Run Now requests.
    db.scalar(select(m.Role).where(m.Role.id == role.id).with_for_update())
    if not role.enabled:
        raise HTTPException(409, "Enable this role first")
    active = db.scalar(select(m.Run).where(m.Run.role_id == role.id, m.Run.status.in_(["QUEUED", "RUNNING", "RETRY"])))
    if active:
        return active
    run = m.Run(user_id=user_id, role_id=role.id, status="QUEUED", counters={}, logs=[])
    db.add(run)
    db.flush()
    db.add(m.Task(user_id=user_id, kind="discovery", target_id=run.id))
    audit(db, user_id, "automation.queued", run.id)
    return run
