from backend import models as m


def test_public_marketing_lead_is_validated_and_persisted(client, db):
    response = client.post(
        "/api/public/marketing-leads",
        json={
            "email": "Lead@Example.com",
            "interested_in": "Company hiring",
            "source": "/for-companies.html",
            "consent": True,
        },
    )
    assert response.status_code == 201
    lead = db.get(m.MarketingLead, response.json()["id"])
    assert lead is not None
    assert lead.email == "lead@example.com"
    assert lead.consent is True


def test_public_marketing_lead_rejects_invalid_email(client):
    response = client.post("/api/public/marketing-leads", json={"email": "not-an-email", "consent": True})
    assert response.status_code == 422


def test_public_marketing_lead_is_rate_limited(client):
    for index in range(5):
        response = client.post(
            "/api/public/marketing-leads", json={"email": f"lead{index}@example.com", "consent": True}
        )
        assert response.status_code == 201
    assert (
        client.post("/api/public/marketing-leads", json={"email": "lead6@example.com", "consent": True}).status_code
        == 429
    )


def test_public_marketing_lead_requires_consent(client):
    response = client.post("/api/public/marketing-leads", json={"email": "no-consent@example.com"})
    assert response.status_code == 422
