from backend import models as m
from backend.rbac import assign_role_to_user


def _make_admin(client, user, db):
    assign_role_to_user(db, user["id"], "admin", is_primary=True)
    db.commit()


def test_admin_can_filter_update_and_record_lead_activity(client, user, db):
    _make_admin(client, user, db)
    created = client.post(
        "/api/public/marketing-leads",
        json={
            "email": "crm@example.com",
            "name": "CRM Contact",
            "company_name": "Example Labs",
            "lead_type": "COMPANY",
            "interested_in": "Company hiring",
            "message": "We need a hiring and HR rollout.",
            "consent": True,
        },
    )
    assert created.status_code == 201
    lead_id = created.json()["id"]

    listing = client.get("/api/admin/leads?lead_type=COMPANY&search=Example")
    assert listing.status_code == 200
    assert listing.json()["total"] == 1
    assert listing.json()["items"][0]["status"] == "NEW"

    updated = client.patch(
        f"/api/admin/leads/{lead_id}",
        json={"status": "QUALIFIED", "note": "Qualified for a discovery call."},
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "QUALIFIED"

    activity = client.post(
        f"/api/admin/leads/{lead_id}/activities",
        json={"activity_type": "CALL", "note": "Discovery call completed."},
    )
    assert activity.status_code == 201
    detail = client.get(f"/api/admin/leads/{lead_id}")
    assert detail.status_code == 200
    assert {row["activity_type"] for row in detail.json()["activities"]} >= {"STATUS_CHANGE", "NOTE", "CALL"}
    assert detail.json()["last_contacted_at"] is not None


def test_non_admin_cannot_read_leads(client, user):
    assert client.get("/api/admin/leads").status_code == 403


def test_lead_won_requires_conversion_reference(client, user, db):
    _make_admin(client, user, db)
    response = client.post(
        "/api/public/marketing-leads",
        json={"email": "won@example.com", "lead_type": "HR", "consent": True},
    )
    lead_id = response.json()["id"]
    won = client.patch(f"/api/admin/leads/{lead_id}", json={"status": "WON"})
    assert won.status_code == 422


def test_lead_model_is_present_in_schema(db):
    assert db.get(m.MarketingLead, "missing") is None
