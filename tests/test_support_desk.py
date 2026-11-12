from http.cookies import SimpleCookie

import pytest
from fastapi import Response
from sqlalchemy import func, select

from backend import models as m
from backend.rbac import assign_role_to_user, remove_role_from_user, set_admin_scope
from backend.security import make_session
from backend.support.models import SupportReply, SupportTicket

OWN = "/api/support/tickets"
ADMIN = "/api/support/admin/tickets"


def login(client, db, actor):
    response = Response()
    session = make_session(db, actor, response)
    db.commit()
    cookie = SimpleCookie(response.headers["set-cookie"])
    client.cookies.clear()
    client.cookies.set("jobagent_session", cookie["jobagent_session"].value)
    client.headers["X-CSRF-Token"] = session.csrf


@pytest.fixture
def actors(client, db):
    organizations = [m.Organization(name=name, normalized_name=name) for name in ["alpha", "beta"]]
    db.add_all(organizations)
    db.flush()
    result = {"org_a": organizations[0], "org_b": organizations[1]}
    for name, role, org in [
        ("candidate", "candidate", None),
        ("other", "candidate", None),
        ("employee", "employee", organizations[0]),
        ("colleague", "employee", organizations[0]),
        ("foreign_employee", "employee", organizations[1]),
        ("support", "support_admin", None),
        ("admin_a", "support_admin", organizations[0]),
        ("admin_b", "support_admin", organizations[1]),
        ("billing", "billing_admin", organizations[0]),
        ("super", "super_admin", None),
    ]:
        actor = m.User(
            name=name,
            email=f"{name}@example.com",
            password_hash="unused",
            account_type="candidate",
            organization_id=org.id if org else None,
        )
        db.add(actor)
        db.flush()
        assign_role_to_user(db, actor.id, role, is_primary=True)
        if role == "employee":
            db.add(m.Employee(user_id=actor.id, organization_id=org.id, employee_number=name, status="ACTIVE"))
        result[name] = actor
    db.commit()
    return result


def create(client, subject="Unable to save profile", **values):
    response = client.post(OWN, json={"subject": subject, "description": "Steps and private details", **values})
    assert response.status_code == 201, response.text
    return response.json()


def act(client, ticket, action, **values):
    return client.post(f"{ADMIN}/{ticket['id']}/{action}", json={"expected_version": ticket["version"], **values})


def test_personal_candidate_creation_owner_isolation_and_reply(client, db, actors):
    login(client, db, actors["candidate"])
    ticket = create(client, subject="  Profile help  ")
    assert ticket["subject"] == "Profile help" and ticket["status"] == "OPEN"
    assert db.get(SupportTicket, ticket["id"]).organization_id is None
    assert "requester_id" not in ticket and "organization_id" not in ticket
    assert client.get(OWN).json()["total"] == 1
    reply = client.post(f"{OWN}/{ticket['id']}/replies", json={"expected_version": 1, "body": " More detail "})
    assert reply.status_code == 201 and reply.json()["version"] == 2
    row = client.get(f"{OWN}/{ticket['id']}/replies").json()["items"][0]
    assert row["body"] == "More detail" and row["author_kind"] == "REQUESTER"
    assert "author_id" not in row
    login(client, db, actors["other"])
    assert client.get(OWN).json()["total"] == 0
    for suffix in ["", "/replies"]:
        assert client.get(f"{OWN}/{ticket['id']}{suffix}").status_code == 404
    assert (
        client.post(f"{OWN}/{ticket['id']}/replies", json={"expected_version": 2, "body": "intrusion"}).status_code
        == 404
    )
    assert client.get(ADMIN).status_code == 403


def test_employee_tenant_and_peer_isolation_all_admin_surfaces(client, db, actors):
    login(client, db, actors["employee"])
    ticket = create(client, category="EMPLOYMENT", priority="HIGH")
    assert db.get(SupportTicket, ticket["id"]).organization_id == actors["org_a"].id
    for name in ["colleague", "foreign_employee"]:
        login(client, db, actors[name])
        assert client.get(OWN).json()["total"] == 0
        assert client.get(f"{OWN}/{ticket['id']}").status_code == 404
    for name in ["admin_b", "support"]:
        login(client, db, actors[name])
        assert client.get(ADMIN).json()["total"] == 0
        for suffix in ["", "/replies", "/assignees", "/history"]:
            assert client.get(f"{ADMIN}/{ticket['id']}{suffix}").status_code == 404
        for action, data in [
            ("replies", {"body": "intrusion"}),
            ("assignment", {"assigned_to_id": None}),
            ("status", {"status": "RESOLVED", "reason": "intrusion"}),
        ]:
            assert act(client, ticket, action, **data).status_code == 404
    login(client, db, actors["admin_a"])
    assert client.get(ADMIN).json()["total"] == 1
    assert client.get(f"{ADMIN}/{ticket['id']}").json()["organization_id"] == actors["org_a"].id
    assert act(client, ticket, "replies", body="We are checking").status_code == 201
    # Domain permissions remain distinct even inside the same organization.
    login(client, db, actors["billing"])
    assert client.get(ADMIN).status_code == 403


def test_assignment_status_lifecycle_and_projected_audit(client, db, actors):
    login(client, db, actors["candidate"])
    ticket = create(client)
    login(client, db, actors["support"])
    eligible = client.get(f"{ADMIN}/{ticket['id']}/assignees").json()
    assert {row["id"] for row in eligible} == {actors["support"].id, actors["super"].id}
    for name in ["candidate", "admin_a", "billing"]:
        assert act(client, ticket, "assignment", assigned_to_id=actors[name].id).status_code == 422
    ticket = act(client, ticket, "assignment", assigned_to_id=actors["support"].id).json()
    assert ticket["assigned_to_name"] == "support"
    assert act(client, ticket, "status", status="CLOSED", reason="Skipped resolution").status_code == 409
    ticket = act(client, ticket, "status", status="IN_PROGRESS", reason="Investigating issue").json()
    ticket = act(client, ticket, "status", status="WAITING_ON_REQUESTER", reason="Need reproduction steps").json()
    login(client, db, actors["candidate"])
    response = client.post(
        f"{OWN}/{ticket['id']}/replies", json={"expected_version": ticket["version"], "body": "Private reproduction"}
    )
    assert response.status_code == 201
    ticket = response.json()
    assert ticket["status"] == "IN_PROGRESS"
    login(client, db, actors["support"])
    ticket = act(client, ticket, "status", status="RESOLVED", reason="Confirmed fix").json()
    assert not ticket["can_reply"]
    assert act(client, ticket, "replies", body="Late reply").status_code == 409
    ticket = act(client, ticket, "status", status="CLOSED", reason="Completed support").json()
    assert act(client, ticket, "assignment", assigned_to_id=None).status_code == 409
    ticket = act(client, ticket, "status", status="OPEN", reason="Issue recurred").json()
    ticket = act(client, ticket, "assignment", assigned_to_id=None).json()
    assert ticket["assigned_to_id"] is None
    result = client.get(f"{ADMIN}/{ticket['id']}/history?page_size=2").json()
    assert result["total"] == 9 and len(result["items"]) == 2
    assert result["items"][0]["action"] == "support.assigned"
    assert result["items"][1]["reason"] == "Issue recurred"
    assert not {"event_hash", "previous_hash", "detail", "ip_address"} & result["items"][0].keys()
    events = db.scalars(select(m.Audit).where(m.Audit.target_id == ticket["id"])).all()
    assert len(events) == 9 and all(event.event_hash for event in events)
    assert "Private reproduction" not in str([event.detail for event in events])


def test_stale_mutation_does_not_duplicate_reply_or_overwrite_status(client, db, actors):
    login(client, db, actors["candidate"])
    ticket = create(client)
    payload = {"expected_version": 1, "body": "Reply once"}
    assert client.post(f"{OWN}/{ticket['id']}/replies", json=payload).status_code == 201
    assert client.post(f"{OWN}/{ticket['id']}/replies", json=payload).status_code == 409
    login(client, db, actors["support"])
    assert act(client, ticket, "status", status="RESOLVED", reason="Stale action").status_code == 409
    assert act(client, ticket, "assignment", assigned_to_id=actors["support"].id).status_code == 409
    assert db.scalar(select(func.count()).select_from(SupportReply)) == 1
    db.expire_all()
    assert db.get(SupportTicket, ticket["id"]).status == "OPEN"
    assert db.scalar(select(func.count()).select_from(m.Audit).where(m.Audit.target_id == ticket["id"])) == 2


@pytest.mark.parametrize(
    "extra",
    [
        {"organization_id": "foreign"},
        {"agency_id": "foreign"},
        {"requester_id": "other"},
        {"assigned_to_id": "admin"},
        {"status": "CLOSED"},
        {"priority": "URGENT"},
        {"category": "UNKNOWN"},
        {"subject": "   "},
        {"description": "\n\t"},
        {"subject": "x" * 161},
        {"description": "x" * 10001},
    ],
)
def test_creation_validation_rejects_spoofing_and_invalid_content(client, user, db, extra):
    response = client.post(OWN, json={"subject": "Help needed", "description": "Details", **extra})
    assert response.status_code == 422
    assert db.scalar(select(func.count()).select_from(SupportTicket)) == 0


def test_mutation_validation_and_self_service_cannot_manage(client, db, actors):
    login(client, db, actors["candidate"])
    ticket = create(client)
    for data in [
        {"body": "  ", "expected_version": 1},
        {"body": "hello"},
        {"body": "hello", "expected_version": True},
        {"body": "Internal note", "expected_version": 1, "internal": True},
        {"body": "hello", "expected_version": 1, "author_id": "other"},
    ]:
        assert client.post(f"{OWN}/{ticket['id']}/replies", json=data).status_code == 422
    assert act(client, ticket, "status", status="RESOLVED", reason="Unauthorized").status_code == 403
    assert act(client, ticket, "assignment", assigned_to_id=None).status_code == 403
    assert client.get(f"{ADMIN}/{ticket['id']}/history").status_code == 403
    login(client, db, actors["support"])
    for data in [
        {"status": "RESOLVED", "reason": " "},
        {"status": "UNKNOWN", "reason": "Invalid"},
        {"status": "RESOLVED", "reason": "Valid", "organization_id": "spoof"},
    ]:
        assert act(client, ticket, "status", **data).status_code == 422


def test_explicit_role_scope_and_legacy_admin_scope_cannot_bleed(client, db, actors):
    tickets = {}
    for name in ["candidate", "employee", "foreign_employee"]:
        login(client, db, actors[name])
        tickets[name] = create(client)
    actor = actors["support"]
    remove_role_from_user(db, actor.id, "support_admin")
    assign_role_to_user(db, actor.id, "support_admin", "organization", actors["org_b"].id, is_primary=True)
    # An unrelated role and legacy admin grant must not broaden the scoped support permission.
    assign_role_to_user(db, actor.id, "billing_admin")
    set_admin_scope(db, actor.id, "organization", actors["org_a"].id)
    db.commit()
    login(client, db, actor)
    assert [row["id"] for row in client.get(ADMIN).json()["items"]] == [tickets["foreign_employee"]["id"]]
    remove_role_from_user(db, actor.id, "support_admin")
    assign_role_to_user(db, actor.id, "support_admin", is_primary=True)
    db.commit()
    assert [row["id"] for row in client.get(ADMIN).json()["items"]] == [tickets["employee"]["id"]]


def test_revoked_or_inactive_assignee_has_no_sticky_access(client, db, actors):
    login(client, db, actors["employee"])
    ticket = create(client)
    login(client, db, actors["super"])
    ticket = act(client, ticket, "assignment", assigned_to_id=actors["admin_a"].id).json()
    actors["admin_a"].organization_id = actors["org_b"].id
    db.commit()
    assert actors["admin_a"].id not in {row["id"] for row in client.get(f"{ADMIN}/{ticket['id']}/assignees").json()}
    assert act(client, ticket, "assignment", assigned_to_id=actors["admin_a"].id).status_code == 422
    login(client, db, actors["admin_a"])
    assert client.get(f"{ADMIN}/{ticket['id']}").status_code == 404
    login(client, db, actors["super"])
    actors["support"].active = False
    db.commit()
    assert act(client, ticket, "assignment", assigned_to_id=actors["support"].id).status_code == 422


def test_employee_link_required_and_ticket_tenant_does_not_follow_transfer(client, db, actors):
    actor = actors["employee"]
    login(client, db, actor)
    ticket = create(client)
    actor.organization_id = actors["org_b"].id
    employee = db.scalar(select(m.Employee).where(m.Employee.user_id == actor.id))
    employee.organization_id = actors["org_b"].id
    db.commit()
    assert client.get(f"{OWN}/{ticket['id']}").status_code == 404
    assert db.get(SupportTicket, ticket["id"]).organization_id == actors["org_a"].id
    employee.status = "EXITED"
    db.commit()
    assert client.post(OWN, json={"subject": "New help", "description": "Details"}).status_code == 403


def test_auth_csrf_filter_and_pagination(client, db, actors):
    assert client.get(OWN).status_code == 401
    login(client, db, actors["candidate"])
    del client.headers["X-CSRF-Token"]
    assert client.post(OWN, json={"subject": "Help", "description": "Details"}).status_code == 403
    login(client, db, actors["candidate"])
    for index in range(3):
        create(client, subject=f"Ticket {index}")
    page1 = client.get(OWN + "?page_size=2").json()
    page2 = client.get(OWN + "?page_size=2&page=2").json()
    assert page1["total"] == 3 and len(page2["items"]) == 1
    assert not {row["id"] for row in page1["items"]} & {row["id"] for row in page2["items"]}
    assert client.get(OWN + "?status=CLOSED").json()["total"] == 0
    for query in ["?status=INVALID", "?page=0", "?page_size=101"]:
        assert client.get(OWN + query).status_code == 422


def test_audit_failure_rolls_back_reply_and_version(client, db, actors, monkeypatch):
    login(client, db, actors["candidate"])
    ticket = create(client)

    def fail(*args, **kwargs):
        raise RuntimeError("Audit unavailable")

    monkeypatch.setattr("backend.api.support.audit", fail)
    with pytest.raises(RuntimeError, match="Audit unavailable"):
        client.post(f"{OWN}/{ticket['id']}/replies", json={"body": "Rollback", "expected_version": 1})
    db.expire_all()
    assert db.get(SupportTicket, ticket["id"]).version == 1
    assert db.scalar(select(func.count()).select_from(SupportReply)) == 0


def test_agency_scope_is_derived_and_never_shared_with_other_tenants(client, db, actors):
    agencies = []
    requesters = []
    for index in range(2):
        owner = m.User(
            name=f"Agency owner {index}",
            email=f"agency{index}@example.com",
            password_hash="unused",
            account_type="agency",
        )
        db.add(owner)
        db.flush()
        agency = m.Agency(owner_user_id=owner.id, name=f"Agency {index}", status="VERIFIED")
        db.add(agency)
        db.flush()
        db.add(m.AgencyMember(agency_id=agency.id, user_id=owner.id, role="OWNER", active=True))
        assign_role_to_user(db, owner.id, "agency_admin", is_primary=True)
        agencies.append(agency)
        requesters.append(owner)
    db.commit()
    login(client, db, requesters[0])
    ticket = create(client)
    stored = db.get(SupportTicket, ticket["id"])
    assert stored.agency_id == agencies[0].id and stored.organization_id is None
    # An agency admin's own membership grants only that agency, including assignment eligibility.
    assert client.get(f"{ADMIN}/{ticket['id']}").status_code == 200
    assert act(client, ticket, "assignment", assigned_to_id=requesters[1].id).status_code == 422
    for other in [requesters[1], actors["support"], actors["admin_a"], actors["candidate"]]:
        login(client, db, other)
        assert client.get(f"{OWN}/{ticket['id']}").status_code == 404
        for suffix in ["", "/replies", "/assignees", "/history"]:
            assert client.get(f"{ADMIN}/{ticket['id']}{suffix}").status_code in {403, 404}
    operator = actors["support"]
    remove_role_from_user(db, operator.id, "support_admin")
    assign_role_to_user(db, operator.id, "support_admin", "agency", agencies[0].id, is_primary=True)
    db.commit()
    login(client, db, operator)
    assert [row["id"] for row in client.get(ADMIN).json()["items"]] == [ticket["id"]]
    ticket = act(client, ticket, "assignment", assigned_to_id=operator.id).json()
    ticket = act(client, ticket, "status", status="IN_PROGRESS", reason="Admin-only diagnostic note").json()
    assert act(client, ticket, "replies", body="Public response").status_code == 201
    events = client.get(f"{ADMIN}/{ticket['id']}/history").json()["items"]
    assert any(event["reason"] == "Admin-only diagnostic note" for event in events)
    audit = db.scalar(select(m.Audit).where(m.Audit.target_id == ticket["id"], m.Audit.action == "support.created"))
    assert audit.agency_id == agencies[0].id
    login(client, db, requesters[0])
    own_detail = client.get(f"{OWN}/{ticket['id']}")
    own_replies = client.get(f"{OWN}/{ticket['id']}/replies")
    assert "Admin-only diagnostic" not in own_detail.text + own_replies.text
    assert own_replies.json()["items"][0]["body"] == "Public response"
    # A suspended agency cannot fall back to personal scope, even for its owner.
    membership = db.scalar(select(m.AgencyMember).where(m.AgencyMember.user_id == requesters[0].id))
    membership.active = False
    agencies[0].status = "SUSPENDED"
    db.commit()
    assert client.post(OWN, json={"subject": "After revoke", "description": "Details"}).status_code == 403


def test_personal_user_scope_is_exact(client, db, actors):
    tickets = []
    for name in ["candidate", "other"]:
        login(client, db, actors[name])
        tickets.append(create(client))
    actor = actors["support"]
    remove_role_from_user(db, actor.id, "support_admin")
    assign_role_to_user(db, actor.id, "support_admin", "user", actors["candidate"].id, is_primary=True)
    db.commit()
    login(client, db, actor)
    assert [row["id"] for row in client.get(ADMIN).json()["items"]] == [tickets[0]["id"]]
    assert client.get(f"{ADMIN}/{tickets[1]['id']}").status_code == 404


def test_agency_owner_without_membership_and_membership_precedence(client, db, actors):
    owner = actors["other"]
    owner.account_type = "agency"
    owner.organization_id = actors["org_a"].id  # agency-first, as in catalogue/billing
    agency = m.Agency(owner_user_id=owner.id, name="Owned agency", status="ACTIVE")
    foreign = m.Agency(owner_user_id=actors["candidate"].id, name="Other agency", status="VERIFIED")
    db.add_all([agency, foreign])
    db.flush()
    assign_role_to_user(db, owner.id, "agency_user", is_primary=True)
    db.commit()
    role_count = db.scalar(select(func.count()).select_from(m.UserRole))
    login(client, db, owner)
    ticket = create(client)
    assert db.get(SupportTicket, ticket["id"]).agency_id == agency.id
    assert db.get(SupportTicket, ticket["id"]).organization_id is None
    assert client.get(f"{OWN}/{ticket['id']}").status_code == 200
    assert (
        client.post(f"{OWN}/{ticket['id']}/replies", json={"body": "Owner reply", "expected_version": 1}).status_code
        == 201
    )
    assert client.get(ADMIN).status_code == 403  # ownership is not a support-admin grant
    assert db.scalar(select(func.count()).select_from(m.AgencyMember)) == 0
    assert db.scalar(select(func.count()).select_from(m.UserRole)) == role_count
    assert (
        client.post(
            OWN, json={"subject": "Spoof agency", "description": "Details", "agency_id": foreign.id}
        ).status_code
        == 422
    )
    other_ticket = SupportTicket(
        requester_id=actors["candidate"].id,
        agency_id=foreign.id,
        subject="Other agency help",
        description="Private agency details",
    )
    organization_ticket = SupportTicket(
        requester_id=actors["employee"].id,
        organization_id=actors["org_a"].id,
        subject="Organization help",
        description="Private organization details",
    )
    db.add_all([other_ticket, organization_ticket])
    assign_role_to_user(db, owner.id, "agency_admin", is_primary=True)
    db.commit()
    assert client.get(f"{OWN}/{other_ticket.id}").status_code == 404
    assert client.get(f"{ADMIN}/{other_ticket.id}").status_code == 404
    assert client.get(f"{ADMIN}/{organization_ticket.id}").status_code == 404
    assert [row["id"] for row in client.get(ADMIN).json()["items"]] == [ticket["id"]]
    db.add(m.AgencyMember(user_id=owner.id, agency_id=foreign.id, role="RECRUITER", active=True))
    db.commit()
    membership_ticket = create(client)
    assert db.get(SupportTicket, membership_ticket["id"]).agency_id == foreign.id
    assert client.get(f"{OWN}/{ticket['id']}").status_code == 404
    db.add(m.AgencyMember(user_id=owner.id, agency_id=agency.id, role="OWNER", active=True))
    db.commit()
    assert client.post(OWN, json={"subject": "Ambiguous agency", "description": "Details"}).status_code == 403
    # An ambiguous agency operator cannot fall through to the personal-candidate queue.
    owner.organization_id = None
    assign_role_to_user(db, owner.id, "support_admin")
    personal = SupportTicket(requester_id=actors["candidate"].id, subject="Personal help", description="Private")
    db.add(personal)
    db.commit()
    assert client.get(ADMIN).json()["total"] == 0


def test_legacy_agency_admin_scope_authorizes_only_its_agency(client, db, actors):
    agency = m.Agency(owner_user_id=actors["other"].id, name="Scoped agency", status="VERIFIED")
    db.add(agency)
    db.flush()
    agency_ticket = SupportTicket(
        requester_id=actors["other"].id, agency_id=agency.id, subject="Agency help", description="Details"
    )
    personal = SupportTicket(requester_id=actors["candidate"].id, subject="Personal help", description="Details")
    db.add_all([agency_ticket, personal])
    set_admin_scope(db, actors["support"].id, "agency", agency.id)
    db.commit()
    login(client, db, actors["support"])
    assert [row["id"] for row in client.get(ADMIN).json()["items"]] == [agency_ticket.id]
    assert client.get(f"{ADMIN}/{personal.id}").status_code == 404
    ticket = client.get(f"{ADMIN}/{agency_ticket.id}").json()
    assert act(client, ticket, "assignment", assigned_to_id=actors["support"].id).status_code == 200
