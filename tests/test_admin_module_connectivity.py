from backend import models as m
from backend.rbac import assign_role_to_user


def test_admin_cannot_escalate_to_assessment_administrator(client, user, db):
    assign_role_to_user(db, user["id"], "admin", is_primary=True)
    db.commit()
    response = client.put(f"/api/admin/users/{user['id']}", json={"role": "assessment_admin"})
    assert response.status_code == 403, response.text
    assert "super administrator" in response.json()["detail"]


def test_agency_detail_enforces_scope_and_preserves_verification_evidence(client, user, db):
    assign_role_to_user(db, user["id"], "admin", is_primary=True)
    owner = m.User(name="Other agency owner", email="other-agency@example.com", password_hash="unused", active=True)
    db.add(owner)
    db.flush()
    agency = m.Agency(
        owner_user_id=owner.id, name="Other agency", status="PENDING", verification_info={"registration": "reviewed"}
    )
    db.add(agency)
    db.commit()
    assert client.get(f"/api/admin/agencies/{agency.id}").status_code == 404
    assign_role_to_user(db, user["id"], "super_admin", is_primary=True)
    db.commit()
    response = client.get(f"/api/admin/agencies/{agency.id}")
    assert response.status_code == 200, response.text
    assert response.json()["verification_info"] == {"registration": "reviewed"}
    assert "password_hash" not in response.json()
