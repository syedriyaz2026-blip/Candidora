"""Constrained recruitment workflow execution; definitions never execute server code."""

import hashlib
import json
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import select

from backend import models as m
from backend.services import notify

ALLOWED_TRIGGERS = {
    "agency_verified",
    "job_published",
    "application_created",
    "application_submitted",
    "interview_completed",
    "interview_reviewed",
    "notification_delivery_failed",
}
ALLOWED_CONDITIONS = {
    "agency_approved",
    "job_published",
    "application_status",
    "interview_status",
    "match_score_at_least",
    "preference_enabled",
}
ALLOWED_ACTIONS = {"notify_user", "mark_application_status", "audit", "create_interview_session"}
MANDATORY_POLICY_KEYS = {"security", "privacy"}


def validate_definition(trigger, definition, policy, agency=False):
    if trigger not in ALLOWED_TRIGGERS:
        raise HTTPException(422, "Unsupported workflow trigger")
    if (
        not isinstance(definition, dict)
        or not isinstance(definition.get("steps", []), list)
        or len(definition.get("steps", [])) > 50
    ):
        raise HTTPException(422, "Workflow steps must be a bounded list")
    for step in definition.get("steps", []):
        if not isinstance(step, dict):
            raise HTTPException(422, "Workflow steps must be objects")
        for condition in step.get("conditions", []):
            if condition.get("type") not in ALLOWED_CONDITIONS:
                raise HTTPException(422, "Unsupported workflow condition")
        for action in step.get("actions", []):
            if action.get("type") not in ALLOWED_ACTIONS:
                raise HTTPException(422, "Unsupported workflow action")
            if action.get("type") == "mark_application_status" and action.get("status") not in {
                "SHORTLISTED",
                "REJECTED",
                "INFO_REQUESTED",
                "ON_HOLD",
                "INTERVIEW_APPROVED",
            }:
                raise HTTPException(422, "Workflow cannot perform this application transition")
    if agency and set(policy) - MANDATORY_POLICY_KEYS:
        raise HTTPException(422, "Agency policies may only customize permitted policy keys")
    return True


def condition_matches(condition, context):
    kind, expected = condition["type"], condition.get("value")
    if kind == "agency_approved":
        return context.get("agency_status") in {"APPROVED", "VERIFIED"}
    if kind == "job_published":
        return context.get("job_status") == "PUBLISHED"
    if kind == "application_status":
        return context.get("application_status") == expected
    if kind == "interview_status":
        return context.get("interview_status") == expected
    if kind == "match_score_at_least":
        return float(context.get("match_score", 0)) >= float(expected)
    if kind == "preference_enabled":
        return bool(context.get("preferences", {}).get(str(expected), False))
    return False


def conditions_pass(step, context):
    return all(condition_matches(condition, context) for condition in step.get("conditions", []))


def trigger_workflows(db, trigger, event_key, context, actor_user_id):
    definitions = db.scalars(
        select(m.WorkflowDefinition).where(
            m.WorkflowDefinition.trigger == trigger, m.WorkflowDefinition.status == "ACTIVE"
        )
    ).all()
    executions = []
    for definition in definitions:
        if (
            definition.scope_type == "AGENCY"
            and definition.scope_id
            and context.get("agency_id") != definition.scope_id
        ):
            continue
        key = hashlib.sha256(
            json.dumps(
                {"workflow": definition.id, "version": definition.version, "event": event_key},
                sort_keys=True,
                default=str,
            ).encode()
        ).hexdigest()
        existing = db.scalar(select(m.WorkflowExecution).where(m.WorkflowExecution.idempotency_key == key))
        if existing:
            executions.append(existing)
            continue
        execution = m.WorkflowExecution(
            workflow_id=definition.id,
            idempotency_key=key,
            event_key=event_key,
            input={"context": context, "actor_user_id": actor_user_id},
        )
        db.add(execution)
        db.flush()
        db.add(m.Task(user_id=actor_user_id, kind="workflow", target_id=execution.id, max_attempts=3))
        executions.append(execution)
    return executions


def execute_workflow(db, execution_id):
    execution = db.get(m.WorkflowExecution, execution_id)
    if not execution or execution.status not in {"QUEUED", "RETRY"}:
        return execution
    definition = db.get(m.WorkflowDefinition, execution.workflow_id)
    if not definition or definition.status != "ACTIVE":
        execution.status, execution.error = "SKIPPED", "Workflow version is not active"
        return execution
    execution.status, execution.attempts, execution.started_at = "RUNNING", execution.attempts + 1, m.utcnow()
    context = execution.input.get("context", {})
    results = []
    try:
        for step in definition.definition.get("steps", []):
            if not conditions_pass(step, context):
                continue
            for action in step.get("actions", []):
                kind = action["type"]
                if kind == "notify_user":
                    notification = notify(
                        db,
                        context["user_id"],
                        action.get("title", definition.name),
                        action.get("body", "Workflow update"),
                        action.get("href", "/dashboard"),
                        action.get("category", "workflow"),
                    )
                    results.append({"action": kind, "notification_id": notification.id if notification else None})
                elif kind == "mark_application_status":
                    application = db.get(m.Application, context.get("application_id"))
                    if not application or application.status in {"REJECTED", "WITHDRAWN", "HIRED"}:
                        raise ValueError("Application cannot be changed by workflow")
                    application.status = action["status"]
                    results.append({"action": kind, "status": application.status})
                elif kind == "create_interview_session":
                    from backend.interviews import authorize_first_round

                    application = db.get(m.Application, context.get("application_id"))
                    if not application:
                        raise ValueError("Application not found")
                    session = authorize_first_round(db, application, execution.input.get("actor_user_id"))
                    results.append({"action": kind, "session_id": session.id if session else None})
                elif kind == "audit":
                    db.add(
                        m.Audit(
                            user_id=execution.input.get("actor_user_id"),
                            action="workflow." + definition.name,
                            target_id=str(context.get("application_id") or context.get("job_id") or execution.id),
                            detail={
                                "workflow_id": definition.id,
                                "version": definition.version,
                                "event_key": execution.event_key,
                            },
                        )
                    )
                    results.append({"action": kind})
        execution.status, execution.completed_at, execution.result = (
            "COMPLETED",
            m.utcnow(),
            {"steps": results, "workflow_version": definition.version},
        )
    except Exception as exc:
        execution.error = str(exc)[:500]
        execution.status = "RETRY" if execution.attempts < 3 else "FAILED"
        execution.available_at = m.utcnow() + timedelta(seconds=min(3600, 30 * 2**execution.attempts))
    return execution
