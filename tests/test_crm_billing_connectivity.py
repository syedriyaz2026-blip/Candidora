from datetime import timedelta

from backend import models as m
from backend.rbac import assign_role_to_user


def test_crm_can_clear_assignment_and_follow_up_without_losing_history(client, user, db):
    assign_role_to_user(db, user["id"], "admin", is_primary=True)
    lead = m.MarketingLead(email="followup@example.com", lead_type="COMPANY", consent=True)
    db.add(lead)
    db.commit()
    response = client.patch(
        f"/api/admin/leads/{lead.id}",
        json={
            "assigned_to_user_id": user["id"],
            "next_follow_up_at": "2027-01-01T10:00:00Z",
            "note": "Discovery scheduled",
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["assigned_to_user_id"] == user["id"]
    cleared = client.patch(f"/api/admin/leads/{lead.id}", json={"assigned_to_user_id": None, "next_follow_up_at": None})
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["assigned_to_user_id"] is None
    assert cleared.json()["next_follow_up_at"] is None
    assert any(
        row["note"] == "Discovery scheduled" for row in client.get(f"/api/admin/leads/{lead.id}").json()["activities"]
    )


def test_crm_won_requires_real_conversion_entity(client, user, db):
    assign_role_to_user(db, user["id"], "admin", is_primary=True)
    lead = m.MarketingLead(email="converted@example.com", lead_type="CANDIDATE", consent=True)
    db.add(lead)
    db.commit()
    path = f"/api/admin/leads/{lead.id}"
    assert (
        client.patch(
            path, json={"status": "WON", "converted_entity_type": "USER", "converted_entity_id": "missing"}
        ).status_code
        == 422
    )
    db.refresh(lead)
    assert lead.status == "NEW"
    response = client.patch(
        path, json={"status": "WON", "converted_entity_type": "USER", "converted_entity_id": user["id"]}
    )
    assert response.status_code == 200, response.text
    assert response.json()["converted_entity_id"] == user["id"]


def test_employee_cannot_read_organization_invoices_or_manage_renewal(client, user, db):
    actor = db.get(m.User, user["id"])
    org = m.Organization(name="Invoice scope", normalized_name="invoice-scope", status="APPROVED")
    db.add(org)
    db.flush()
    actor.organization_id = org.id
    assign_role_to_user(db, actor.id, "employee", is_primary=True)
    plan = m.SubscriptionPlan(
        name="invoice_scope", display_name="Invoice scope", target_entity_type="organization", price_monthly=0
    )
    db.add(plan)
    db.flush()
    now = m.utcnow()
    subscription = m.Subscription(
        subscriber_type="organization",
        subscriber_id=org.id,
        plan_id=plan.id,
        status="ACTIVE",
        current_period_start=now,
        current_period_end=now + timedelta(days=30),
    )
    db.add(subscription)
    db.flush()
    invoice = m.Invoice(
        subscription_id=subscription.id,
        subscriber_type="organization",
        subscriber_id=org.id,
        invoice_number="SCOPE-1",
        status="SENT",
        amount=100,
        total_amount=100,
        issue_date=now,
        due_date=now + timedelta(days=7),
        period_start=now,
        period_end=now + timedelta(days=30),
    )
    db.add(invoice)
    db.commit()
    assert client.get("/api/billing/subscription").json()["can_manage"] is False
    assert client.get("/api/billing/invoices").status_code == 403
    assert client.get(f"/api/billing/invoices/{invoice.id}").status_code == 403
    assert client.post("/api/billing/subscription/cancel", json={"immediate": False}).status_code == 403
    db.refresh(subscription)
    assert subscription.status == "ACTIVE"
    assign_role_to_user(db, actor.id, "company_admin", is_primary=True)
    db.commit()
    assert client.get("/api/billing/subscription").json()["can_manage"] is True
    assert client.get("/api/billing/invoices").json()["total"] == 1
    assert client.get(f"/api/billing/invoices/{invoice.id}").status_code == 200
    db.add_all(
        [
            m.UsageRecord(
                subscription_id=subscription.id,
                subscriber_type="organization",
                subscriber_id=org.id,
                metric="jobs",
                period=now.strftime("%Y-%m"),
                used=2,
                limit=10,
            ),
            m.UsageRecord(
                subscription_id=subscription.id,
                subscriber_type="organization",
                subscriber_id=org.id,
                metric="jobs",
                period="2000-01",
                used=99,
                limit=100,
            ),
        ]
    )
    db.commit()
    assert client.get("/api/billing/usage").json()["usage"]["jobs"] == {"used": 2, "limit": 10}
