from sqlalchemy import select

from backend import models as m
from backend.workflow_engine import execute_workflow, trigger_workflows, validate_definition


def test_constrained_workflow_is_versioned_idempotent_and_executable(db, user):
    definition = m.WorkflowDefinition(
        scope_type="PLATFORM",
        name="Application acknowledgment",
        version=1,
        status="ACTIVE",
        trigger="application_submitted",
        definition={
            "steps": [
                {
                    "conditions": [{"type": "application_status", "value": "SUBMITTED"}],
                    "actions": [
                        {
                            "type": "notify_user",
                            "title": "Application received",
                            "body": "Your application is in review.",
                        },
                        {"type": "audit"},
                    ],
                }
            ]
        },
        policy={"security": "backend-only", "privacy": "no-sensitive-previews"},
    )
    db.add(definition)
    db.commit()
    context = {"user_id": user["id"], "application_status": "SUBMITTED"}
    first = trigger_workflows(db, "application_submitted", "application-1-submitted", context, user["id"])
    second = trigger_workflows(db, "application_submitted", "application-1-submitted", context, user["id"])
    db.commit()
    assert len(first) == len(second) == 1
    assert first[0].id == second[0].id
    execution = execute_workflow(db, first[0].id)
    db.commit()
    assert execution.status == "COMPLETED"
    assert execution.result["workflow_version"] == 1
    assert db.scalar(select(m.Notification).where(m.Notification.title == "Application received")) is not None


def test_workflow_rejects_arbitrary_actions_and_unsafe_application_states():
    from fastapi import HTTPException

    try:
        validate_definition("application_submitted", {"steps": [{"actions": [{"type": "run_python"}]}]}, {})
    except HTTPException as error:
        assert error.status_code == 422
    else:
        raise AssertionError("arbitrary workflow action was accepted")
    try:
        validate_definition(
            "application_submitted",
            {"steps": [{"actions": [{"type": "mark_application_status", "status": "HIRED"}]}]},
            {},
        )
    except HTTPException as error:
        assert error.status_code == 422
    else:
        raise AssertionError("unsafe workflow transition was accepted")

    validate_definition(
        "interview_reviewed",
        {"steps": [{"actions": [{"type": "mark_application_status", "status": "ON_HOLD"}]}]},
        {},
    )


def test_admin_workflow_configuration_is_role_protected(client, db, user):
    assert client.get("/api/admin/workflows").status_code == 403
    from backend.rbac import assign_role_to_user

    assign_role_to_user(db, user["id"], "super_admin", is_primary=True)
    db.commit()
    created = client.post(
        "/api/admin/workflows",
        json={"name": "Moderation reminder", "trigger": "job_published", "definition": {"steps": []}, "policy": {}},
    )
    assert created.status_code == 201
    assert (
        client.post(f"/api/admin/workflows/{created.json()['id']}/decision", json={"status": "ACTIVATE"}).status_code
        == 200
    )


def test_platform_operations_role_uses_workflow_domain_permissions(client, db, user):
    from backend.rbac import assign_role_to_user

    assign_role_to_user(db, user["id"], "platform_operations_admin", is_primary=True)
    db.commit()
    assert client.get("/api/admin/workflows").status_code == 200
    created = client.post(
        "/api/admin/workflows",
        json={"name": "Operations reminder", "trigger": "job_published", "definition": {"steps": []}, "policy": {}},
    )
    assert created.status_code == 201, created.text
