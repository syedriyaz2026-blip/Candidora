"""Provider-neutral commercial, assignment and reporting services for agencies."""

import re
from datetime import timedelta
from uuid import uuid4

from sqlalchemy import func, select

from backend import models as m

CONTRACT_VERSION_FIELDS = (
    "title",
    "contract_type",
    "start_date",
    "end_date",
    "value",
    "currency",
    "terms",
    "contract_number",
    "fee_type",
    "fee_percentage",
    "fixed_placement_fee",
    "replacement_period_days",
    "payment_terms",
    "candidate_ownership_days",
    "submission_limit",
    "covered_industries",
    "covered_locations",
    "covered_job_types",
    "confidentiality_terms",
    "data_processing_terms",
    "contact_persons",
)


def contract_snapshot(contract) -> dict:
    snapshot = {}
    for field in CONTRACT_VERSION_FIELDS:
        value = getattr(contract, field)
        snapshot[field] = value.isoformat() if hasattr(value, "isoformat") else value
    return snapshot


def create_contract_version(db, contract, actor_user_id, *, status="DRAFT", change_note="", version_number=None):
    if version_number is None:
        current = db.scalar(
            select(func.max(m.ClientContractVersion.version_number)).where(
                m.ClientContractVersion.contract_id == contract.id
            )
        )
        version_number = max(int(current or 0) + 1, int(contract.current_version or 1))
    version = m.ClientContractVersion(
        contract_id=contract.id,
        version_number=version_number,
        status=status,
        snapshot=contract_snapshot(contract),
        change_note=change_note,
        created_by_user_id=actor_user_id,
    )
    db.add(version)
    contract.current_version = version_number
    return version


def activate_contract_version(db, contract, version, actor_user_id, now=None):
    now = now or m.utcnow()
    active_versions = db.scalars(
        select(m.ClientContractVersion).where(
            m.ClientContractVersion.contract_id == contract.id,
            m.ClientContractVersion.status == "ACTIVE",
        )
    ).all()
    for previous in active_versions:
        previous.status = "SUPERSEDED"
        previous.superseded_at = now
    version.status = "ACTIVE"
    version.approved_by_user_id = actor_user_id
    version.approved_at = now
    version.effective_at = now
    contract.status = "ACTIVE"
    contract.approval_history = [
        *(contract.approval_history or []),
        {
            "status": "ACTIVE",
            "version": version.version_number,
            "actor_user_id": actor_user_id,
            "at": now.isoformat(),
        },
    ]
    return version


def payment_term_days(payment_terms: str | None) -> int:
    match = re.search(r"\d+", payment_terms or "")
    return max(0, min(int(match.group(0)), 3650)) if match else 30


def agency_invoice_for_placement(db, placement, actor_user_id, *, tax_rate=0, due_date=None, notes=""):
    existing = db.scalar(select(m.AgencyInvoice).where(m.AgencyInvoice.placement_id == placement.id))
    if existing:
        return existing
    submission = db.get(m.AgencyCandidateSubmission, placement.submission_id)
    if not submission:
        raise ValueError("The placement submission is missing")
    share = db.scalar(
        select(m.AgencyJobShare).where(
            m.AgencyJobShare.job_id == placement.job_id,
            m.AgencyJobShare.agency_id == placement.agency_id,
        )
    )
    contract = db.get(m.ClientContract, share.contract_id) if share else None
    if not contract:
        raise ValueError("The placement contract is missing")
    if placement.fee_amount is None or placement.fee_status not in {"ELIGIBLE", "CALCULATED"}:
        raise ValueError("A calculated eligible placement fee is required")
    now = m.utcnow()
    due = due_date or (now + timedelta(days=payment_term_days(contract.payment_terms)))
    subtotal = round(float(placement.fee_amount), 2)
    tax = round(subtotal * float(tax_rate) / 100, 2)
    invoice = m.AgencyInvoice(
        placement_id=placement.id,
        contract_id=contract.id,
        agency_id=placement.agency_id,
        company_organization_id=placement.company_organization_id,
        invoice_number=f"AG-{now:%Y%m%d}-{uuid4().hex[:8].upper()}",
        status="DRAFT",
        subtotal=subtotal,
        tax_rate=tax_rate,
        tax_amount=tax,
        total_amount=round(subtotal + tax, 2),
        currency=placement.fee_currency or contract.currency,
        issue_date=now,
        due_date=due,
        line_items=[
            {
                "description": "Agency placement fee",
                "submission_id": submission.id,
                "job_id": placement.job_id,
                "candidate_user_id": placement.candidate_user_id,
                "amount": subtotal,
            }
        ],
        notes=notes,
        payment_events=[
            {"action": "CREATED", "actor_user_id": actor_user_id, "at": now.isoformat()}
        ],
    )
    db.add(invoice)
    placement.invoice_status = "DRAFT"
    return invoice


def append_invoice_event(invoice, action, actor_user_id, **extra):
    invoice.payment_events = [
        *(invoice.payment_events or []),
        {"action": action, "actor_user_id": actor_user_id, "at": m.utcnow().isoformat(), **extra},
    ]


def apply_invoice_action(invoice, action, actor_user_id, *, amount=None, provider="local", provider_invoice_id=None, note=""):
    if action == "SEND":
        if invoice.status not in {"DRAFT", "READY"}:
            raise ValueError("Only draft or ready invoices can be sent")
        invoice.status = "SENT"
    elif action == "MARK_PAID":
        if invoice.status not in {"SENT", "OVERDUE"}:
            raise ValueError("Only sent or overdue invoices can be marked paid")
        invoice.status = "PAID"
    elif action == "VOID":
        if invoice.status not in {"DRAFT", "READY", "SENT", "OVERDUE"}:
            raise ValueError("Only unpaid invoices can be voided")
        invoice.status = "VOID"
    elif action == "CREDIT":
        if invoice.status not in {"SENT", "OVERDUE", "PAID", "PARTIALLY_CREDITED"}:
            raise ValueError("Only issued invoices can be credited")
        credit = float(amount if amount is not None else invoice.total_amount)
        if credit <= 0 or credit > invoice.total_amount - invoice.credit_amount:
            raise ValueError("Credit amount exceeds the invoice balance")
        invoice.credit_amount = round(invoice.credit_amount + credit, 2)
        invoice.status = "CREDITED" if invoice.credit_amount >= invoice.total_amount else "PARTIALLY_CREDITED"
    elif action == "REFUND":
        if invoice.status not in {"PAID", "PARTIALLY_REFUNDED", "CREDITED", "PARTIALLY_CREDITED"} or not (
            invoice.status in {"PAID", "PARTIALLY_REFUNDED"}
            or any(event.get("action") == "MARK_PAID" for event in (invoice.payment_events or []))
        ):
            raise ValueError("Only paid invoices can be refunded")
        refund = float(amount if amount is not None else invoice.total_amount)
        if refund <= 0 or refund > invoice.total_amount - invoice.refund_amount:
            raise ValueError("Refund amount exceeds the invoice balance")
        invoice.refund_amount = round(invoice.refund_amount + refund, 2)
        invoice.status = "REFUNDED" if invoice.refund_amount >= invoice.total_amount else "PARTIALLY_REFUNDED"
    else:
        raise ValueError("Unsupported invoice action")
    invoice.provider = provider or invoice.provider
    if provider_invoice_id:
        invoice.provider_invoice_id = provider_invoice_id
    append_invoice_event(invoice, action, actor_user_id, amount=amount, provider=provider, note=note)
    return invoice


def reconcile_replacement_periods(db, *, agency_id=None, actor_user_id=None, now=None):
    now = now or m.utcnow()
    query = select(m.AgencyPlacement).where(
        m.AgencyPlacement.replacement_period_end.is_not(None),
        m.AgencyPlacement.replacement_period_end <= now,
        m.AgencyPlacement.status == "REPLACEMENT_PERIOD_ACTIVE",
    )
    if agency_id:
        query = query.where(m.AgencyPlacement.agency_id == agency_id)
    rows = db.scalars(query).all()
    for placement in rows:
        placement.status = "REPLACEMENT_PERIOD_EXPIRED"
        if placement.fee_amount is not None and placement.fee_status in {"NOT_ELIGIBLE", "ELIGIBILITY_PENDING"}:
            placement.fee_status = "CALCULATED"
    return rows


def assignment_matches(assignment, *, job_id=None, candidate_user_id=None, client_organization_id=None):
    if assignment.status != "APPROVED":
        return False
    if assignment.scope_type == "CLIENT":
        return bool(client_organization_id and client_organization_id == assignment.client_organization_id)
    if assignment.scope_type == "CANDIDATE":
        return bool(candidate_user_id and candidate_user_id == assignment.candidate_user_id)
    if assignment.scope_type == "ASSIGNED":
        return bool(
            (job_id and job_id in (assignment.scope_ids or []))
            or (candidate_user_id and candidate_user_id in (assignment.scope_ids or []))
        )
    return bool(job_id and job_id == assignment.job_id)


def recruiter_has_assignment(db, agency_id, recruiter_user_id, *, job_id=None, candidate_user_id=None, client_organization_id=None):
    rows = db.scalars(
        select(m.AgencyAssignment).where(
            m.AgencyAssignment.agency_id == agency_id,
            m.AgencyAssignment.recruiter_user_id == recruiter_user_id,
            m.AgencyAssignment.status == "APPROVED",
        )
    ).all()
    return any(
        assignment_matches(
            row,
            job_id=job_id,
            candidate_user_id=candidate_user_id,
            client_organization_id=client_organization_id,
        )
        for row in rows
    )


def company_pipeline_projection(db, job, organization_id):
    stages = db.scalars(
        select(m.RecruitmentStage)
        .where(
            m.RecruitmentStage.job_id == job.id,
            m.RecruitmentStage.active.is_(True),
            m.RecruitmentStage.visibility.in_(["COMPANY", "BOTH"]),
        )
        .order_by(m.RecruitmentStage.position)
    ).all()
    applications = db.scalars(select(m.Application).where(m.Application.job_id == job.id)).all()
    items = []
    for application in applications:
        submission = db.scalar(
            select(m.AgencyCandidateSubmission).where(m.AgencyCandidateSubmission.application_id == application.id)
        )
        if submission and submission.company_organization_id != organization_id:
            continue
        stage = db.get(m.RecruitmentStage, application.stage_id) if application.stage_id else None
        if stage and stage.visibility not in {"COMPANY", "BOTH"}:
            continue
        candidate = db.get(m.User, application.user_id)
        items.append(
            {
                "application_id": application.id,
                "candidate_user_id": application.user_id,
                "candidate_name": candidate.name if candidate else None,
                "status": application.status,
                "stage": {"id": stage.id, "key": stage.key, "name": stage.name} if stage else None,
                "source_type": application.source_type,
                "submission_id": submission.id if submission else None,
            }
        )
    return {
        "job_id": job.id,
        "stages": [
            {"id": stage.id, "key": stage.key, "name": stage.name, "position": stage.position}
            for stage in stages
        ],
        "items": items,
    }


def agency_metrics(db, agency_id, days=30):
    since = m.utcnow() - timedelta(days=days)
    submissions = db.scalars(
        select(m.AgencyCandidateSubmission).where(
            m.AgencyCandidateSubmission.agency_id == agency_id,
            m.AgencyCandidateSubmission.created_at >= since,
        )
    ).all()
    placements = db.scalars(
        select(m.AgencyPlacement).where(
            m.AgencyPlacement.agency_id == agency_id,
            m.AgencyPlacement.created_at >= since,
        )
    ).all()
    scorecards = db.scalars(
        select(m.AgencyScorecard).where(
            m.AgencyScorecard.agency_id == agency_id,
            m.AgencyScorecard.created_at >= since,
        )
    ).all()
    avg_score = round(sum(row.score for row in scorecards) / len(scorecards), 2) if scorecards else None
    response_hours = [
        (row.responded_at - row.created_at).total_seconds() / 3600
        for row in scorecards
        if row.responded_at and row.created_at
    ]
    contracts = db.scalars(
        select(m.ClientContract).where(m.ClientContract.agency_id == agency_id)
    ).all()
    slas = db.scalars(
        select(m.ClientSLA).where(m.ClientSLA.contract_id.in_([row.id for row in contracts] or ["__none__"]))
    ).all()
    return {
        "window_days": days,
        "submissions": len(submissions),
        "placements": len(placements),
        "placement_rate": round(100 * len(placements) / max(1, len(submissions)), 2),
        "quality_score": avg_score,
        "average_response_hours": round(sum(response_hours) / len(response_hours), 2) if response_hours else None,
        "fees": round(sum(row.fee_amount or 0 for row in placements), 2),
        "sla_targets": [
            {"contract_id": row.contract_id, "metric": row.metric, "target_value": row.target_value, "unit": row.unit}
            for row in slas
        ],
    }
