from sqlalchemy import select

from backend import models as m


def test_candidate_can_create_revoke_and_recreate_scoped_relationship(client, db, user):
    candidate = db.get(m.User, user["id"])
    agency = m.Agency(
        owner_user_id=candidate.id,
        name="Ledger Search Partners",
        status="VERIFIED",
        contact_email="ledger@example.com",
    )
    db.add(agency)
    db.commit()

    payload = {
        "subject_type": "CANDIDATE",
        "subject_id": candidate.id,
        "relationship_type": "REGISTERED",
        "target_type": "AGENCY",
        "target_id": agency.id,
        "reason": "Candidate chose to register with the agency.",
        "metadata_json": {"channel": "candidate_portal"},
    }
    created = client.post("/api/relationships", json=payload)
    assert created.status_code == 201, created.text
    relationship_id = created.json()["id"]
    assert created.json()["agency_id"] == agency.id

    duplicate = client.post("/api/relationships", json=payload)
    assert duplicate.status_code == 409, duplicate.text

    listed = client.get("/api/relationships?subject_type=CANDIDATE&relationship_type=REGISTERED")
    assert listed.status_code == 200, listed.text
    assert [row["id"] for row in listed.json()["items"]] == [relationship_id]

    revoked = client.post(
        f"/api/relationships/{relationship_id}/revoke",
        json={"reason": "Candidate withdrew the agency relationship."},
    )
    assert revoked.status_code == 200, revoked.text
    assert revoked.json()["status"] == "REVOKED"
    assert revoked.json()["revoked_by_user_id"] == candidate.id

    recreated = client.post("/api/relationships", json=payload)
    assert recreated.status_code == 201, recreated.text
    assert recreated.json()["id"] != relationship_id

    rows = db.scalars(
        select(m.EntityRelationship).where(m.EntityRelationship.target_id == agency.id)
    ).all()
    assert {row.status for row in rows} == {"ACTIVE", "REVOKED"}
