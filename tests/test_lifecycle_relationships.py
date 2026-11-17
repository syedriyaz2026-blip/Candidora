"""Canonical lifecycle ledger evidence, transaction boundaries, and tenant isolation."""

import re
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import event as sa_event
from sqlalchemy import func, select
from sqlalchemy.dialects import mysql
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateColumn

from backend import models as m
from backend.candidate_lifecycle import confirm_employee, ensure_onboarding_case, record_candidate_status
from backend.lifecycle_relationships import (
    record_agency_assignment_relationships,
    record_direct_application,
    record_employee_relationships,
    record_interview_relationships,
    record_offer_relationships,
    record_placement_relationships,
    record_workforce_deployment_relationship,
)
from backend.rbac import assign_role_to_user, get_user_permissions
from backend.relationship_engine import can_access_relationship
from backend.security import password_hasher
from backend.services import create_application


@pytest.fixture
def journey(client, db, user, role):
    organization = m.Organization(name="Lifecycle employer", normalized_name="lifecycle-employer")
    other_org = m.Organization(name="Unrelated employer", normalized_name="unrelated-employer")
    db.add_all([organization, other_org])
    db.flush()
    hr = m.User(
        email="ledger-hr@example.com",
        name="HR",
        account_type="company",
        organization_id=organization.id,
        password_hash=password_hasher.hash("Ledger-password-31415!"),
    )
    db.add(hr)
    db.flush()
    assign_role_to_user(db, hr.id, "company_admin", is_primary=True)
    company = m.Company(user_id=hr.id, name=organization.name, normalized_name=organization.normalized_name)
    db.add(company)
    db.flush()
    job = m.Job(
        user_id=hr.id,
        organization_id=organization.id,
        company_id=company.id,
        title="Python Engineer",
        company=company.name,
        description="Develop Python APIs and SQL services.",
        url="https://example.test/lifecycle-job",
        fingerprint="lifecycle-ledger-job",
        posting_type="COMPANY",
        hiring_mode="DIRECT",
        lifecycle_status="ACTIVE",
        approval_status="APPROVED",
    )
    db.add(job)
    db.commit()
    return SimpleNamespace(
        candidate=db.get(m.User, user["id"]),
        role=db.get(m.Role, role["id"]),
        organization=organization,
        other_org=other_org,
        hr=hr,
        job=job,
    )


def ledger(db, source_type=None):
    statement = select(m.EntityRelationship).order_by(m.EntityRelationship.created_at, m.EntityRelationship.id)
    if source_type:
        statement = statement.where(m.EntityRelationship.source_type == source_type)
    return list(db.scalars(statement))


def event_count(db, user_id):
    return db.scalar(
        select(func.count(m.CandidateLifecycleEvent.id)).where(m.CandidateLifecycleEvent.user_id == user_id)
    )


def grants(db, candidate):
    return (
        candidate.primary_role_id,
        get_user_permissions(db, candidate.id),
        db.scalar(select(func.count(m.UserRole.id))),
        db.scalar(select(func.count(m.AgencyMember.id))),
        db.scalar(select(func.count(m.CandidateShareConsent.id))),
    )


def accepted_offer(db, journey):
    application = create_application(db, journey.candidate.id, journey.job.id, journey.role.id)
    application.status = "OFFER_ACCEPTED"
    journey.candidate.candidate_status = "OFFER_ACCEPTED"
    offer = m.Offer(
        application_id=application.id,
        created_by_user_id=journey.hr.id,
        title=journey.job.title,
        status="ACCEPTED",
        approval_status="APPROVED",
    )
    db.add(offer)
    db.flush()
    case = ensure_onboarding_case(db, offer, application, journey.job)
    db.commit()
    return application, offer, case


def test_offer_relationship_projects_exact_application_and_is_idempotent(db, journey):
    application = create_application(db, journey.candidate.id, journey.job.id, journey.role.id)
    offer = m.Offer(
        application_id=application.id,
        created_by_user_id=journey.hr.id,
        title=journey.job.title,
        status="SENT",
        approval_status="APPROVED",
    )
    db.add(offer)
    db.flush()

    first = record_offer_relationships(db, offer, journey.hr)
    second = record_offer_relationships(db, offer, journey.hr)
    db.commit()

    assert len(first) == len(second) == 1
    assert len(ledger(db, "OFFER")) == 1
    edge = ledger(db, "OFFER")[0]
    assert (edge.subject_type, edge.subject_id, edge.relationship_type) == ("APPLICATION", application.id, "OFFERED_BY")
    assert (edge.target_type, edge.target_id, edge.scope_id) == ("ORGANIZATION", journey.organization.id, journey.job.id)


def test_interview_relationship_projects_only_active_same_tenant_panel_members(db, journey):
    reviewer = m.User(
        email="panel-reviewer@example.com",
        name="Panel reviewer",
        account_type="company",
        organization_id=journey.organization.id,
        password_hash=password_hasher.hash("Panel-password-31415!"),
    )
    outsider = m.User(
        email="outside-panel@example.com",
        name="Outside reviewer",
        account_type="company",
        organization_id=journey.other_org.id,
        password_hash=password_hasher.hash("Panel-password-31415!"),
    )
    db.add_all([reviewer, outsider])
    db.flush()
    application = create_application(db, journey.candidate.id, journey.job.id, journey.role.id)
    round_row = m.InterviewRound(
        job_id=journey.job.id,
        position=1,
        name="Panel",
        interview_type="HUMAN_INTERVIEW",
        config={"reviewer_user_ids": [reviewer.id, outsider.id, reviewer.id]},
        active=True,
    )
    db.add(round_row)
    db.flush()
    session = m.InterviewSession(
        application_id=application.id,
        round_id=round_row.id,
        session_key="ledger-interview-session-key",
        attempt=1,
        status="AUTHORIZED",
    )
    db.add(session)
    db.flush()

    edges = record_interview_relationships(db, session, application, round_row, journey.hr.id)
    db.commit()

    assert len(edges) == 1
    assert len(ledger(db, "INTERVIEW_SESSION")) == 1
    edge = ledger(db, "INTERVIEW_SESSION")[0]
    assert (edge.subject_id, edge.relationship_type, edge.target_id, edge.scope_id) == (
        journey.candidate.id,
        "INTERVIEWED_BY",
        reviewer.id,
        application.id,
    )


def test_placement_relationship_projects_confirmed_agency_handoff_once(db, journey):
    agency = m.Agency(owner_user_id=journey.hr.id, name="Ledger agency", status="APPROVED")
    db.add(agency)
    db.flush()
    application = create_application(db, journey.candidate.id, journey.job.id, journey.role.id)
    submission = m.AgencyCandidateSubmission(
        application_id=application.id,
        candidate_user_id=journey.candidate.id,
        agency_id=agency.id,
        recruiter_user_id=journey.hr.id,
        company_organization_id=journey.organization.id,
        job_id=journey.job.id,
        status="HIRED",
        handover_state="PLACEMENT_CONFIRMED",
    )
    db.add(submission)
    db.flush()
    placement = m.AgencyPlacement(
        submission_id=submission.id,
        agency_id=agency.id,
        company_organization_id=journey.organization.id,
        candidate_user_id=journey.candidate.id,
        job_id=journey.job.id,
        status="REPLACEMENT_PERIOD_ACTIVE",
    )
    db.add(placement)
    db.flush()

    first = record_placement_relationships(db, placement, journey.hr)
    second = record_placement_relationships(db, placement, journey.hr)
    db.commit()

    assert len(first) == len(second) == 1
    assert len(ledger(db, "AGENCY_PLACEMENT")) == 1
    edge = ledger(db, "AGENCY_PLACEMENT")[0]
    assert (edge.subject_id, edge.relationship_type, edge.target_id, edge.scope_id) == (
        journey.candidate.id,
        "PLACED_BY",
        agency.id,
        journey.job.id,
    )


def test_approved_agency_assignment_projects_exact_job_and_candidate_scope(db, journey):
    agency = m.Agency(owner_user_id=journey.hr.id, name="Assignment agency", status="APPROVED")
    recruiter = m.User(
        email="assignment-recruiter@example.com",
        name="Assignment recruiter",
        account_type="agency",
        password_hash=password_hasher.hash("Assignment-password-31415!"),
    )
    db.add_all([agency, recruiter])
    db.flush()
    assignment = m.AgencyAssignment(
        agency_id=agency.id,
        recruiter_user_id=recruiter.id,
        client_organization_id=journey.organization.id,
        job_id=journey.job.id,
        candidate_user_id=journey.candidate.id,
        scope_type="ASSIGNED",
        status="APPROVED",
        assigned_by_user_id=journey.hr.id,
        approved_by_user_id=journey.hr.id,
    )
    db.add(assignment)
    db.flush()

    edges = record_agency_assignment_relationships(db, assignment, journey.hr)
    db.commit()

    assert len(edges) == 2
    assert {(edge.target_type, edge.target_id) for edge in ledger(db, "AGENCY_ASSIGNMENT")} == {
        ("JOB", journey.job.id),
        ("CANDIDATE", journey.candidate.id),
    }


def test_active_workforce_deployment_projects_employee_client_edge_once(db, journey):
    employee = m.Employee(
        user_id=journey.candidate.id,
        organization_id=journey.organization.id,
        employee_number="WORKFORCE-001",
        status="ACTIVE",
    )
    client = m.Organization(name="Deployment client", normalized_name="deployment-client")
    db.add_all([employee, client])
    db.flush()
    deployment = m.WorkforceDeployment(
        organization_id=journey.organization.id,
        employee_id=employee.id,
        client_organization_id=client.id,
        title="Client delivery",
        status="ACTIVE",
        utilization_percent=75,
    )
    db.add(deployment)
    db.flush()

    first = record_workforce_deployment_relationship(db, deployment, journey.hr)
    second = record_workforce_deployment_relationship(db, deployment, journey.hr)
    db.commit()

    assert first.id == second.id
    edge = ledger(db, "WORKFORCE_DEPLOYMENT")[0]
    assert (edge.subject_type, edge.subject_id, edge.relationship_type, edge.target_id) == (
        "EMPLOYEE",
        employee.id,
        "DEPLOYED_TO",
        client.id,
    )


def test_workforce_allocation_rejects_overcommit_and_invalid_bench(db, journey):
    from backend import schemas as s
    from backend.api.workforce import _validate_refs

    employee = m.Employee(
        user_id=journey.candidate.id,
        organization_id=journey.organization.id,
        employee_number="WORKFORCE-002",
        status="ACTIVE",
    )
    db.add(employee)
    db.flush()
    existing = m.WorkforceDeployment(
        organization_id=journey.organization.id,
        employee_id=employee.id,
        client_organization_id=journey.organization.id,
        title="Existing allocation",
        status="ACTIVE",
        utilization_percent=60,
    )
    db.add(existing)
    db.flush()
    overcommitted = s.WorkforceDeploymentInput(
        employee_id=employee.id,
        client_organization_id=journey.organization.id,
        title="Second allocation",
        status="ACTIVE",
        utilization_percent=41,
    )
    with pytest.raises(HTTPException, match="100%"):
        _validate_refs(db, overcommitted, journey.organization.id)

    invalid_bench = s.WorkforceDeploymentInput(
        employee_id=employee.id,
        client_organization_id=journey.organization.id,
        title="Bench allocation",
        status="BENCH",
    )
    with pytest.raises(HTTPException, match="Bench"):
        _validate_refs(db, invalid_bench, journey.organization.id)


def test_workforce_transition_moves_active_allocation_to_bench(db, journey):
    from backend.api.workforce import transition_deployment
    from backend.schemas import WorkforceDeploymentTransitionInput

    employee = m.Employee(
        user_id=journey.candidate.id,
        organization_id=journey.organization.id,
        employee_number="WORKFORCE-003",
        status="ACTIVE",
    )
    client = m.Organization(name="Transition client", normalized_name="transition-client")
    db.add_all([employee, client])
    db.flush()
    deployment = m.WorkforceDeployment(
        organization_id=journey.organization.id,
        employee_id=employee.id,
        client_organization_id=client.id,
        title="Transition allocation",
        status="ACTIVE",
        utilization_percent=100,
    )
    db.add(deployment)
    db.commit()

    result = transition_deployment(
        deployment.id,
        WorkforceDeploymentTransitionInput(status="BENCH", note="Client assignment ended"),
        journey.hr,
        db,
    )
    assert result["status"] == "BENCH"
    db.refresh(deployment)
    assert deployment.client_organization_id is None
    assert deployment.job_id is None
    assert deployment.utilization_percent == 0


def test_workforce_redeployment_closes_previous_and_creates_planned_successor(db, journey):
    from backend.api.workforce import redeploy
    from backend.schemas import WorkforceRedeploymentInput

    employee = m.Employee(
        user_id=journey.candidate.id,
        organization_id=journey.organization.id,
        employee_number="WORKFORCE-004",
        status="ACTIVE",
    )
    client = m.Organization(name="Redeploy client", normalized_name="redeploy-client")
    db.add_all([employee, client])
    db.flush()
    deployment = m.WorkforceDeployment(
        organization_id=journey.organization.id,
        employee_id=employee.id,
        client_organization_id=journey.organization.id,
        title="Current assignment",
        status="ACTIVE",
        utilization_percent=100,
    )
    db.add(deployment)
    db.commit()

    result = redeploy(
        deployment.id,
        WorkforceRedeploymentInput(client_organization_id=client.id, title="Next assignment", utilization_percent=80),
        journey.hr,
        db,
    )
    db.refresh(deployment)
    assert result["replacement"]["status"] == "PLANNED"
    assert result["previous"]["status"] == "COMPLETED"
    assert deployment.status == "COMPLETED"


def test_learning_course_enrollment_lifecycle_is_tenant_scoped(db, journey):
    from backend.api.learning import complete, create_course, enroll, start
    from backend.schemas import TrainingCourseInput, TrainingEnrollmentInput

    employee = m.Employee(
        user_id=journey.candidate.id,
        organization_id=journey.organization.id,
        employee_number="LEARNING-001",
        status="ACTIVE",
    )
    db.add(employee)
    db.flush()
    course = create_course(
        TrainingCourseInput(code="SEC-101", title="Secure delivery", duration_hours=4),
        journey.hr,
        db,
    )
    enrollment = enroll(
        TrainingEnrollmentInput(course_id=course["id"], employee_id=employee.id),
        journey.hr,
        db,
    )
    assert enrollment["status"] == "ENROLLED"
    started = start(enrollment["id"], journey.hr, db)
    assert started["status"] == "IN_PROGRESS"
    finished = complete(enrollment["id"], journey.hr, db)
    assert finished["status"] == "COMPLETED"


def employee_bridge(db, journey, application, offer, case):
    employee = m.Employee(
        user_id=journey.candidate.id,
        organization_id=journey.organization.id,
        employee_number="LEDGER-001",
        source_application_id=application.id,
        source_offer_id=offer.id,
        status="ONBOARDING",
    )
    db.add(employee)
    db.flush()
    case.employee_id = employee.id
    case.status = "IN_PROGRESS"
    return employee


def lifecycle(db, journey, application, offer, status, **changes):
    return record_candidate_status(
        db,
        journey.candidate,
        status,
        application_id=application.id,
        offer_id=offer.id,
        **({"actor_id": journey.hr.id, "validate": False} | changes),
    )


def approve(case):
    case.status = "APPROVED"
    case.item_status = {item: "ACCEPTED" for item in case.required_items}


def login_hr(client, journey):
    response = client.post("/api/auth/login", json={"email": journey.hr.email, "password": "Ledger-password-31415!"})
    assert response.status_code == 200, response.text
    client.headers["X-CSRF-Token"] = response.json()["csrf"]


@pytest.mark.parametrize("candidate_has_other_org", [False, True])
def test_direct_creation_records_canonical_ids_and_job_scope_once(client, db, journey, candidate_has_other_org):
    if candidate_has_other_org:
        journey.candidate.organization_id = journey.other_org.id
        db.commit()
    before = grants(db, journey.candidate)
    payload = {"job_id": journey.job.id, "role_id": journey.role.id}
    first = client.post("/api/applications", json=payload)
    assert first.status_code == 201, first.text
    again = client.post("/api/applications", json=payload)
    assert again.status_code == 201 and again.json()["id"] == first.json()["id"]
    rows = ledger(db)
    assert len(rows) == 1
    edge = rows[0]
    assert (edge.subject_type, edge.subject_id, edge.relationship_type) == (
        "CANDIDATE",
        journey.candidate.id,
        "CREATED",
    )
    assert (edge.target_type, edge.target_id) == ("APPLICATION", first.json()["id"])
    assert (edge.scope_type, edge.scope_id, edge.organization_id) == ("JOB", journey.job.id, journey.organization.id)
    assert (edge.source_type, edge.source_id, edge.created_by_user_id) == (
        "DIRECT_APPLICATION",
        first.json()["id"],
        journey.candidate.id,
    )
    assert edge.agency_id is None and edge.consent_id is None
    assert edge.metadata_json == {"application_id": first.json()["id"], "job_id": journey.job.id}
    assert db.get(m.Application, first.json()["id"]).applied_at is None
    assert grants(db, journey.candidate) == before


def test_confirmation_cannot_activate_canonical_employee_before_checklist_approval(db, journey):
    application, offer, case = accepted_offer(db, journey)
    employee = employee_bridge(db, journey, application, offer, case)
    approver = m.User(
        email="confirmation-only-approver@example.com",
        name="Approval reviewer",
        password_hash="fixture",
        account_type="company",
        organization_id=journey.organization.id,
    )
    db.add(approver)
    db.flush()
    assign_role_to_user(
        db, approver.id, "company_user", scope_type="organization", scope_id=journey.organization.id, is_primary=True
    )
    approval = m.ApprovalRequest(
        organization_id=journey.organization.id,
        requester_id=journey.candidate.id,
        approver_id=approver.id,
        request_type="EMPLOYEE_CONFIRMATION",
        target_type="EMPLOYEE_CONFIRMATION",
        target_id=employee.id,
        status="APPROVED",
        payload={"recommendation": "CONFIRM"},
        decided_at=m.utcnow(),
    )
    db.add(approval)
    db.flush()
    with pytest.raises(HTTPException, match="checklist"):
        confirm_employee(db, employee, approval.id, approver)
    assert employee.status == "ONBOARDING"
    assert ledger(db, "ONBOARDING_CASE") == []


def test_approved_confirmation_activates_exact_canonical_employee_and_emits_ledger(db, journey):
    application, offer, case = accepted_offer(db, journey)
    employee = employee_bridge(db, journey, application, offer, case)
    approve(case)
    approver = m.User(
        email="confirmation-ledger-approver@example.com",
        name="Approval reviewer",
        password_hash="fixture",
        account_type="company",
        organization_id=journey.organization.id,
    )
    db.add(approver)
    db.flush()
    assign_role_to_user(
        db, approver.id, "company_user", scope_type="organization", scope_id=journey.organization.id, is_primary=True
    )
    approval = m.ApprovalRequest(
        organization_id=journey.organization.id,
        requester_id=journey.candidate.id,
        approver_id=approver.id,
        request_type="EMPLOYEE_CONFIRMATION",
        target_type="EMPLOYEE_CONFIRMATION",
        target_id=employee.id,
        status="APPROVED",
        payload={"recommendation": "CONFIRM"},
        decided_at=m.utcnow(),
    )
    db.add(approval)
    db.flush()
    confirm_employee(db, employee, approval.id, approver)
    db.commit()
    assert employee.status == "ACTIVE"
    assert case.status == "COMPLETED"
    assert {(row.subject_type, row.relationship_type, row.target_type) for row in ledger(db, "ONBOARDING_CASE")} == {
        ("CANDIDATE", "SCOPED_TO", "EMPLOYEE"),
        ("APPLICATION", "SCOPED_TO", "EMPLOYEE"),
        ("EMPLOYEE", "EMPLOYED_BY", "ORGANIZATION"),
    }
    confirm_employee(db, employee, approval.id, approver)
    db.commit()
    assert len(ledger(db, "ONBOARDING_CASE")) == 3


@pytest.mark.parametrize("blocked", ["disabled_role", "unpublished", "agency_only", "foreign_role"])
def test_rejected_application_never_emits_relationship(client, db, journey, blocked):
    expected = 409
    if blocked == "disabled_role":
        journey.role.enabled = False
    elif blocked == "unpublished":
        journey.job.lifecycle_status = "DRAFT"
        expected = 404
    elif blocked == "agency_only":
        journey.job.hiring_mode = "AGENCY_ONLY"
    else:
        journey.role.user_id = journey.hr.id
        expected = 404
    db.commit()
    response = client.post("/api/applications", json={"job_id": journey.job.id, "role_id": journey.role.id})
    assert response.status_code == expected, response.text
    assert ledger(db) == []
    assert db.scalar(select(func.count(m.Application.id))) == 0


def test_consent_preparation_is_not_recorded_as_direct_application(db, journey):
    journey.job.hiring_mode = "AGENCY_ONLY"
    db.commit()
    application = create_application(db, journey.candidate.id, journey.job.id, journey.role.id, allow_agency_only=True)
    application.source_type = "AGENCY"
    db.commit()
    assert record_direct_application(db, application) is None
    assert ledger(db) == []
    assert db.scalar(select(func.count(m.CandidateShareConsent.id))) == 0


@pytest.mark.parametrize("failure", [None, "ledger", "downstream_workflow"])
def test_application_and_ledger_rollback_together(db, journey, monkeypatch, failure):
    def fail(*args, **kwargs):
        raise RuntimeError("injected lifecycle failure")

    if failure:
        monkeypatch.setattr(
            "backend.lifecycle_relationships._record"
            if failure == "ledger"
            else "backend.workflow_engine.trigger_workflows",
            fail,
        )
        with pytest.raises(RuntimeError, match="injected lifecycle failure"):
            create_application(db, journey.candidate.id, journey.job.id, journey.role.id)
    else:
        create_application(db, journey.candidate.id, journey.job.id, journey.role.id)
        assert len(ledger(db)) == 1
    db.rollback()
    assert ledger(db) == []
    assert db.scalar(select(func.count(m.Application.id))) == 0
    assert db.scalar(select(func.count(m.ApplicationEvent.id))) == 0


def test_source_replay_is_idempotent_and_does_not_resurrect_revocation(db, journey):
    application = create_application(db, journey.candidate.id, journey.job.id, journey.role.id)
    db.commit()
    edge = ledger(db)[0]
    assert record_direct_application(db, application).id == edge.id
    edge.status = "REVOKED"
    edge.dedupe_key = None
    db.commit()
    assert record_direct_application(db, application).id == edge.id
    db.commit()
    assert len(ledger(db)) == 1 and ledger(db)[0].status == "REVOKED"


def test_source_keys_fit_64_character_mysql_ddl(db, journey):
    application, offer, case = accepted_offer(db, journey)
    employee_bridge(db, journey, application, offer, case)
    lifecycle(db, journey, application, offer, "ONBOARDING")
    column = m.EntityRelationship.__table__.c.dedupe_key
    ddl = str(CreateColumn(column).compile(dialect=mysql.dialect()))
    assert f"VARCHAR({column.type.length})" in ddl
    keys = [edge.dedupe_key for edge in ledger(db)]
    assert len(keys) == 3 and len(set(keys)) == 3
    assert all(re.fullmatch(r"[0-9a-f]{64}", key) for key in keys)
    assert all(len(key) <= min(64, column.type.length) for key in keys)


def test_sqlite_real_savepoint_release_does_not_commit_canonical_row_or_ledger(db, journey):
    if db.bind.dialect.name != "sqlite":
        pytest.skip("Exercises the sqlite3 driver's real transaction state")
    connection = db.connection()
    driver = connection.connection.driver_connection
    statements = []

    def capture(_connection, _cursor, statement, _parameters, _context, _executemany):
        statements.append(statement.upper())

    sa_event.listen(connection, "before_cursor_execute", capture)
    try:
        assert driver.in_transaction is False
        application = create_application(db, journey.candidate.id, journey.job.id, journey.role.id)
        application_id = application.id
        assert any(sql.startswith("SAVEPOINT ") for sql in statements)
        assert any(sql.startswith("RELEASE SAVEPOINT ") for sql in statements)
        # Session.in_transaction() alone would miss SQLite's legacy-savepoint
        # auto-commit trap. Check the actual DBAPI connection after RELEASE.
        assert driver.in_transaction is True
        db.rollback()
        assert driver.in_transaction is False
    finally:
        sa_event.remove(connection, "before_cursor_execute", capture)
    with Session(db.get_bind()) as persisted:
        assert persisted.get(m.Application, application_id) is None
        assert persisted.scalar(select(func.count(m.EntityRelationship.id))) == 0
        assert persisted.scalar(select(func.count(m.ApplicationEvent.id))) == 0


def test_unique_key_recovers_stale_read_without_rolling_back_caller(db, journey, monkeypatch):
    application = create_application(db, journey.candidate.id, journey.job.id, journey.role.id)
    db.commit()
    edge_id = ledger(db)[0].id
    original = db.scalar
    missed = []

    def stale_once(statement, *args, **kwargs):
        if not missed and statement.column_descriptions[0].get("entity") is m.EntityRelationship:
            missed.append(True)
            return None
        return original(statement, *args, **kwargs)

    monkeypatch.setattr(db, "scalar", stale_once)
    pending = m.ApplicationEvent(
        user_id=journey.candidate.id,
        application_id=application.id,
        status="SHORTLISTED",
        note="Caller transaction survives duplicate edge",
    )
    db.add(pending)
    assert record_direct_application(db, application).id == edge_id
    db.commit()
    assert missed and len(ledger(db)) == 1
    assert db.get(m.ApplicationEvent, pending.id).note == "Caller transaction survives duplicate edge"


def test_replaying_legacy_application_does_not_invent_a_new_creation_event(client, db, journey):
    application = m.Application(
        user_id=journey.candidate.id, job_id=journey.job.id, role_id=journey.role.id, status="SHORTLISTED"
    )
    db.add(application)
    db.commit()
    response = client.post("/api/applications", json={"job_id": journey.job.id, "role_id": journey.role.id})
    assert response.status_code == 201 and response.json()["id"] == application.id
    assert ledger(db) == []


@pytest.mark.parametrize("starting_status", ["OFFER_ACCEPTED", "ONBOARDING", "EMPLOYEE"])
def test_hr_conversion_and_activation_link_and_reuse_the_same_employee(client, db, journey, starting_status):
    application, offer, case = accepted_offer(db, journey)
    journey.candidate.candidate_status = starting_status
    if starting_status == "ONBOARDING":
        case.status = "IN_PROGRESS"
    db.commit()
    before_events = event_count(db, journey.candidate.id)
    login_hr(client, journey)
    convert_path = f"/api/people/offers/{offer.id}/convert-to-employee"
    payload = {"user_id": journey.candidate.id, "employee_number": "LEDGER-001"}
    converted = client.post(convert_path, json=payload)
    assert converted.status_code == 201, converted.text
    employee_id = converted.json()["id"]
    db.expire_all()
    assert case.employee_id == employee_id
    assert len(ledger(db, "ONBOARDING_CASE")) == 2
    assert journey.candidate.candidate_status == ("EMPLOYEE" if starting_status == "EMPLOYEE" else "ONBOARDING")
    assert event_count(db, journey.candidate.id) == before_events + (starting_status == "OFFER_ACCEPTED")
    before_activation_events = event_count(db, journey.candidate.id)
    early_ids = {edge.id for edge in ledger(db, "ONBOARDING_CASE")}
    assert not any(row.relationship_type == "EMPLOYED_BY" for row in ledger(db))
    assert client.post(convert_path, json=payload).status_code == 409
    assert event_count(db, journey.candidate.id) == before_activation_events
    assert {edge.id for edge in ledger(db, "ONBOARDING_CASE")} == early_ids
    approve(case)
    db.commit()
    completed = client.post(
        f"/api/people/employees/{employee_id}/onboarding/complete", json={"checklist": {"reviewed": True}}
    )
    assert completed.status_code == 200, completed.text
    db.expire_all()
    edges = ledger(db, "ONBOARDING_CASE")
    assert len(edges) == 3
    assert early_ids <= {edge.id for edge in edges}
    assert event_count(db, journey.candidate.id) == before_activation_events + (starting_status != "EMPLOYEE")
    assert {
        (edge.subject_type, edge.subject_id, edge.relationship_type, edge.target_type, edge.target_id) for edge in edges
    } == {
        ("CANDIDATE", journey.candidate.id, "SCOPED_TO", "EMPLOYEE", employee_id),
        ("APPLICATION", application.id, "SCOPED_TO", "EMPLOYEE", employee_id),
        ("EMPLOYEE", employee_id, "EMPLOYED_BY", "ORGANIZATION", journey.organization.id),
    }
    assert all(
        edge.source_id == case.id
        and edge.organization_id == journey.organization.id
        and edge.scope_type == "ORGANIZATION"
        and edge.scope_id == journey.organization.id
        and edge.agency_id is None
        and edge.consent_id is None
        for edge in edges
    )
    assert all(
        edge.metadata_json
        == {
            "application_id": application.id,
            "job_id": journey.job.id,
            "offer_id": offer.id,
            "onboarding_case_id": case.id,
            "employee_id": employee_id,
        }
        for edge in edges
    )
    before = grants(db, journey.candidate)
    events_after_activation = event_count(db, journey.candidate.id)
    ids = {edge.id for edge in edges}
    record_employee_relationships(db, db.get(m.Employee, employee_id), journey.hr)
    db.commit()
    assert {edge.id for edge in ledger(db, "ONBOARDING_CASE")} == ids
    assert grants(db, journey.candidate) == before
    assert event_count(db, journey.candidate.id) == events_after_activation
    assert db.scalar(select(func.count(m.Employee.id))) == 1
    assert db.get(m.Employee, employee_id).status == "ACTIVE"
    assert case.employee_id == employee_id
    assert (
        client.post(
            f"/api/people/employees/{employee_id}/onboarding/complete", json={"checklist": {"reviewed": True}}
        ).status_code
        == 409
    )
    assert event_count(db, journey.candidate.id) == events_after_activation
    assert len(ledger(db)) == 4


@pytest.mark.parametrize("starting_status", ["OFFER_ACCEPTED", "ONBOARDING", "EMPLOYEE"])
def test_approved_case_employee_creation_emits_without_candidate_status_event(client, db, journey, starting_status):
    application, offer, case = accepted_offer(db, journey)
    journey.candidate.organization_id = journey.organization.id
    journey.candidate.candidate_status = starting_status
    approve(case)
    db.commit()
    before_events = event_count(db, journey.candidate.id)
    login_hr(client, journey)
    payload = {"user_id": journey.candidate.id, "employee_number": "APPROVED-CASE"}
    created = client.post("/api/people/employees", json=payload)
    assert created.status_code == 201, created.text
    employee_id = created.json()["id"]
    db.expire_all()
    employee = db.get(m.Employee, employee_id)
    assert (employee.source_application_id, employee.source_offer_id, case.employee_id) == (
        application.id,
        offer.id,
        employee_id,
    )
    assert employee.status == "ONBOARDING" and journey.candidate.candidate_status == starting_status
    assert event_count(db, journey.candidate.id) == before_events
    edges = ledger(db, "ONBOARDING_CASE")
    assert len(edges) == 2
    assert {(edge.subject_type, edge.subject_id, edge.target_type, edge.target_id) for edge in edges} == {
        ("CANDIDATE", journey.candidate.id, "EMPLOYEE", employee_id),
        ("APPLICATION", application.id, "EMPLOYEE", employee_id),
    }
    edge_ids = {edge.id for edge in edges}
    assert client.post("/api/people/employees", json=payload).status_code == 409
    assert event_count(db, journey.candidate.id) == before_events
    completed = client.post(
        f"/api/people/employees/{employee_id}/onboarding/complete", json={"checklist": {"reviewed": True}}
    )
    assert completed.status_code == 200, completed.text
    db.expire_all()
    assert event_count(db, journey.candidate.id) == before_events + (starting_status != "EMPLOYEE")
    assert len(ledger(db, "ONBOARDING_CASE")) == 3
    assert edge_ids <= {edge.id for edge in ledger(db, "ONBOARDING_CASE")}
    assert db.scalar(select(func.count(m.Employee.id))) == 1
    assert case.employee_id == employee_id and employee.status == "ACTIVE"


def test_activation_reuses_existing_canonical_employee_when_candidate_already_employee(client, db, journey):
    application, offer, case = accepted_offer(db, journey)
    employee = employee_bridge(db, journey, application, offer, case)
    approve(case)
    journey.candidate.candidate_status = "EMPLOYEE"
    db.commit()
    before_events = event_count(db, journey.candidate.id)
    employee_id = employee.id
    login_hr(client, journey)
    response = client.post(
        f"/api/people/employees/{employee_id}/onboarding/complete", json={"checklist": {"reviewed": True}}
    )
    assert response.status_code == 200, response.text
    db.expire_all()
    assert db.scalar(select(func.count(m.Employee.id))) == 1
    assert employee.id == employee_id and case.employee_id == employee_id
    assert employee.status == "ACTIVE" and case.status == "COMPLETED"
    assert event_count(db, journey.candidate.id) == before_events
    assert len(ledger(db, "ONBOARDING_CASE")) == 3
    assert any(
        edge.subject_id == employee_id and edge.relationship_type == "EMPLOYED_BY"
        for edge in ledger(db, "ONBOARDING_CASE")
    )


def test_employee_hook_never_substitutes_another_employee_for_same_candidate(db, journey):
    application, offer, case = accepted_offer(db, journey)
    canonical = employee_bridge(db, journey, application, offer, case)
    other = m.Employee(
        user_id=journey.candidate.id,
        organization_id=journey.organization.id,
        employee_number="NOT-THE-CASE-EMPLOYEE",
        source_application_id=application.id,
        source_offer_id=offer.id,
        status="ONBOARDING",
    )
    db.add(other)
    db.commit()
    before_events = event_count(db, journey.candidate.id)
    assert record_employee_relationships(db, other, journey.hr) == []
    assert ledger(db, "ONBOARDING_CASE") == []
    assert len(record_employee_relationships(db, canonical, journey.hr)) == 2
    db.commit()
    assert all(edge.target_id == canonical.id for edge in ledger(db, "ONBOARDING_CASE"))
    assert event_count(db, journey.candidate.id) == before_events


@pytest.mark.parametrize(
    "blocked", ["offer_not_accepted", "application_not_accepted", "create_unapproved", "activate_unapproved"]
)
def test_endpoint_hooks_preserve_accepted_offer_and_approval_checks(client, db, journey, blocked):
    application, offer, case = accepted_offer(db, journey)
    endpoint = f"/api/people/offers/{offer.id}/convert-to-employee"
    payload = {"user_id": journey.candidate.id, "employee_number": "BLOCKED"}
    if blocked == "offer_not_accepted":
        offer.status = "SENT"
    elif blocked == "application_not_accepted":
        application.status = "SUBMITTED"
    elif blocked == "create_unapproved":
        journey.candidate.organization_id = journey.organization.id
        case.status = "APPROVED"  # Status alone cannot substitute for accepted items.
        endpoint = "/api/people/employees"
    else:
        employee = employee_bridge(db, journey, application, offer, case)
        case.status = "APPROVED"
        endpoint = f"/api/people/employees/{employee.id}/onboarding/complete"
        payload = {"checklist": {"reviewed": True}}
    db.commit()
    before_events = event_count(db, journey.candidate.id)
    login_hr(client, journey)
    response = client.post(endpoint, json=payload)
    assert response.status_code == 409, response.text
    db.expire_all()
    assert ledger(db, "ONBOARDING_CASE") == []
    assert event_count(db, journey.candidate.id) == before_events
    if blocked == "activate_unapproved":
        assert employee.status == "ONBOARDING"
    else:
        assert db.scalar(select(func.count(m.Employee.id))) == 0


def test_generic_employee_activation_does_not_guess_an_accepted_offer_bridge(client, db, journey):
    accepted_offer(db, journey)  # Same candidate has an offer, but no canonical employee link.
    employee = m.Employee(
        user_id=journey.candidate.id,
        organization_id=journey.organization.id,
        employee_number="GENERIC-EMPLOYEE",
        status="ONBOARDING",
    )
    db.add(employee)
    journey.candidate.candidate_status = "EMPLOYEE"
    db.commit()
    before_events = event_count(db, journey.candidate.id)
    login_hr(client, journey)
    response = client.post(
        f"/api/people/employees/{employee.id}/onboarding/complete", json={"checklist": {"reviewed": True}}
    )
    assert response.status_code == 200, response.text
    assert ledger(db, "ONBOARDING_CASE") == []
    assert event_count(db, journey.candidate.id) == before_events


@pytest.mark.parametrize("endpoint_kind", ["convert", "create", "activate"])
def test_endpoint_failure_rolls_back_canonical_bridge_and_ledger(client, db, journey, monkeypatch, endpoint_kind):
    from backend.api import people

    application, offer, case = accepted_offer(db, journey)
    journey.candidate.candidate_status = "EMPLOYEE"
    journey.candidate.employee_status = "ACTIVE"
    payload = {"user_id": journey.candidate.id, "employee_number": "ROLLBACK-EMPLOYEE"}
    employee_id = None
    action = "offer.converted_to_employee"
    endpoint = f"/api/people/offers/{offer.id}/convert-to-employee"
    if endpoint_kind == "create":
        journey.candidate.organization_id = journey.organization.id
        approve(case)
        action, endpoint = "employee.created", "/api/people/employees"
    elif endpoint_kind == "activate":
        employee = employee_bridge(db, journey, application, offer, case)
        employee_id = employee.id
        approve(case)
        record_employee_relationships(db, employee, journey.hr)
        action, endpoint = "employee.onboarding.completed", f"/api/people/employees/{employee_id}/onboarding/complete"
        payload = {"checklist": {"reviewed": True}}
    db.commit()
    case_id, candidate_id = case.id, journey.candidate.id
    before_edges = {edge.id for edge in ledger(db)}
    before_events = event_count(db, candidate_id)
    before_grants = grants(db, journey.candidate)
    before_case_status = case.status
    login_hr(client, journey)
    original_audit = people.audit
    failures = []

    def fail_after_emission(session, actor_id, recorded_action, *args, **kwargs):
        if recorded_action == action:
            assert session.in_transaction()
            if session.bind.dialect.name == "sqlite":
                assert session.connection().connection.driver_connection.in_transaction is True
            assert len(ledger(session, "ONBOARDING_CASE")) == (3 if endpoint_kind == "activate" else 2)
            failures.append(recorded_action)
            raise RuntimeError("post-emission endpoint failure")
        return original_audit(session, actor_id, recorded_action, *args, **kwargs)

    monkeypatch.setattr(people, "audit", fail_after_emission)
    with pytest.raises(RuntimeError, match="post-emission endpoint failure"):
        client.post(endpoint, json=payload)
    assert failures == [action]
    with Session(db.get_bind()) as persisted:
        assert {edge.id for edge in ledger(persisted)} == before_edges
        assert event_count(persisted, candidate_id) == before_events
        candidate = persisted.get(m.User, candidate_id)
        assert candidate.candidate_status == "EMPLOYEE" and candidate.employee_status == "ACTIVE"
        assert grants(persisted, candidate) == before_grants
        saved_case = persisted.get(m.OnboardingCase, case_id)
        assert saved_case.status == before_case_status and saved_case.employee_id == employee_id
        assert saved_case.completed_at is None and saved_case.reviewed_by is None
        assert persisted.scalar(select(func.count(m.Employee.id))) == (1 if employee_id else 0)
        if employee_id:
            assert persisted.get(m.Employee, employee_id).status == "ONBOARDING"
    monkeypatch.setattr(people, "audit", original_audit)
    retried = client.post(endpoint, json=payload)
    assert retried.status_code == (200 if endpoint_kind == "activate" else 201), retried.text
    db.expire_all()
    assert db.scalar(select(func.count(m.Employee.id))) == 1
    assert event_count(db, candidate_id) == before_events
    if employee_id:
        assert retried.json()["id"] == employee_id


@pytest.mark.parametrize("status", ["ONBOARDING", "EMPLOYEE"])
def test_candidate_status_without_employee_does_not_invent_a_bridge(db, journey, status):
    application, offer, _case = accepted_offer(db, journey)
    before = grants(db, journey.candidate)
    lifecycle(db, journey, application, offer, status, metadata={"employee_id": "untrusted-metadata-is-not-a-link"})
    db.commit()
    assert ledger(db, "ONBOARDING_CASE") == []
    assert db.scalar(select(func.count(m.Employee.id))) == 0
    assert grants(db, journey.candidate) == before


@pytest.mark.parametrize(
    "mismatch",
    ["employee_user", "employee_org", "employee_application", "employee_offer", "case_candidate", "case_org"],
)
def test_employee_bridge_requires_consistent_canonical_identity_and_scope(db, journey, mismatch):
    application, offer, case = accepted_offer(db, journey)
    employee = employee_bridge(db, journey, application, offer, case)
    if mismatch == "employee_user":
        employee.user_id = journey.hr.id
    elif mismatch == "employee_org":
        employee.organization_id = journey.other_org.id
    elif mismatch == "employee_application":
        employee.source_application_id = None
    elif mismatch == "employee_offer":
        employee.source_offer_id = None
    elif mismatch == "case_candidate":
        case.candidate_user_id = journey.hr.id
    else:
        case.organization_id = journey.other_org.id
    db.commit()
    lifecycle(db, journey, application, offer, "ONBOARDING")
    db.commit()
    assert ledger(db, "ONBOARDING_CASE") == []
    assert db.scalar(select(func.count(m.Employee.id))) == 1


@pytest.mark.parametrize("missing", ["activation", "approval", "hr_actor", "actor_scope"])
def test_employment_requires_actual_activation_approval_and_hr_actor(db, journey, missing):
    application, offer, case = accepted_offer(db, journey)
    employee = employee_bridge(db, journey, application, offer, case)
    employee.status = "ACTIVE"
    approve(case)
    actor_id = journey.hr.id
    if missing == "activation":
        employee.status = "ONBOARDING"
    elif missing == "approval":
        case.item_status = {item: "UNDER_REVIEW" for item in case.required_items}
    elif missing == "hr_actor":
        actor_id = journey.candidate.id
    else:
        journey.hr.organization_id = journey.other_org.id
    db.commit()
    lifecycle(db, journey, application, offer, "EMPLOYEE", actor_id=actor_id)
    db.commit()
    assert ledger(db, "ONBOARDING_CASE") == []


@pytest.mark.parametrize("phase", ["conversion", "activation"])
def test_onboarding_state_and_relationships_share_outer_transaction(db, journey, phase):
    application, offer, case = accepted_offer(db, journey)
    employee = employee_bridge(db, journey, application, offer, case)
    lifecycle(db, journey, application, offer, "ONBOARDING")
    employee_id = employee.id
    if phase == "activation":
        db.commit()
        employee.status = "ACTIVE"
        approve(case)
        lifecycle(db, journey, application, offer, "EMPLOYEE")
        assert len(ledger(db)) == 4
    else:
        assert len(ledger(db)) == 3
    db.rollback()
    db.expire_all()
    if phase == "conversion":
        assert db.get(m.Employee, employee_id) is None
        assert case.employee_id is None
        assert journey.candidate.candidate_status == "OFFER_ACCEPTED"
        assert len(ledger(db)) == 1
    else:
        assert db.get(m.Employee, employee_id).status == "ONBOARDING"
        assert case.status == "IN_PROGRESS"
        assert journey.candidate.candidate_status == "ONBOARDING"
        assert len(ledger(db)) == 3
    assert (
        db.scalar(
            select(func.count(m.CandidateLifecycleEvent.id)).where(m.CandidateLifecycleEvent.status == "EMPLOYEE")
        )
        == 0
    )


def test_partial_onboarding_emission_failure_rolls_back_employee_and_edges(db, journey, monkeypatch):
    from backend import lifecycle_relationships

    application, offer, case = accepted_offer(db, journey)
    original = lifecycle_relationships._record
    emitted = []

    def fail_after_first(*args, **kwargs):
        if emitted:
            raise RuntimeError("second edge failed")
        edge = original(*args, **kwargs)
        emitted.append(edge.id)
        return edge

    monkeypatch.setattr(lifecycle_relationships, "_record", fail_after_first)
    employee = employee_bridge(db, journey, application, offer, case)
    employee_id = employee.id
    with pytest.raises(RuntimeError, match="second edge failed"):
        lifecycle(db, journey, application, offer, "ONBOARDING")
    assert emitted
    db.rollback()
    assert db.get(m.Employee, employee_id) is None
    assert case.employee_id is None
    assert len(ledger(db)) == 1


def test_lifecycle_ledger_never_grants_agency_consent_or_visibility(db, journey):
    recruiter = m.User(
        email="ledger-recruiter@example.com", name="Recruiter", password_hash="unused", account_type="agency"
    )
    db.add(recruiter)
    db.flush()
    agency = m.Agency(owner_user_id=recruiter.id, name="Agency", status="VERIFIED")
    db.add(agency)
    db.flush()
    db.add(m.AgencyMember(agency_id=agency.id, user_id=recruiter.id, role="RECRUITER"))
    journey.job.agency_id = agency.id
    db.commit()
    application, offer, case = accepted_offer(db, journey)
    consent = m.CandidateShareConsent(
        candidate_user_id=journey.candidate.id,
        application_id=application.id,
        job_id=journey.job.id,
        target_type="AGENCY",
        target_id=agency.id,
        agency_id=agency.id,
        status="REVOKED",
    )
    db.add(consent)
    application.source_type = "AGENCY"
    application.candidate_consent = "REVOKED"
    employee_bridge(db, journey, application, offer, case)
    db.commit()
    before = grants(db, journey.candidate)
    lifecycle(db, journey, application, offer, "ONBOARDING")
    db.commit()
    assert len(ledger(db)) == 3
    assert all(row.agency_id is None and row.consent_id is None for row in ledger(db))
    assert not any(can_access_relationship(db, row, recruiter) for row in ledger(db))
    assert consent.status == "REVOKED" and application.candidate_consent == "REVOKED"
    assert grants(db, journey.candidate) == before


def test_conversion_keeps_upstream_permission_and_organization_gates(client, db, journey):
    application, offer, _case = accepted_offer(db, journey)
    endpoint = f"/api/people/offers/{offer.id}/convert-to-employee"
    payload = {"user_id": journey.candidate.id, "employee_number": "DENIED"}
    assert client.post(endpoint, json=payload).status_code == 403
    journey.hr.organization_id = journey.other_org.id
    db.commit()
    login_hr(client, journey)
    assert client.post(endpoint, json=payload).status_code == 404
    assert db.scalar(select(func.count(m.Employee.id))) == 0
    assert ledger(db, "ONBOARDING_CASE") == []


def test_managed_service_incident_lifecycle_is_tenant_scoped(db, journey):
    from backend.api.managed_services import create_engagement, create_incident, transition_incident
    from backend.schemas import ManagedIncidentInput, ManagedIncidentTransitionInput, ManagedServiceInput

    engagement = create_engagement(ManagedServiceInput(name="Platform support", service_type="APPLICATION_SUPPORT"), user=journey.hr, db=db)
    incident = create_incident(ManagedIncidentInput(engagement_id=engagement["id"], title="API latency", severity="HIGH"), user=journey.hr, db=db)
    assert incident["status"] == "OPEN"
    resolved = transition_incident(incident["id"], ManagedIncidentTransitionInput(status="IN_PROGRESS"), user=journey.hr, db=db)
    assert resolved["status"] == "IN_PROGRESS"
    resolved = transition_incident(incident["id"], ManagedIncidentTransitionInput(status="RESOLVED"), user=journey.hr, db=db)
    assert resolved["status"] == "RESOLVED"
    assert resolved["resolved_at"] is not None


def test_tenant_integration_credentials_are_encrypted_and_redacted(db, journey):
    from backend.api.integrations import configure
    from backend.schemas import IntegrationConnectionInput
    from backend.security import decrypt

    result = configure(IntegrationConnectionInput(provider="zoho", credentials={"client_secret": "do-not-project"}), user=journey.hr, db=db)
    assert "client_secret" not in result
    connection = db.get(m.OrganizationIntegrationConnection, result["id"])
    assert connection.encrypted_secret != "do-not-project"
    assert b"do-not-project" in decrypt(connection.encrypted_secret)


def test_patient_support_requires_consent_and_preserves_case_boundaries(db, journey):
    from fastapi import HTTPException

    from backend.api.patient_support import create_case, transition
    from backend.schemas import PatientSupportCaseInput, PatientSupportTransitionInput

    with pytest.raises(HTTPException, match="consent"):
        create_case(PatientSupportCaseInput(patient_reference="PT-001", service_type="CARE_COORDINATION", consent_recorded=False), user=journey.hr, db=db)
    case = create_case(PatientSupportCaseInput(patient_reference="PT-001", service_type="CARE_COORDINATION", consent_recorded=True), user=journey.hr, db=db)
    assert case["patient_reference"] == "PT-001" and case["consent_recorded"] is True
    case = transition(case["id"], PatientSupportTransitionInput(status="IN_PROGRESS"), user=journey.hr, db=db)
    assert case["status"] == "IN_PROGRESS"
